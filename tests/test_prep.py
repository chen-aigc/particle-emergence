# -*- coding: utf-8 -*-
"""prep/assemble_film.py 离线测试（mock ffmpeg/ffprobe/字体，不真正拼片）。

覆盖：load_json（BOM）、probe、tool、print_list、make_sheet、main(--list/错误参数)。
运行：项目根目录 python tests/test_prep.py -v（需要 Pillow）
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image, ImageFont  # noqa: E402
from prep import assemble_film as af  # noqa: E402


class TestHelpers(unittest.TestCase):
    def test_load_json_with_bom(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.json"
            p.write_text('\ufeff{"a": 1, "中文": "值"}', encoding="utf-8")
            self.assertEqual(af.load_json(p), {"a": 1, "中文": "值"})
            self.assertEqual(af.load_json(str(p)), {"a": 1, "中文": "值"})

    def test_probe(self):
        out = json.dumps({"streams": [{"width": 1920, "height": 1080, "r_frame_rate": "30000/1001"}],
                          "format": {"duration": "5.5"}})
        with mock.patch.object(af.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout=out)):
            info = af.probe("ffprobe", "x.mp4")
        self.assertEqual((info["w"], info["h"], info["dur"]), (1920, 1080, 5.5))
        self.assertAlmostEqual(info["fps"], 29.97, places=2)
        # 帧率 0 分母时退回 30；returncode != 0 抛错
        out2 = json.dumps({"streams": [{"width": 640, "height": 360, "r_frame_rate": "0/0"}],
                           "format": {"duration": "1"}})
        with mock.patch.object(af.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout=out2)):
            self.assertEqual(af.probe("ffprobe", "x")["fps"], 30.0)
        with mock.patch.object(af.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout="")):
            with self.assertRaises(RuntimeError):
                af.probe("ffprobe", "x")

    def test_tool(self):
        with mock.patch.object(af.shutil, "which", lambda name: "/usr/bin/" + name):
            self.assertEqual(af.tool("ffmpeg"), "/usr/bin/ffmpeg")
        with mock.patch.object(af.shutil, "which", lambda name: None), \
                mock.patch("glob.glob", lambda pat, recursive=False: []):
            with self.assertRaises(SystemExit):
                af.tool("ffmpeg")
        with mock.patch.object(af.shutil, "which", lambda name: None), \
                mock.patch("glob.glob", lambda pat, recursive=False: ["C:/x/ffmpeg.exe"]):
            self.assertEqual(af.tool("ffmpeg"), "C:/x/ffmpeg.exe")

    def test_print_list(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            (out / "a.mp4").write_bytes(b"x")
            reg = {"modules": {
                "a": {"kind": "3D", "title": "甲", "file": "a.mp4"},
                "b": {"kind": "2D", "title": "乙", "file": "b.mp4"},
            }}
            recipes = {"recipes": {"r1": {"title": "配方一", "modules": ["a", "b"]}}}
            buf = io.StringIO()
            with mock.patch.object(af, "OUT", out), contextlib.redirect_stdout(buf):
                af.print_list(reg, recipes)
            text = buf.getvalue()
            self.assertIn("模块 (2)", text)
            self.assertIn("✓", text)
            self.assertIn("✗ 缺文件", text)
            self.assertIn("配方 (1)", text)
            self.assertIn("r1", text)
            self.assertIn("a → b", text)

    def test_make_sheet_with_mock_ffmpeg_and_font(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            fonts = []
            default_font = ImageFont.load_default()

            def fake_font(path, size):
                fonts.append((path, size))
                return default_font

            def fake_run(cmd, **kw):
                # 最后一个是输出帧路径：写一张小图模拟 ffmpeg 抽帧
                fp = Path(cmd[-1])
                Image.new("RGB", (60, 40), (30, 40, 50)).save(fp)
                return SimpleNamespace(returncode=0)

            items = [
                {"path": "a.mp4", "at": 1.0, "dur": 2.0, "title": "镜头一", "id": "m1", "start": 0.0},
                {"path": "b.mp4", "at": 9.0, "dur": 2.0, "title": "镜头二", "id": "m2", "start": 2.0},
            ]
            out = root / "sub" / "sheet.png"
            out.parent.mkdir()
            with mock.patch.object(af.ImageFont, "truetype", fake_font), \
                    mock.patch.object(af.subprocess, "run", fake_run):
                af.make_sheet("ffmpeg", items, total=4.0, out_png=str(out), cols=2)
            self.assertTrue(out.exists())
            with Image.open(out) as im:
                self.assertEqual(im.size, (2 * 480, 1 * (270 + 50)))
            self.assertTrue(fonts and fonts[0][0].endswith("msyh.ttc"))

    def test_make_sheet_missing_frame_uses_placeholder(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "sheet.png"
            default_font = ImageFont.load_default()
            with mock.patch.object(af.ImageFont, "truetype", lambda *a, **k: default_font), \
                    mock.patch.object(af.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1)):
                af.make_sheet("ffmpeg", [{"path": "none.mp4", "at": 1, "dur": 2, "title": "缺", "id": "x", "start": 0}],
                              total=2, out_png=str(out), cols=1)
            self.assertTrue(out.exists())
            with Image.open(out) as im:
                self.assertEqual(im.size, (480, 320))


class TestMain(unittest.TestCase):
    def _env(self, root):
        film = root / "film"
        out = root / "out"
        film.mkdir()
        out.mkdir()
        (film / "modules.json").write_text(json.dumps({"modules": {
            "a": {"kind": "3D", "title": "甲", "file": "a.mp4"},
        }}, ensure_ascii=False), encoding="utf-8")
        (film / "recipes.json").write_text(json.dumps({"recipes": {
            "r1": {"title": "配方", "modules": ["a"]},
        }}, ensure_ascii=False), encoding="utf-8")
        return film, out

    def test_list_and_errors(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            film, out = self._env(root)
            buf = io.StringIO()
            with mock.patch.object(af, "FILM", film), mock.patch.object(af, "OUT", out), \
                    contextlib.redirect_stdout(buf):
                self.assertEqual(af.main(["--list"]), 0)
            self.assertIn("模块 (1)", buf.getvalue())
            with mock.patch.object(af, "FILM", film), mock.patch.object(af, "OUT", out), \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    af.main([])                       # 必须给 --recipe
                with self.assertRaises(SystemExit) as ei:
                    af.main(["--recipe", "不存在"])
                self.assertIn("没有配方", str(ei.exception))

    def test_recipe_json_missing_recipe_name(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            film, out = self._env(root)
            rj = root / "my_cut.json"
            rj.write_text(json.dumps({"modules": ["a"], "title": "外部"}, ensure_ascii=False), encoding="utf-8")
            called = {}

            def fake_tool(name):
                raise RuntimeError("stop-here")

            # 仅验证 recipe-json 被读入并可进入后续流程（用 tool 抛错作为停点）
            with mock.patch.object(af, "FILM", film), mock.patch.object(af, "OUT", out), \
                    mock.patch.object(af, "tool", fake_tool):
                with self.assertRaises(RuntimeError) as ei:
                    af.main(["--recipe-json", str(rj)])
                self.assertIn("stop-here", str(ei.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
