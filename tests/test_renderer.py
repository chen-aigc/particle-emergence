# -*- coding: utf-8 -*-
"""C++ 渲染器最小运行测试（标准库 unittest，不依赖 GPU / 真实素材）。

自己生成一个小小的 PTC1 点云 → 调渲染器渲一帧 → 校验 PPM 头/尺寸/非空像素；
再分别跑普通加载与 `--mmap 1`，要求两张图逐字节一致（验证 mmap 加载偏移正确）。

渲染器路径：环境变量 PARTICLE_RENDER_BIN；默认 Windows 用 render/particle_render.exe，
Linux/macOS 用编译产生的 ./particle_render_ci（见 .github/workflows/ci.yml 的 cpp 作业）。
运行：python tests/test_renderer.py -v
"""
import hashlib
import math
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W, H = 64, 36


def make_ptc1(path, n=500, seed=12345):
    """写一个 PTC1：24 字节头(魔数 + [1,n,0,0,0]) + pos f32[n,3] + color u8[n,3] + size f32[n]。"""
    rng = random.Random(seed)
    with open(path, "wb") as f:
        f.write(b"PTC1")
        f.write(struct.pack("<5I", 1, n, 0, 0, 0))
        for _ in range(n):
            x = rng.uniform(-0.35, 0.35)
            y = rng.uniform(-0.3, 0.3)
            z = rng.uniform(-0.35, 0.35)
            f.write(struct.pack("<3f", x, y, z))
        for _ in range(n):
            f.write(bytes((255, 220, 160)))
        for _ in range(n):
            f.write(struct.pack("<f", 1.0))


def find_bin():
    env = os.environ.get("PARTICLE_RENDER_BIN", "").strip()
    if env:
        p = Path(env)
        return p if p.is_absolute() else (ROOT / p)
    return ROOT / "render" / ("particle_render.exe" if os.name == "nt" else "particle_render_ci")


def parse_ppm(raw):
    """解析 P6 PPM，返回 (w, h, maxval, 像素字节)。"""
    parts = raw.split(b"\n", 3)
    assert parts[0] == b"P6", parts[0]
    w, h = (int(x) for x in parts[1].split())
    assert parts[2] == b"255", parts[2]
    return w, h, parts[3]


@unittest.skipUnless(find_bin().exists(), "渲染器二进制不存在：%s（先在 cpp 作业/本机编译）" % find_bin())
class TestRenderer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bin = find_bin()
        cls.tmp = tempfile.TemporaryDirectory(prefix="pr_render_test_")
        cls.dir = Path(cls.tmp.name)
        cls.ptc = cls.dir / "tiny.bin"
        make_ptc1(cls.ptc, n=500)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_render(self, out_name, mmap):
        out = self.dir / out_name
        cmd = [str(self.bin), "--input", str(self.ptc), "--out", str(out),
               "--width", str(W), "--height", str(H), "--dist", "3.2", "--fov", "26",
               "--exposure", "0.08", "--bloom", "0.2", "--threads", "2", "--mmap", str(mmap), "--quiet"]
        r = subprocess.run(cmd, capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, "渲染失败 rc=%s stderr=%s" % (r.returncode, r.stderr[-500:]))
        self.assertTrue(out.exists(), "没有输出 %s" % out)
        return out.read_bytes()

    def test_render_ppm_valid_and_nonempty(self):
        raw = self.run_render("normal.ppm", 0)
        w, h, px = parse_ppm(raw)
        self.assertEqual((w, h), (W, H))
        self.assertEqual(len(px), W * H * 3)
        # 500 颗亮粒子：必须有非黑像素，且不是整屏纯色
        self.assertGreater(max(px), 0, "渲染结果是全黑")
        self.assertGreater(len(set(px)), 3, "渲染结果接近纯色")

    def test_mmap_output_matches_normal_load(self):
        a = self.run_render("a.ppm", 0)
        b = self.run_render("b.ppm", 1)
        self.assertEqual(hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest(),
                         "--mmap 1 与普通加载输出不一致")


if __name__ == "__main__":
    unittest.main(verbosity=2)
