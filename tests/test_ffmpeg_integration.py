# -*- coding: utf-8 -*-
"""拼片器真实 ffmpeg 最小集成测试（不依赖 out/ 素材库）。

用 ffmpeg 合成两段 1 秒小视频（320x180@30fps），写临时 film/modules.json 与
recipes.json，再运行 assemble_film.main 完成 probe → xfade → 编码 → 时间线 json。
本机没有 ffmpeg/ffprobe 时整组 skip。
运行：项目根目录 python tests/test_ffmpeg_integration.py -v
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from prep import assemble_film as af  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
HAVE_FFMPEG = bool(FFMPEG and FFPROBE)


def _make_clip(out, src, color="red"):
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi",
           "-i", src, "-t", "1", "-r", "30", "-pix_fmt", "yuv420p",
           "-c:v", "libx264", "-preset", "ultrafast", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if r.returncode != 0:
        raise RuntimeError("生成测试片段失败：%s" % r.stderr[-500:])


@unittest.skipUnless(HAVE_FFMPEG, "需要 ffmpeg 与 ffprobe")
class TestFfmpegIntegration(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.td.name)
        self.out_dir = root / "out"
        self.film_dir = root / "film"
        self.out_dir.mkdir()
        self.film_dir.mkdir()
        _make_clip(self.out_dir / "a.mp4", "testsrc=size=320x180:rate=30:duration=1")
        _make_clip(self.out_dir / "b.mp4", "color=c=blue:size=320x180:rate=30:duration=1")
        (self.film_dir / "modules.json").write_text(json.dumps({
            "width": 320, "height": 180, "fps": 30,
            "modules": {
                "a": {"title": "片段 A", "file": "a.mp4", "kind": "test", "at": 0.5},
                "b": {"title": "片段 B", "file": "b.mp4", "kind": "test", "at": 0.5},
            },
        }, ensure_ascii=False), encoding="utf-8")
        (self.film_dir / "recipes.json").write_text(json.dumps({
            "recipes": {"r": {"title": "测试配方", "modules": ["a", "b"],
                              "transition": 0.4, "fade_in": 0.1, "fade_out": 0.1, "crf": 28}}
        }, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.td.cleanup()

    def _run(self, argv):
        import contextlib
        import io
        buf = io.StringIO()
        with mock.patch.object(af, "OUT", self.out_dir), \
                mock.patch.object(af, "FILM", self.film_dir), \
                contextlib.redirect_stdout(buf):
            rc = af.main(argv)
        return rc, buf.getvalue()

    def test_dry_run_probes_real_clips(self):
        rc, out = self._run(["--recipe", "r", "--dry"])
        self.assertEqual(rc, 0)
        self.assertIn("合计", out)
        self.assertEqual(sorted(p.name for p in self.out_dir.glob("*.mp4")), ["a.mp4", "b.mp4"])

    def test_run_builds_output_and_timeline(self):
        outp = self.out_dir / "cut.mp4"
        rc, out = self._run(["--recipe", "r", "--no-gif", "--no-sheet", "--out", str(outp)])
        self.assertEqual(rc, 0, out[-500:])
        self.assertTrue(outp.exists() and outp.stat().st_size > 1000)
        self.assertIn("成片", out)
        tl_path = self.out_dir / "cut_timeline.json"
        self.assertTrue(tl_path.exists())
        tl = json.loads(tl_path.read_text(encoding="utf-8"))
        self.assertEqual(tl["recipe"], "r")
        self.assertEqual([m["id"] for m in tl["modules"]], ["a", "b"])
        self.assertAlmostEqual(tl["total"], 1.6, places=2)
        self.assertEqual(tl["transitions"], ["fade"])
        info = af.probe(FFPROBE, outp)
        self.assertEqual((info["w"], info["h"]), (320, 180))
        self.assertAlmostEqual(info["dur"], 1.6, delta=0.25)
        self.assertAlmostEqual(info["fps"], 30.0, delta=0.1)

    def test_set_replaces_module_and_unknown_recipe_errors(self):
        rc, out = self._run(["--recipe", "r", "--dry", "--set", "b=a"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.count("片段 A"), 2)   # 两个模块都是 a 的标题
        self.assertNotIn("片段 B", out)
        with self.assertRaises(SystemExit) as ei:
            self._run(["--recipe", "nope"])
        self.assertIn("没有配方", str(ei.exception))

    def test_missing_module_file_errors(self):
        reg = json.loads((self.film_dir / "modules.json").read_text(encoding="utf-8"))
        reg["modules"]["gone"] = {"title": "缺文件片段", "file": "gone.mp4"}
        (self.film_dir / "modules.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        (self.film_dir / "recipes.json").write_text(json.dumps({
            "recipes": {"r": {"title": "缺文件", "modules": ["gone"]}}
        }, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(SystemExit) as ei:
            self._run(["--recipe", "r", "--dry"])
        self.assertIn("文件不存在", str(ei.exception))
        # 未在模块表里的名字
        (self.film_dir / "recipes.json").write_text(json.dumps({
            "recipes": {"r": {"title": "未知模块", "modules": ["nope"]}}
        }, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(SystemExit) as ei2:
            self._run(["--recipe", "r", "--dry"])
        self.assertIn("未知模块", str(ei2.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
