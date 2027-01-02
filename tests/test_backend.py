# -*- coding: utf-8 -*-
"""粒子涌现后端测试（标准库 unittest，不依赖 pytest/httpx）。

覆盖：
  · 只读接口：/api/health /api/meta /api/jobs /api/modules /api/ai/modules
  · 参数校验：/api/jobs、/api/render、/api/ai/clip、/api/jobs/{id}、/media
  · 纯函数：_public_job / _assistant_num / _extract_json_obj / _assistant_clean_recipe / _assistant_system_prompt

不依赖 GPU、ffmpeg、out/ 素材或 API Key；不调用 /api/data（会同步前端数据写库）和 /api/assistant（会调真实 AI）。
运行：项目根目录 python tests/test_backend.py -v
"""
import json
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import HTTPException  # noqa: E402
import server.app as appmod  # noqa: E402


class TestHelpers(unittest.TestCase):
    def test_public_job_strips_internal_and_secrets(self):
        job = {"id": "j1", "status": "queued", "_proc": object(), "ark": {"api_key": "secret"},
               "llm": {"api_key": "secret"}, "title": "t"}
        out = appmod._public_job(job)
        self.assertEqual(out, {"id": "j1", "status": "queued", "title": "t"})

    def test_assistant_num(self):
        self.assertEqual(appmod._assistant_num("abc", 5, 0, 10), 5)
        self.assertEqual(appmod._assistant_num(float("nan"), 5, 0, 10), 5)
        self.assertEqual(appmod._assistant_num(float("inf"), 5, 0, 10), 5)
        self.assertEqual(appmod._assistant_num("99", 5, 0, 10), 10)
        self.assertEqual(appmod._assistant_num("-3", 5, 0, 10), 0)
        self.assertEqual(appmod._assistant_num("3.5", 5, 0, 10), 3.5)

    def test_extract_json_obj(self):
        self.assertEqual(appmod._extract_json_obj('{"a": 1}'), {"a": 1})
        self.assertEqual(appmod._extract_json_obj('```json\n{"a": 2}\n```'), {"a": 2})
        self.assertEqual(appmod._extract_json_obj('前面废话 {"a": 3} 后面废话'), {"a": 3})
        self.assertIsNone(appmod._extract_json_obj("no json here"))
        self.assertIsNone(appmod._extract_json_obj(""))

    def test_clean_recipe_errors(self):
        self.assertEqual(appmod._assistant_clean_recipe("not a dict", {}, []), (None, "AI 没给出配方"))
        self.assertEqual(appmod._assistant_clean_recipe({"modules": []}, {}, []), (None, "AI 给的配方里没有镜头"))
        clean, note = appmod._assistant_clean_recipe({"modules": ["x"]}, {"a": {"dur": 4}}, ["fade"])
        self.assertIsNone(clean)
        self.assertIn("未知模块", note)

    def test_clean_recipe_valid_and_clamped(self):
        mods = {"a": {"dur": 4.0}, "b": {"dur": 2.0}}
        clean, note = appmod._assistant_clean_recipe(
            {"title": "  我的片  ", "modules": ["a", {"id": "b"}], "transitions": ["dissolve", "fade"],
             "params": [{"start": 1, "end": 3, "speed": 2}, {"speed": 10}],
             "transition": 5, "fade_in": -1, "fade_out": 9, "crf": 100},
            mods, ["fade", "dissolve"])
        self.assertEqual(note, "")
        self.assertEqual(clean["title"], "我的片")
        self.assertEqual(clean["modules"], ["a", "b"])
        self.assertEqual(clean["transitions"], ["dissolve"])
        self.assertEqual(clean["params"][0], {"start": 1.0, "end": 3.0, "speed": 2.0})
        self.assertEqual(clean["params"][1], {"start": 0.0, "end": 2.0, "speed": 4.0})
        self.assertEqual(clean["transition"], 1.5)
        self.assertEqual(clean["fade_in"], 0.0)
        self.assertEqual(clean["fade_out"], 3.0)
        self.assertEqual(clean["crf"], 26)
        self.assertEqual(clean["name"], "my_cut")

    def test_clean_recipe_defaults_and_bad_param_fallback(self):
        mods = {"a": {"dur": 4.0}}
        clean, _ = appmod._assistant_clean_recipe(
            {"modules": ["a"], "transitions": "not-a-list", "params": [{"start": "bad", "end": "bad", "speed": "bad"}]},
            mods, ["fade"])
        self.assertEqual(clean["title"], "我的拼片 · PARTICLE EMERGENCE")
        self.assertEqual(clean["transitions"], [])
        self.assertEqual(clean["params"], [{"start": 0.0, "end": 4.0, "speed": 1.0}])
        self.assertEqual(clean["crf"], 17)
        # 只有一个镜头时 transitions 长度 0；默认转场不输出
        clean2, _ = appmod._assistant_clean_recipe({"modules": ["a", "a"]}, mods, ["fade"])
        self.assertEqual(clean2["transitions"], ["fade"])

    def test_assistant_system_prompt_lists_modules(self):
        mods = [
            {"id": "tree", "title": "光粒子树", "kind": "3D", "kindLabel": "3D", "dur": 3.5, "tags": ["树"], "desc": "d"},
            {"id": "card", "title": "片头", "kind": "card", "kindLabel": "片头", "dur": 1.0},
        ]
        prompt = appmod._assistant_system_prompt(mods, ["fade", "dissolve"])
        self.assertIn("素材库共 2 个镜头", prompt)
        self.assertIn("3D 粒子 1 个", prompt)
        self.assertIn("- tree | 光粒子树", prompt)
        self.assertIn("fade, dissolve", prompt)

    def test_create_assemble_validation_errors(self):
        cases = [
            ({}, 400),
            ({"modules": []}, 400),
            ({"modules": ["no_such_module"]}, 400),
            ({"modules": ["m%d" % i for i in range(25)]}, 400),
        ]
        for recipe, code in cases:
            with self.assertRaises(HTTPException) as cm:
                appmod._create_assemble(recipe)
            self.assertEqual(cm.exception.status_code, code)
        # 证明校验失败没有产生任务
        self.assertEqual(len(appmod.JOBS), 0)

    def test_create_ai_validation_errors(self):
        with self.assertRaises(HTTPException) as cm:
            appmod._create_ai("")
        self.assertEqual(cm.exception.status_code, 400)
        with self.assertRaises(HTTPException) as cm:
            appmod._create_ai("whale", ark={"api_key": "k", "base_url": "ftp://bad"})
        self.assertEqual(cm.exception.status_code, 400)

    def test_cancel_unknown_job_404(self):
        with self.assertRaises(HTTPException) as cm:
            appmod.cancel_job("nope")
        self.assertEqual(cm.exception.status_code, 404)


class TestHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            cls.port = s.getsockname()[1]
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        cls.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "server.app:app", "--host", "127.0.0.1",
             "--port", str(cls.port), "--log-level", "warning"],
            cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        deadline = time.time() + 30
        while time.time() < deadline:
            if cls.proc.poll() is not None:
                raise RuntimeError("uvicorn exited early:\n" + (cls.proc.stdout.read() if cls.proc.stdout else ""))
            try:
                st, _ = cls.request("GET", "/api/health")
                if st == 200:
                    return
            except Exception:
                time.sleep(0.3)
        raise RuntimeError("等待 uvicorn 启动超时")

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.proc.kill()

    @classmethod
    def request(cls, method, path, body=None):
        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (cls.port, path), data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read().decode("utf-8", "replace")
                try:
                    return r.status, json.loads(raw)
                except Exception:
                    return r.status, raw
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw

    def test_readonly_endpoints(self):
        st, d = self.request("GET", "/api/health")
        self.assertEqual(st, 200)
        self.assertIs(d["ok"], True)
        self.assertGreater(d["modules"], 0)

        st, meta = self.request("GET", "/api/meta")
        self.assertEqual(st, 200)
        self.assertEqual((meta["width"], meta["height"], meta["fps"]), (1920, 1080, 30))
        self.assertEqual(len(meta["modules"]), d["modules"])
        self.assertTrue(meta["recipes"])

        st, jobs = self.request("GET", "/api/jobs")
        self.assertEqual(st, 200)
        self.assertIn("jobs", jobs)
        self.assertEqual(jobs["jobs"], [])

        for path in ("/api/modules", "/api/ai/modules"):
            st, mods = self.request("GET", path)
            self.assertEqual(st, 200)
            self.assertIsInstance(mods.get("modules"), list)

    def test_not_found_jobs_and_media(self):
        self.assertEqual(self.request("GET", "/api/jobs/nope")[0], 404)
        self.assertEqual(self.request("GET", "/api/ai/jobs/nope")[0], 404)
        self.assertEqual(self.request("DELETE", "/api/jobs/nope")[0], 404)
        self.assertEqual(self.request("GET", "/media/nope.mp4")[0], 404)

    def test_jobs_validation_errors(self):
        self.assertEqual(self.request("POST", "/api/jobs", {"type": "wat"})[0], 400)
        self.assertEqual(self.request("POST", "/api/jobs", {"type": "assemble"})[0], 400)
        self.assertEqual(self.request("POST", "/api/jobs", {"type": "assemble", "recipe": {"modules": []}})[0], 400)
        self.assertEqual(self.request("POST", "/api/jobs", {"type": "assemble", "recipe": {"modules": ["nope"]}})[0], 400)
        self.assertEqual(self.request("POST", "/api/jobs", {"type": "ai", "prompt": ""})[0], 400)
        st, d = self.request("GET", "/api/jobs")
        self.assertEqual(st, 200)
        self.assertEqual(d["jobs"], [])

    def test_render_and_ai_clip_validation_errors(self):
        self.assertEqual(self.request("POST", "/api/render", {"modules": []})[0], 400)
        self.assertEqual(self.request("POST", "/api/render", {})[0], 422)
        self.assertEqual(self.request("POST", "/api/ai/clip", {"prompt": ""})[0], 400)
        self.assertEqual(self.request("POST", "/api/ai/clip",
                                      {"prompt": "鲸鱼", "ark": {"api_key": "k", "base_url": "ftp://bad"}})[0], 400)
        st, d = self.request("GET", "/api/jobs")
        self.assertEqual(d["jobs"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
