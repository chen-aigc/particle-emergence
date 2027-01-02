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
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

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


class TestJobsAndAssistantInProcess(unittest.TestCase):
    """在进程内直接调 app 函数（mock 线程/外部依赖），不启动服务。"""

    def _env(self, modules):
        td = tempfile.TemporaryDirectory(prefix="pr_jobs_test_")
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        film = root / "film"
        out = root / "out"
        film.mkdir()
        out.mkdir()
        (film / "modules.json").write_text(json.dumps(
            {"width": 1920, "height": 1080, "fps": 30, "modules": modules}, ensure_ascii=False), encoding="utf-8")
        (film / "recipes.json").write_text(json.dumps({"recipes": {}}, ensure_ascii=False), encoding="utf-8")
        for m in modules.values():
            (out / m["file"]).write_bytes(b"x")
        return film, out

    def _clean_jobs(self):
        appmod.JOBS.clear()
        appmod.ORDER.clear()

    def test_create_assemble_success_and_cancel(self):
        film, out = self._env({"a": {"file": "a.mp4", "title": "A"}, "b": {"file": "b.mp4", "title": "B"}})
        self._clean_jobs()
        try:
            with mock.patch.object(appmod, "FILM", film), mock.patch.object(appmod, "OUT", out), \
                    mock.patch.object(appmod, "_ensure_worker", lambda: None):
                job = appmod._create_assemble({
                    "title": "我的片", "modules": ["a", "b"],
                    "transitions": ["dissolve", "ignored", "x"], "transition": 0.4,
                    "fade_in": 0.5, "fade_out": 0.6, "crf": 18, "params": [{"start": 0}]})
                self.assertEqual(job["status"], "queued")
                self.assertEqual(job["recipe"]["title"], "我的片")
                self.assertEqual(job["recipe"]["modules"], ["a", "b"])
                self.assertEqual(job["recipe"]["transitions"], ["dissolve"])  # 只保留 n-1 个
                self.assertEqual(job["recipe"]["crf"], 18)
                self.assertIn(job["id"], appmod.ORDER)

                jid = job["id"]
                listed = appmod.list_jobs(type="assemble", limit=10)
                self.assertEqual([j["id"] for j in listed["jobs"]], [jid])
                self.assertEqual(appmod.get_job(jid)["id"], jid)
                # 排队任务取消 → cancelled
                cancelled = appmod.cancel_job(jid)
                self.assertEqual(cancelled["status"], "cancelled")
                # 已结束任务取消 → 原样返回
                appmod.JOBS[jid]["status"] = "done"
                self.assertEqual(appmod.cancel_job(jid)["status"], "done")
        finally:
            self._clean_jobs()

    def test_cancel_running_kills_proc(self):
        self._clean_jobs()
        killed = []
        try:
            appmod.JOBS["j1"] = {"id": "j1", "type": "assemble", "status": "running", "created": 1,
                                 "_proc": SimpleNamespace(kill=lambda: killed.append(1))}
            res = appmod.cancel_job("j1")
            self.assertEqual(res["status"], "cancelled") and killed == [1]
            self.assertNotIn("_proc", res)
        finally:
            self._clean_jobs()

    def test_list_jobs_filter_and_limit(self):
        self._clean_jobs()
        try:
            appmod.JOBS.update({
                "a": {"id": "a", "type": "assemble", "status": "done", "created": 1},
                "b": {"id": "b", "type": "ai", "status": "running", "created": 2},
            })
            appmod.ORDER.extend(["a", "b"])
            self.assertEqual([j["id"] for j in appmod.list_jobs(limit=1)["jobs"]], ["b"])
            self.assertEqual([j["id"] for j in appmod.list_jobs(type="assemble")["jobs"]], ["a"])
            self.assertEqual([j["id"] for j in appmod.list_jobs(type="ai")["jobs"]], ["b"])
            self.assertEqual(len(appmod.list_jobs(limit=0)["jobs"]), 1)
            self.assertEqual(len(appmod.list_jobs(type="nope")["jobs"]), 0)
        finally:
            self._clean_jobs()

    def test_create_ai_validation_and_success_without_thread(self):
        self._clean_jobs()
        try:
            with mock.patch.object(appmod.settings, "has", lambda k: False):
                with self.assertRaises(HTTPException) as cm:
                    appmod._create_ai("鲸鱼")
                self.assertEqual(cm.exception.status_code, 503)
            # 已有一条 AI 任务在跑 → 429
            appmod.JOBS["aiX"] = {"type": "ai", "status": "running"}
            with mock.patch.object(appmod.settings, "has", lambda k: True):
                with self.assertRaises(HTTPException) as cm:
                    appmod._create_ai("鲸鱼")
                self.assertEqual(cm.exception.status_code, 429)
            self._clean_jobs()
            # 成功：mock 掉线程启动
            started = []

            class FakeThread:
                def __init__(self, target=None, args=(), daemon=False):
                    self.target, self.args, self.daemon = target, args, daemon

                def start(self):
                    started.append((self.target, self.args, self.daemon))

            with mock.patch.object(appmod.settings, "has", lambda k: True), \
                    mock.patch.object(appmod.threading, "Thread", FakeThread):
                job = appmod._create_ai("一条发光的鲸鱼在星海中游动", "缓缓游动")
                self.assertEqual(job["type"], "ai") and self.assertEqual(job["status"], "running")
                self.assertIn("一条发光的鲸鱼", job["title"])
                self.assertIn("¥2.6", job["cost_note"])
                self.assertEqual(len(started), 1) and started[0][2] is True
                pub = appmod._public_job(job)
                self.assertNotIn("ark", pub) and self.assertNotIn("_proc", pub)
                self.assertEqual(appmod.cancel_job(job["id"])["status"], "cancelled")
                # 自带 ARK Key：不要求 .env 有默认 Key
            with mock.patch.object(appmod.settings, "has", lambda k: False), \
                    mock.patch.object(appmod.threading, "Thread", FakeThread):
                job2 = appmod._create_ai("鲸鱼", ark={"api_key": "k", "base_url": "https://ark.example/v3"})
                self.assertIn("访客自带的 ARK Key", job2["cost_note"])
                self.assertEqual(job2["ark"], {"api_key": "k", "base_url": "https://ark.example/v3"})
        finally:
            self._clean_jobs()

    def _assistant_env(self, monkeypatch_data=None):
        data = {"modules": [
            {"id": "a", "title": "A", "kind": "3D", "kindLabel": "3D", "dur": 4.0, "tags": ["树"], "desc": "d"},
            {"id": "b", "title": "B", "kind": "2D", "kindLabel": "2D", "dur": 2.0},
        ], "transitions": ["fade", "dissolve"]}
        return data

    def test_assistant_empty_message(self):
        with self.assertRaises(HTTPException) as cm:
            appmod.assistant(appmod.AssistantIn(message="  "))
        self.assertEqual(cm.exception.status_code, 400)

    def test_assistant_success_cleans_recipe_and_returns_clip(self):
        data = self._assistant_env()
        reply = json.dumps({
            "reply": "已改", "render": True,
            "recipe": {"title": "新片", "modules": ["a", "b"], "transitions": ["dissolve"],
                       "params": [{"start": 1, "end": 3, "speed": 2}, {"speed": 1}],
                       "transition": 0.5, "crf": 18},
            "ai_clip": {"prompt": "鲸鱼", "motion": "游动"},
        }, ensure_ascii=False)
        resp = {"choices": [{"message": {"content": reply}}], "model": "m-test", "usage": {"total_tokens": 3}}
        calls = []

        def fake_chat(messages, **kw):
            calls.append((messages, kw))
            return resp

        with mock.patch.object(appmod, "frontend_data", lambda: data), \
                mock.patch.object(appmod, "_llm_chat", fake_chat):
            out = appmod.assistant(appmod.AssistantIn(
                message="加一个镜头", recipe={"modules": ["a"]},
                history=[{"role": "user", "content": "历史"}, {"role": "bad", "content": "x"},
                         {"role": "assistant", "content": 123}, "bad"]))
        self.assertEqual(out["reply"].split("\n")[0], "已改")
        self.assertIn("实际总时长 2.5 秒（2 个镜头）", out["reply"])  # (2/2=1)+(2/1=2) - 1*0.5
        self.assertEqual(out["recipe"]["modules"], ["a", "b"])
        self.assertEqual(out["recipe"]["params"][0], {"start": 1.0, "end": 3.0, "speed": 2.0})
        self.assertEqual(out["recipe"]["params"][1], {"start": 0.0, "end": 2.0, "speed": 1.0})
        self.assertEqual(out["ai_clip"], {"prompt": "鲸鱼", "motion": "游动"})
        self.assertIs(out["render"], True)
        self.assertEqual(out["model"], "m-test") and out["usage"] == {"total_tokens": 3}
        msgs = calls[0][0]
        self.assertEqual([m["role"] for m in msgs], ["system", "user", "user"])

    def test_assistant_retry_empty_and_invalid_recipe_and_errors(self):
        data = self._assistant_env()

        def resp(content):
            return {"choices": [{"message": {"content": content}}]}

        calls = []

        def fake_chat(messages, **kw):
            calls.append(kw)
            return resp("") if len(calls) == 1 else resp('{"reply":"第二次"}')

        with mock.patch.object(appmod, "frontend_data", lambda: data), \
                mock.patch.object(appmod, "_llm_chat", fake_chat):
            out = appmod.assistant(appmod.AssistantIn(message="问"))
        self.assertEqual(out["reply"], "第二次")
        self.assertEqual(calls[1].get("json_mode"), False)

        # 非 JSON 内容 → 原样做 reply；recipe 未知模块 → note + 未应用；render 没有可渲染镜头 → False
        with mock.patch.object(appmod, "frontend_data", lambda: data), \
                mock.patch.object(appmod, "_llm_chat", lambda *a, **k: resp(
                    json.dumps({"reply": "嗯", "render": True, "recipe": {"modules": ["nope"]}}, ensure_ascii=False))):
            out2 = appmod.assistant(appmod.AssistantIn(message="改"))
        self.assertIsNone(out2["recipe"]) and "未应用" in out2["reply"] and out2["render"] is False
        with mock.patch.object(appmod, "frontend_data", lambda: data), \
                mock.patch.object(appmod, "_llm_chat", lambda *a, **k: resp("纯文本回复")):
            out3 = appmod.assistant(appmod.AssistantIn(message="问"))
        self.assertEqual(out3["reply"], "纯文本回复") and out3["recipe"] is None
        # 当前时间线有镜头时 render=True 保留
        with mock.patch.object(appmod, "frontend_data", lambda: data), \
                mock.patch.object(appmod, "_llm_chat", lambda *a, **k: resp('{"reply":"出片","render":true}')):
            out4 = appmod.assistant(appmod.AssistantIn(message="出片", recipe={"modules": ["a"]}))
        self.assertIs(out4["render"], True)
        # HTTPException 透传；其它异常 → 502
        with mock.patch.object(appmod, "frontend_data", lambda: data), \
                mock.patch.object(appmod, "_llm_chat", lambda *a, **k: (_ for _ in ()).throw(HTTPException(503, "no key"))):
            with self.assertRaises(HTTPException) as cm:
                appmod.assistant(appmod.AssistantIn(message="问"))
            self.assertEqual(cm.exception.status_code, 503)
        with mock.patch.object(appmod, "frontend_data", lambda: data), \
                mock.patch.object(appmod, "_llm_chat", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))):
            with self.assertRaises(HTTPException) as cm:
                appmod.assistant(appmod.AssistantIn(message="问"))
            self.assertEqual(cm.exception.status_code, 502)

    def test_frontend_data_cache_and_recent_disk_cut(self):
        film, out = self._env({"a": {"file": "a.mp4", "title": "A"}})
        (out / "cut_abc.mp4").write_bytes(b"12345")
        calls = []

        def fake_sync():
            calls.append(1)
            return {"modules": [{"id": "a", "title": "A"}], "recipes": {}}

        with mock.patch.object(appmod, "FILM", film), mock.patch.object(appmod, "OUT", out), \
                mock.patch.object(appmod, "_sync_frontend_data", fake_sync), \
                mock.patch.dict(appmod._DATA_CACHE, {"sig": None, "data": None}, clear=True):
            data = appmod.frontend_data()
            self.assertIs(data["backend"], True)
            self.assertEqual([r["id"] for r in data["recent"]], ["cut_abc"])
            self.assertEqual(data["recent"][0]["url"], "/media/cut_abc.mp4")
            self.assertEqual(len(calls), 1)
            data2 = appmod.frontend_data()
            self.assertEqual(len(calls), 1)                       # 素材没变 → 命中缓存
            self.assertEqual(data2["modules"], data["modules"])
            data["modules"].append({"id": "mutated"})
            self.assertEqual(len(appmod.frontend_data()["modules"]), 1)   # 返回的是深拷贝


if __name__ == "__main__":
    unittest.main(verbosity=2)
