# -*- coding: utf-8 -*-
"""dragon/ 其余模块测试：clouds / sampling / post / render / rig_auto / cli。

全部用合成小数据 + mock（不读真实模型、不调用渲染器/ffmpeg 可执行文件）。
运行：项目根目录 python tests/test_dragon_more.py -v（需要 numpy/scipy/Pillow）
"""
import contextlib
import io
import json
import math
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dragon import assets, cli, clouds, post, render, rig_auto, sampling  # noqa: E402


def _write_ptc1(path, pos, col, sz, s8=None):
    """按 PTC1 格式写一个最小点云（可选写 _s.u8）。"""
    path = Path(path)
    n = len(pos)
    with open(path, "wb") as f:
        f.write(b"PTC1")
        f.write(np.array([1, n, 0, 0, 0], np.uint32).tobytes())
        np.asarray(pos, np.float32).reshape(n, 3).tofile(f)
        np.asarray(col, np.uint8).reshape(n, 3).tofile(f)
        np.asarray(sz, np.float32).reshape(n).tofile(f)
    if s8 is not None:
        Path(str(path)[:-4] + "_s.u8").write_bytes(np.asarray(s8, np.uint8).tobytes())
    return path


def _read_ptc1(path):
    """解析 PTC1：返回 (N, pos, col, sz)。"""
    raw = Path(path).read_bytes()
    assert raw[:4] == b"PTC1"
    n = int(struct.unpack("<5I", raw[4:24])[1])
    pos = np.frombuffer(raw[24:24 + 12 * n], np.float32).reshape(n, 3)
    col = np.frombuffer(raw[24 + 12 * n:24 + 15 * n], np.uint8).reshape(n, 3)
    sz = np.frombuffer(raw[24 + 15 * n:24 + 19 * n], np.float32)
    return n, pos, col, sz


class TestClouds(unittest.TestCase):
    def _make_src(self, td):
        d = Path(td)
        pos = np.array([[1.0, 0.1, 2.0], [-0.5, 0.2, 0.3], [0.0, 0.0, 0.0], [2.0, -1.0, 0.5]], np.float32)
        col = np.array([[255, 153, 40], [25, 184, 255], [10, 20, 30], [200, 100, 50]], np.uint8)
        sz = np.array([0.5, 1.0, 1.5, 2.0], np.float32)
        s8 = np.array([0, 100, 200, 255], np.uint8)
        src = _write_ptc1(d / "src.bin", pos, col, sz, s8)
        return d, src, pos, col, sz, s8

    def test_build_flight_cloud_with_trail_and_meta(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            d, src, pos, col, sz, s8 = self._make_src(td)
            (d / "src.json").write_text(json.dumps({"exposure_gain": 1.3, "look": "star"}), encoding="utf-8")
            outd = d / "out"
            outd.mkdir()
            dst = outd / "flight.bin"
            r = clouds.build_flight_cloud(src, dst=dst, trail=30, seed=1, verbose=False, palette="teal")
            self.assertEqual(Path(r), dst)
            n, p, c, z = _read_ptc1(dst)
            self.assertEqual(n, 34)
            # 前 4 粒 = 源点云绕 Y 转 π（x、z 取反，y 不变）
            self.assertTrue(np.allclose(p[:4], pos * np.array([-1, 1, -1], np.float32)))
            self.assertTrue(np.array_equal(c[:4], col))
            self.assertTrue(np.allclose(z[:4], sz))
            # 尾迹 30 粒：有限、位于 x<-0.5、颜色/尺寸合法
            tail = p[4:]
            self.assertEqual(tail.shape, (30, 3))
            self.assertTrue(np.isfinite(tail).all())
            self.assertTrue((tail[:, 0] < -0.5).all())
            self.assertTrue((c[4:] > 0).any())
            self.assertTrue((z[4:] > 0).all())
            # s.u8：源保留，尾迹为 0
            sraw = (outd / "flight_s.u8").read_bytes()
            self.assertEqual(len(sraw), 34)
            self.assertEqual(list(sraw[:4]), list(s8))
            self.assertEqual(set(sraw[4:]), {0})
            meta = json.loads((outd / "flight.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["kind"], "dragon_flight")
            self.assertEqual((meta["particles"], meta["dragon"], meta["trail"]), (34, 4, 30))
            self.assertEqual(meta["palette"], "teal")
            self.assertEqual((meta["look"], meta["exposure_gain"]), ("star", 1.3))

    def test_default_dst_no_trail_and_no_sidecar(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            d, src, pos, col, sz, s8 = self._make_src(td)
            r = clouds.build_flight_cloud(src, trail=0, verbose=False)
            self.assertEqual(Path(r), src.with_name("src_flight.bin"))
            n, p, c, z = _read_ptc1(r)
            self.assertEqual(n, 4)
            self.assertTrue(np.allclose(p, pos * np.array([-1, 1, -1], np.float32)))
            meta = json.loads((d / "src_flight.json").read_text(encoding="utf-8"))
            self.assertEqual((meta["trail"], meta["look"], meta["exposure_gain"], meta["palette"]), (0, "solid", 1.0, "gold"))


class TestSampling(unittest.TestCase):
    def _write_mesh(self, td):
        d = Path(td)
        P = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], np.float32)
        N = P / np.linalg.norm(P, axis=1, keepdims=True)
        I = np.array([[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4], [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5]], np.int32)
        np.savez(d / "mesh.npz", P=P, N=N, I=I)
        np.savez(d / "feat.npz", curv=np.array([0.0, 0.2, 0.8, 0.4, 0.9, 0.1], np.float32),
                 s=np.array([0.0, 0.2, 0.4, 0.6, 0.8, 1.0], np.float32),
                 tlum=np.array([0.3, 0.5, 0.6, 0.4, 0.7, 0.2], np.float32))
        return d / "mesh.npz", d / "feat.npz"

    def test_sample_dragon_default_out_and_meta(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            d = Path(td)
            mesh, feat = self._write_mesh(td)
            shots = d / "shots"
            with mock.patch.object(assets, "MESH", mesh), mock.patch.object(assets, "FEAT", feat), \
                    mock.patch.object(assets, "SHOTS", shots):
                outp = sampling.sample_dragon(particles=300, palette="teal", seed=7, verbose=False, look="star")
            self.assertEqual(Path(outp), shots / "dragon_0p0003m.bin")
            n, p, c, z = _read_ptc1(outp)
            self.assertEqual(n, 300)
            self.assertTrue(np.isfinite(p).all())
            self.assertTrue((np.abs(p) <= 1.01).all())
            self.assertTrue((z > 0).all())
            self.assertTrue((c > 0).any())
            sraw = (shots / "dragon_0p0003m_s.u8").read_bytes()
            self.assertEqual(len(sraw), 300)
            meta = json.loads((shots / "dragon_0p0003m.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["kind"], "dragon_particles")
            self.assertEqual((meta["particles"], meta["palette"], meta["look"], meta["seed"]), (300, "teal", "star", 7))
            self.assertAlmostEqual(meta["exposure_gain"], 1.35)
            self.assertTrue(np.allclose(meta["center"], [0, 0, 0]))

    def test_sample_dragon_explicit_out_verbose_and_looks(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            d = Path(td)
            mesh, feat = self._write_mesh(td)
            out = d / "sub" / "cloud.bin"
            with mock.patch.object(assets, "MESH", mesh), mock.patch.object(assets, "FEAT", feat):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    sampling.sample_dragon(particles=120, out=out, palette="gold", seed=3, verbose=True, look="solid")
                self.assertTrue(out.exists() and (d / "sub" / "cloud_s.u8").exists())
                self.assertIn("sampled 120/120", buf.getvalue())
                meta = json.loads((d / "sub" / "cloud.json").read_text(encoding="utf-8"))
                self.assertEqual((meta["exposure_gain"], meta["look"]), (1.0, "solid"))
                # 各 look 的曝光增益
                for look, gain in (("star", 1.35), ("star2", 1.8)):
                    sampling.sample_dragon(particles=50, out=d / ("l_%s.bin" % look), look=look, verbose=False)
                    meta = json.loads((d / ("l_%s.json" % look)).read_text(encoding="utf-8"))
                    self.assertAlmostEqual(meta["exposure_gain"], gain)
                with self.assertRaises(KeyError):
                    sampling.sample_dragon(particles=10, out=d / "bad.bin", look="nope", verbose=False)
                with self.assertRaises(KeyError):
                    sampling.sample_dragon(particles=10, out=d / "bad2.bin", palette="nope", verbose=False)


class TestPost(unittest.TestCase):
    def test_grade_matches_formula_and_clips(self):
        a = np.array([[-1.0, 0.018, 0.5], [0.9, 2.0, 0.0]], np.float32)
        x = np.clip((a - post.GRADE["lo"]) / post.GRADE["div"], 0, 1) ** post.GRADE["gam"]
        lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
        x = np.clip(lum + (x - lum) * post.GRADE["sat"], 0, 1)
        exp = np.clip(np.clip((x - 0.5) * post.GRADE["con"] + 0.5, 0, 1), 0, 1)
        got = post.grade(a)
        self.assertEqual(got.shape, a.shape)
        self.assertTrue(np.allclose(got, exp, atol=1e-6))
        self.assertTrue(((got >= 0) & (got <= 1)).all())
        # 灰阶输入：三通道仍相等
        g = post.grade(np.full((2, 3, 3), 0.4, np.float32))
        self.assertTrue(np.allclose(g[..., 0], g[..., 1]) and np.allclose(g[..., 1], g[..., 2]))
        # 自定义参数可用
        out = post.grade(np.full((1, 1, 3), 0.5, np.float32), lo=0.0, div=1.0, gam=1.0, sat=1.0, con=1.0)
        self.assertTrue(np.allclose(out, 0.5))

    def test_make_stars(self):
        s = post.make_stars(64, 48, seed=3, n=60)
        self.assertEqual(s.shape, (48, 64, 3))
        self.assertEqual(s.dtype, np.float32)
        self.assertTrue((s >= 0).all() and (s <= 1).all())
        self.assertGreater(float(s.sum()), 0.0)
        s2 = post.make_stars(64, 48, seed=3, n=60)
        self.assertTrue(np.array_equal(s, s2))
        s3 = post.make_stars(64, 48, seed=4, n=60)
        self.assertFalse(np.array_equal(s, s3))

    def test_apply_post_variants(self):
        arr = np.full((2, 2, 3), 0.2, np.float32)
        stars = np.full((2, 2, 3), 0.5, np.float32)
        self.assertTrue(np.allclose(post.apply_post(arr, stars=None, do_grade=False), arr))
        # 不调色 + 星空：screen 混合
        exp = 1.0 - (1.0 - arr) * (1.0 - stars)
        self.assertTrue(np.allclose(post.apply_post(arr, stars=stars, do_grade=False), np.clip(exp, 0, 1), atol=1e-6))
        screen_graded = 1.0 - (1.0 - post.grade(arr)) * (1.0 - stars)
        self.assertTrue(np.allclose(post.apply_post(arr, stars=stars), np.clip(screen_graded, 0, 1), atol=1e-6))
        self.assertTrue(np.allclose(post.apply_post(arr, stars=None), post.grade(arr), atol=1e-6))


class _FakeAct:
    def __init__(self, lag=0.0):
        self.kind = "formula"
        self.name = "fake"
        self.exposure_gain = 1.2
        self.secondary_lag = lag

    def eval(self, t):
        return {"root_z": 0.1}

    def camera_at(self, t):
        return {"dist": 3.4, "pitch": 0.0, "yaw": 0.0, "fov": 24.0, "target_y": 0.0,
                "bloom": 0.1, "bloom_thresh": 0.45}


class _FakeRig:
    def __init__(self, cloud_json=None):
        self.N = 3
        self.col = np.zeros((3, 3), np.uint8)
        self.sz = np.ones(3, np.float32)
        self.flut_mask = np.array([0.0, 0.5, 0.9], np.float32)
        self.cloud_path = None
        self.cloud_json = cloud_json
        self.bound = None

    def bind(self, cloud, verbose=True):
        self.bound = cloud
        self.cloud_path = Path(self.cloud_json).with_suffix(".bin") if self.cloud_json else Path(str(cloud))

    def frame(self, prm, t):
        return np.full((self.N, 3), float(t), np.float32)


class TestRender(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.td.name)
        self.ptc_calls = []
        self.cmds = []
        self.rig = None

    def tearDown(self):
        self.td.cleanup()

    def _run(self, action=None, frames=3, stars=False, make_gif=False, sheet=False, cloud_json=None,
             fail_renderer=False, fail_ffmpeg=False, verbose=False, out_name="cut"):
        act = action or _FakeAct()
        rig = _FakeRig(cloud_json)
        self.rig = rig

        def fake_run(cmd, capture_output=False, text=False, **kw):
            self.cmds.append(list(cmd))
            if "--input" in cmd:
                if fail_renderer:
                    return SimpleNamespace(returncode=1, stderr="boom", stdout="")
                out = cmd[cmd.index("--out") + 1]
                Image.new("RGB", (16, 9), (10, 20, 30)).save(out)
                return SimpleNamespace(returncode=0, stderr="", stdout="")
            last = cmd[-1]
            if str(last).endswith(".gif"):
                Path(last).write_bytes(b"gifdata")
                return SimpleNamespace(returncode=0, stderr="", stdout="")
            if fail_ffmpeg:
                return SimpleNamespace(returncode=1, stderr="ffmpeg boom", stdout="")
            Path(last).write_bytes(b"mp4data")
            return SimpleNamespace(returncode=0, stderr="", stdout="")

        def fake_write_ptc1(path, pos, col, sz):
            self.ptc_calls.append((Path(path), np.array(pos, copy=True)))

        out = self.root / "out" / out_name
        with mock.patch.object(render, "get_action", lambda name: act), \
                mock.patch.object(render, "RigKinematics", lambda: rig), \
                mock.patch.object(render, "write_ptc1", fake_write_ptc1), \
                mock.patch.object(render, "make_stars", lambda: np.zeros((9, 16, 3), np.float32)), \
                mock.patch.object(render, "subprocess") as sub, \
                mock.patch.object(render.shutil, "which", lambda name: "ffmpeg"):
            sub.run.side_effect = fake_run
            res = render.render_action(act.name, frames=frames, fps=30, out=out, stars=stars,
                                       make_gif=make_gif, sheet=sheet, verbose=verbose)
        self.out = out
        return res

    def test_run_small_no_extras(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            res = self._run(frames=3, verbose=True)
        self.assertEqual(res, {"mp4": str(self.out.with_suffix(".mp4"))})
        self.assertTrue(self.out.with_suffix(".mp4").exists())
        self.assertEqual(len(self.ptc_calls), 3)
        # 每帧写入的临时点云路径相同，坐标 = 骨架 frame 输出（t=0, 0.5, 1）
        self.assertTrue(np.allclose(self.ptc_calls[0][1], 0.0))
        self.assertTrue(np.allclose(self.ptc_calls[1][1], 0.5))
        self.assertTrue(np.allclose(self.ptc_calls[2][1], 1.0))
        self.assertEqual(self.rig.bound, assets.DEFAULT_CLOUD)
        # 3 帧渲染 + 1 次 ffmpeg = 4 个子进程；临时 bin 已删，png 保留
        self.assertEqual(len(self.cmds), 4)
        self.assertFalse((self.out.parent / "_rn_tmp_fake.bin").exists())
        self.assertEqual(len(list((self.out.parent / "_rn_png_fake").glob("f_*.png"))), 3)
        self.assertIn("frame   2/3", buf.getvalue())
        # 曝光公式：ex = base·(ref/N)·0.95·gain · (sc/SK)² · act.gain
        renderer_cmd = self.cmds[0]
        ex_val = float(renderer_cmd[renderer_cmd.index("--exposure") + 1])
        ex_n = render.EXPOSURE_BASE * (render.PARTICLE_REF / 3) * 0.95 * 1.0
        depth = 3.4 - 0.1
        expected = ex_n * ((render.F / depth) / render.SK) ** 2 * 1.2
        self.assertAlmostEqual(ex_val, expected, places=6)
        self.assertEqual(renderer_cmd[renderer_cmd.index("--dist") + 1], "3.400")
        self.assertEqual(renderer_cmd[renderer_cmd.index("--threads") + 1], "16")
        self.assertEqual(renderer_cmd[renderer_cmd.index("--width") + 1], "1920")

    def test_secondary_lag_and_cloud_exposure_gain(self):
        cj = self.root / "cloud_meta.json"
        cj.write_text(json.dumps({"exposure_gain": 1.5}), encoding="utf-8")
        self._run(action=_FakeAct(lag=0.4), frames=3, cloud_json=cj)
        # 帧 0 原样；帧 1 的 lag 粒子被上一帧拉回；帧 2 继续滞后
        self.assertTrue(np.allclose(self.ptc_calls[0][1], 0.0))
        p1 = self.ptc_calls[1][1]
        self.assertAlmostEqual(float(p1[0, 0]), 0.5, places=6)
        self.assertAlmostEqual(float(p1[1, 0]), 0.4, places=6)    # w=0.4*0.5=0.2 → 0.8*0.5+0.2*0
        self.assertAlmostEqual(float(p1[2, 0]), 0.32, places=6)   # w=0.4*0.9=0.36 → 0.64*0.5
        p2 = self.ptc_calls[2][1]
        self.assertAlmostEqual(float(p2[1, 0]), 0.8 * 1.0 + 0.2 * 0.4, places=6)
        self.assertAlmostEqual(float(p2[2, 0]), 0.64 * 1.0 + 0.36 * 0.32, places=6)
        cmd = self.cmds[0]
        ex_val = float(cmd[cmd.index("--exposure") + 1])
        ex_n = render.EXPOSURE_BASE * (render.PARTICLE_REF / 3) * 0.95 * 1.5
        expected = ex_n * ((render.F / 3.3) / render.SK) ** 2 * 1.2
        self.assertAlmostEqual(ex_val, expected, places=6)

    def test_full_outputs_gif_stills_sheet(self):
        res = self._run(frames=20, stars=True, make_gif=True, sheet=True)
        self.assertEqual(set(res), {"mp4", "gif", "f1", "f2", "f3", "sheet"})
        self.assertTrue(Path(res["mp4"]).exists() and self.out.with_suffix(".mp4").exists())
        self.assertTrue(res["gif"].endswith("_preview.gif") and Path(res["gif"]).exists())
        for k in ("f1", "f2", "f3"):
            self.assertTrue(Path(res[k]).exists())
            self.assertTrue(res[k].endswith("_%s.png" % k))
        self.assertTrue(res["sheet"].endswith("_sheet.png") and Path(res["sheet"]).exists())
        with Image.open(res["sheet"]) as im:
            self.assertEqual(im.size, (4 * 480, 3 * 270 + 20))
        # 帧数 ≥20：临时目录清理
        self.assertFalse((self.out.parent / "_rn_png_fake").exists())
        self.assertFalse((self.out.parent / "_rn_raw_fake").exists())
        self.assertEqual(len(self.cmds), 20 + 1 + 1)   # 帧 + mp4 + gif

    def test_renderer_and_ffmpeg_failures_return_none(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r1 = self._run(frames=2, fail_renderer=True)
            r2 = self._run(frames=2, fail_ffmpeg=True, out_name="cut2")
        self.assertIsNone(r1)
        self.assertIsNone(r2)
        self.assertIn("frame 0 fail", buf.getvalue())
        self.assertIn("boom", buf.getvalue())


class TestRigAutoHelpers(unittest.TestCase):
    def _tube(self, segs=36, ring=6):
        P = []
        for i in range(segs + 1):
            x = i / segs
            for k in range(ring):
                a = 2 * math.pi * k / ring
                P.append([x, 0.08 * math.cos(a), 0.08 * math.sin(a)])
        P = np.array(P, np.float32)
        V = len(P)
        s = np.tile(np.linspace(0, 1, segs + 1, dtype=np.float32)[:, None], (1, ring)).reshape(-1)
        I = []
        for i in range(segs):
            for k in range(ring):
                a = i * ring + k
                b = i * ring + (k + 1) % ring
                c = (i + 1) * ring + k
                d = (i + 1) * ring + (k + 1) % ring
                I.append([a, c, b])
                I.append([b, c, d])
        return P, np.array(I, np.int32), s

    def test_weld_graph(self):
        P = np.array([[0, 0, 0], [0, 0, 0], [1, 0, 0], [0, 1, 0]], np.float32)
        I = np.array([[0, 2, 3], [1, 2, 3]], np.int32)
        Pw, inv, cnt, u, v, elen, G = rig_auto.weld_graph(P, I)
        self.assertEqual(len(Pw), 3)
        self.assertEqual(int(cnt[inv[0]]), 2)
        self.assertTrue(np.allclose(Pw[inv[0]], Pw[inv[1]]))
        self.assertTrue(np.allclose(Pw[inv[2]], [1, 0, 0]) and np.allclose(Pw[inv[3]], [0, 1, 0]))
        self.assertEqual(G.shape, (3, 3))
        self.assertGreater(G.nnz, 0)
        self.assertEqual(len(u), len(v))
        self.assertTrue((elen > 0).all())

    def test_dist_to_poly(self):
        poly = np.array([[0, 0, 0], [2, 0, 0]], np.float32)
        pts = np.array([[0, 1, 0], [1, -2, 0], [5, 0, 0], [-1, 0, 0]], np.float32)
        d = rig_auto.dist_to_poly(pts, poly)
        self.assertTrue(np.allclose(d, [1.0, 2.0, 3.0, 1.0], atol=1e-5))

    def test_voxel_components(self):
        pts = np.array([[0.0, 0, 0], [0.004, 0, 0], [0, 0.004, 0], [1.0, 1.0, 1.0], [1.004, 1.0, 1.0]], np.float32)
        comp, nc = rig_auto.voxel_components(pts, vox=0.03)
        self.assertEqual(nc, 2)
        self.assertEqual(comp[0], comp[1])
        self.assertEqual(comp[1], comp[2])
        self.assertEqual(comp[3], comp[4])
        self.assertNotEqual(comp[0], comp[3])
        # 空输入
        comp0, nc0 = rig_auto.voxel_components(np.zeros((0, 3), np.float32))
        self.assertEqual((len(comp0), nc0), (0, 0))

    def test_auto_rig_tube_spine_only(self):
        P, I, s = self._tube()
        with contextlib.redirect_stdout(io.StringIO()):
            rig = rig_auto.auto_rig(P, I, s, verbose=False, ds_thr=10.0, min_limb=10 ** 9)
        self.assertEqual(rig["nspine"], 25)
        self.assertEqual(rig["nleg"], 0)
        self.assertEqual(rig["nl"], 4)
        J = rig["joints"]
        self.assertEqual(J.shape, (25, 3))
        self.assertTrue(np.isfinite(J).all())
        self.assertEqual(len(rig["parent"]), 25)
        self.assertEqual(rig["parent"][0], -1)
        self.assertTrue(np.array_equal(rig["parent"][1:], np.arange(24)))
        self.assertEqual(list(rig["kind"]), ["spine"] * 25)
        self.assertEqual(rig["widx"].shape, (len(P), 4))
        self.assertEqual(rig["wwt"].shape, (len(P), 4))
        self.assertEqual(rig["wwt"].dtype, np.float16)
        self.assertTrue((rig["widx"] >= 0).all() and (rig["widx"] < 25).all())
        self.assertTrue(np.allclose(rig["wwt"].astype(np.float32).sum(1), 1.0, atol=5e-3))
        self.assertTrue(np.allclose(rig["ctr"], [0.5, 0, 0], atol=1e-3))
        self.assertEqual(len(rig["limb_attach_s"]), 0)
        # 关节大致沿 +x 分布
        self.assertLess(float(J[0, 0]), float(J[-1, 0]))
        # verbose 分支也能跑
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            rig_auto.auto_rig(P, I, s, verbose=True, ds_thr=10.0, min_limb=10 ** 9)
        self.assertIn("spine joints", buf.getvalue())

    def test_overlay_preview_and_main(self):
        P, I, s = self._tube(segs=12, ring=4)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            d = Path(td)
            wd = d / "work"
            out = d / "out"
            wd.mkdir()
            out.mkdir()
            np.savez(wd / "mesh_data.npz", P=P, I=I)
            np.savez(wd / "feat4.npz", s=s)
            with mock.patch.object(rig_auto, "WD", wd), mock.patch.object(rig_auto, "OUT", out):
                with contextlib.redirect_stdout(io.StringIO()):
                    rc = rig_auto.main(["--out", str(d / "rig.npz"), "--ds-thr", "10.0"])
                self.assertEqual(rc, 0)
                self.assertTrue((d / "rig.npz").exists())
                meta = json.loads((wd / "rig.json").read_text(encoding="utf-8"))
                self.assertEqual(meta["module"], "auto_rig")
                self.assertEqual((meta["nspine"], meta["nleg"], meta["nl"], meta["nj"]), (25, 0, 4, 25))
                prev = out / "dragon_rig_skeleton.png"
                self.assertTrue(prev.exists())
                with Image.open(prev) as im:
                    self.assertEqual(im.size, (1920, 1080))
                # overlay_preview 显式输出路径
                d2 = np.load(d / "rig.npz", allow_pickle=True)
                rig = {k: d2[k] for k in d2.files}
                p2 = rig_auto.overlay_preview(rig, d / "custom.png")
                self.assertEqual(Path(p2), d / "custom.png")
                self.assertTrue((d / "custom.png").exists())


class TestCli(unittest.TestCase):
    def test_build_parser_defaults(self):
        ap = cli.build_parser()
        a = ap.parse_args(["list", "--json"])
        self.assertEqual((a.cmd, a.json, a.fn.__name__), ("list", True, "cmd_list"))
        a = ap.parse_args(["rig"])
        self.assertIsNone(a.ds_thr)
        a = ap.parse_args(["rig", "--ds-thr", "0.2"])
        self.assertEqual(a.ds_thr, 0.2)
        a = ap.parse_args(["sample"])
        self.assertEqual((a.particles, a.palette, a.look, a.out, a.seed), (5_000_000, "gold", "solid", None, 20261220))
        a = ap.parse_args(["sample", "--particles", "10", "--look", "star2", "--palette", "teal", "--out", "x.bin", "--seed", "5"])
        self.assertEqual((a.particles, a.look, a.palette, a.out, a.seed), (10, "star2", "teal", "x.bin", 5))
        a = ap.parse_args(["cloud", "--src", "s.bin"])
        self.assertEqual((a.src, a.dst, a.trail, a.palette, a.seed), ("s.bin", None, 120000, "gold", 20261220))
        a = ap.parse_args(["run"])
        self.assertEqual((a.action, a.frames, a.fps, a.out, a.cloud, a.threads),
                         ("ai_swoop", 180, 30, None, None, 16))
        self.assertFalse(a.no_stars or a.no_gif or a.no_sheet)

    def test_cmd_list(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.cmd_list(SimpleNamespace(json=False))
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("动作模块（--action 可选）:", out)
        self.assertIn("配色 palette（--palette 可选）:", out)
        self.assertIn("管线模块（dragon/）", out)
        self.assertIn("approach", out)
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = cli.main(["list", "--json"])
        self.assertEqual(rc2, 0)
        out2 = buf2.getvalue()
        self.assertIn('"actions"', out2)
        self.assertIn('"palettes"', out2)
        self.assertIn('"ai_', out2)

    def test_dispatch_commands(self):
        seen = {}
        def fake_rig_main(argv=None):
            seen["rig"] = argv
            return 0

        with mock.patch.object(rig_auto, "main", fake_rig_main):
            self.assertEqual(cli.main(["rig", "--ds-thr", "0.25"]), 0)
            self.assertEqual(seen["rig"], ["--ds-thr", "0.25"])
            cli.main(["rig"])
            self.assertEqual(seen["rig"], [])
        with mock.patch.object(sampling, "sample_dragon", lambda **kw: seen.setdefault("sample", kw)):
            self.assertEqual(cli.main(["sample", "--particles", "10", "--palette", "teal",
                                       "--look", "star2", "--out", "x.bin", "--seed", "5"]), 0)
            self.assertEqual(seen["sample"], {"particles": 10, "out": "x.bin", "palette": "teal", "seed": 5, "look": "star2"})
        with mock.patch.object(clouds, "build_flight_cloud", lambda *a, **kw: seen.setdefault("cloud", (a, kw))):
            self.assertEqual(cli.main(["cloud", "--src", "a.bin", "--dst", "b.bin", "--trail", "7",
                                       "--palette", "teal", "--seed", "3"]), 0)
            self.assertEqual(seen["cloud"], (("a.bin",), {"dst": "b.bin", "trail": 7, "seed": 3, "palette": "teal"}))
        def fake_render(*a, **kw):
            seen["run"] = (a, kw)
            return {"mp4": "x.mp4"}

        with mock.patch.object(render, "render_action", fake_render):
            self.assertEqual(cli.main(["run", "--action", "a", "--frames", "5", "--fps", "10", "--out", "o",
                                       "--cloud", "c", "--threads", "2", "--no-stars", "--no-gif", "--no-sheet"]), 0)
            self.assertEqual(seen["run"], (("a",), {"frames": 5, "fps": 10, "out": "o", "cloud": "c",
                                                    "threads": 2, "stars": False, "make_gif": False, "sheet": False}))
        with mock.patch.object(render, "render_action", lambda *a, **k: None):
            self.assertEqual(cli.main(["run"]), 1)

    def test_list_actions_from_package(self):
        from dragon.actions import get_action, list_actions
        names = [a.name for a in list_actions()]
        self.assertIn("flyby", names)
        self.assertIn("approach", names)
        ai = [n for n in names if n.startswith("ai_")]
        self.assertGreaterEqual(len(ai), 8)
        self.assertEqual(get_action("ai_swoop").kind, "ai")


if __name__ == "__main__":
    unittest.main(verbosity=2)
