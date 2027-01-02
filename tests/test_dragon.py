# -*- coding: utf-8 -*-
"""dragon/ 纯模块测试：actions / palettes / kinematics。

合成小数据（临时 rig/mesh/cloud），不依赖真实模型或素材。
运行：项目根目录 python tests/test_dragon.py -v（需要 numpy/scipy/Pillow）
"""
import json
import math
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from dragon import actions, palettes  # noqa: E402
    from dragon import assets, kinematics  # noqa: E402
    HAVE_DRAGON = True
except ImportError:  # dragon/ 在 .gitignore 中被忽略，CI 检出里没有这份代码
    HAVE_DRAGON = False

SKIP_REASON = "dragon/ 未纳入版本库（.gitignore 忽略），仅在本机有源码时可跑"


@unittest.skipUnless(HAVE_DRAGON, SKIP_REASON)
class TestActions(unittest.TestCase):
    def test_interp_modes_scalar_and_vector(self):
        keys = [[0, 0.0], [1, 10.0], [2, 5.0]]
        self.assertEqual(actions._interp(keys, -1), 0.0)
        self.assertEqual(actions._interp(keys, 0), 0.0)
        self.assertEqual(actions._interp(keys, 3), 5.0)
        self.assertAlmostEqual(actions._interp(keys, 0.5, "linear"), 5.0)
        self.assertAlmostEqual(actions._interp(keys, 0.5, "smooth"), 5.0)
        self.assertAlmostEqual(actions._interp(keys, 1.5, "linear"), 7.5)
        # 单关键帧
        self.assertEqual(actions._interp([[1, 7]], 5), 7)
        # 向量关键帧
        vkeys = [[0, [0.0, 0.0]], [2, [10.0, -4.0]]]
        mid = actions._interp(vkeys, 1.0, "linear")
        self.assertEqual(mid, [5.0, -2.0])
        self.assertEqual(actions._interp(vkeys, -5), [0.0, 0.0])
        self.assertEqual(actions._interp(vkeys, 9), [10.0, -4.0])
        # spline 过节点且两端夹紧；在节点上等于节点值
        self.assertAlmostEqual(actions._interp(keys, 1.0), 10.0)
        self.assertAlmostEqual(actions._interp(keys, 2.0), 5.0)
        self.assertEqual(actions._interp(vkeys, 1.0), [5.0, -2.0])
        mid_s = actions._interp(keys, 0.7)
        self.assertGreaterEqual(mid_s, 0.0)
        self.assertLessEqual(mid_s, 10.0)

    def test_formula_actions(self):
        f = actions.ACTIONS["flyby"]
        self.assertEqual(f.kind, "formula")
        p0, p1 = f.eval(0.0), f.eval(1.0)
        self.assertAlmostEqual(p0["root_x"], 1.2 * (0 - 0.5))
        self.assertAlmostEqual(p1["root_x"], 1.2 * (1 - 0.5))
        self.assertAlmostEqual(p0["root_z"], -0.55, places=3)
        self.assertAlmostEqual(p1["root_z"], 0.35, places=3)
        self.assertEqual(set(f.camera), {"dist", "pitch", "yaw", "fov", "target_y", "bloom", "bloom_thresh"})
        self.assertEqual(f.camera["dist"], 3.4)
        a = actions.ACTIONS["approach"]
        self.assertEqual(a.kind, "formula")
        self.assertAlmostEqual(a.eval(0.0)["root_z"], -0.45)
        self.assertAlmostEqual(a.eval(1.0)["root_z"], 0.22)
        self.assertLess(a.eval(0.0)["head_yaw"], -50)          # 头转向镜头
        self.assertEqual(a.camera["dist"], 3.2)

    def test_action_eval_camera_at(self):
        a = actions.Action(name="x", kind="formula", title="t", desc="d", fn=lambda t: {"t": t},
                           camera=dict(actions.DEFAULT_CAMERA), camera_tracks={"dist": [[0, 3.0], [1, 5.0]],
                                                                                "yaw": [[0, 10.0], [2, -10.0]]})
        self.assertEqual(a.eval("0.5"), {"t": 0.5})
        cam0 = a.camera_at(0.0)
        self.assertAlmostEqual(cam0["dist"], 3.0)
        self.assertAlmostEqual(cam0["yaw"], 10.0)
        cam1 = a.camera_at(1.0)
        self.assertAlmostEqual(cam1["dist"], 5.0)
        self.assertAlmostEqual(cam1["yaw"], 0.0)
        mid = a.camera_at(0.5)
        self.assertTrue(3.0 <= mid["dist"] <= 5.0 and -10.0 <= mid["yaw"] <= 10.0)
        self.assertIn("fov", cam0)

    def test_register_formula_decorator(self):
        old = dict(actions.ACTIONS)
        try:
            @actions.register_formula("tmp_formula", "标题", "说明", camera=dict(dist=9.9), exposure_gain=1.5)
            def fn(t):
                return {"x": t * 2}

            a = actions.ACTIONS["tmp_formula"]
            self.assertEqual(a.kind, "formula") and self.assertEqual(a.camera["dist"], 9.9)
            self.assertEqual(a.exposure_gain, 1.5) and a.eval(2) == {"x": 4}
            self.assertEqual(a.source, "dragon/actions.py")
        finally:
            actions.ACTIONS.clear()
            actions.ACTIONS.update(old)

    def test_load_ai_action_and_registry(self):
        td = tempfile.TemporaryDirectory(prefix="dragon_actions_")
        self.addCleanup(td.cleanup)
        d = Path(td.name)
        spec = {"name": "ai_test", "title": "AI 测试", "desc": "desc", "duration": 2.0, "ease": "linear",
                "base": {"wave_amp": 0.5, "root_y": 1.0},
                "tracks": {"root_z": [[0, -1.0], [1, 1.0]], "wave_amp": 0.7, "head_yaw": [[0, 0], [2, 20]]},
                "camera": {"dist": 8.0}, "camera_tracks": {"dist": [[0, 4.0], [2, 8.0]]},
                "secondary_lag": 0.3, "exposure_gain": 1.2}
        p = d / "ai_test.json"
        p.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        (d / "bad.json").write_text("{not json", encoding="utf-8")
        a = actions.load_ai_action(p)
        self.assertEqual((a.name, a.kind, a.title), ("ai_test", "ai", "AI 测试"))
        self.assertEqual(a.camera["dist"], 8.0)
        self.assertEqual(a.secondary_lag, 0.3) and self.assertEqual(a.exposure_gain, 1.2)
        self.assertEqual(a.source, str(p))
        # t=0.5 → t*duration=1.0 → root_z=1.0；常量 wave_amp 覆盖 base；head_yaw 轨迹范围外夹紧 20
        prm = a.eval(0.5)
        self.assertAlmostEqual(prm["root_z"], 1.0)
        self.assertEqual(prm["wave_amp"], 0.7)
        self.assertAlmostEqual(prm["head_yaw"], 10.0)
        self.assertAlmostEqual(prm["root_y"], 1.0)
        self.assertAlmostEqual(a.camera_at(1.0)["dist"], 6.0)
        self.assertAlmostEqual(a.camera_at(2.0)["dist"], 8.0)
        self.assertIsInstance(a.fn(0), dict)

        old = dict(actions.ACTIONS)
        old_dir = assets.ACTIONS_DIR
        try:
            assets.ACTIONS_DIR = d
            actions.ACTIONS.clear()
            actions.load_ai_actions(verbose=False)
            self.assertIn("ai_test", actions.ACTIONS)
            got = actions.get_action("ai_test")
            self.assertEqual(got.name, "ai_test")
            names = [x.name for x in actions.list_actions()]
            self.assertEqual(names, ["ai_test"])
            with self.assertRaises(KeyError) as ei:
                actions.get_action("nope")
            self.assertIn("可用", str(ei.exception))
        finally:
            assets.ACTIONS_DIR = old_dir
            actions.ACTIONS.clear()
            actions.ACTIONS.update(old)


@unittest.skipUnless(HAVE_DRAGON, SKIP_REASON)
class TestPalettes(unittest.TestCase):
    def test_get_palette(self):
        p = palettes.get_palette()
        self.assertIn("title", p) and p["title"].startswith("赤金")
        for k in ("base", "accent", "tail", "eye"):
            self.assertIsInstance(p[k], np.ndarray) and p[k].dtype == np.float32 and p[k].shape == (3,)
        for name in palettes.PALETTES:
            q = palettes.get_palette(name)
            for k in ("base", "accent", "tail", "eye"):
                self.assertIsInstance(q[k], np.ndarray)
            self.assertIn("wr", q) and self.assertIn("wc", q)
        with self.assertRaises(KeyError):
            palettes.get_palette("不存在")
        # 修改返回值不影响全局定义
        p["base"][0] = 99.0
        self.assertNotEqual(float(palettes.PALETTES["gold"]["base"][0]), 99.0)


@unittest.skipUnless(HAVE_DRAGON, SKIP_REASON)
class TestKinematics(unittest.TestCase):
    def test_rotation_matrices(self):
        for fn in (kinematics._rx, kinematics._ry, kinematics._rz):
            for ang in (0.0, 0.3, -1.2, math.pi):
                m = fn(ang)
                self.assertEqual(m.shape, (3, 3))
                self.assertTrue(np.allclose(m @ m.T, np.eye(3), atol=1e-9))
                self.assertAlmostEqual(float(np.linalg.det(m)), 1.0, places=9)
        self.assertTrue(np.allclose(kinematics._rx(math.pi / 2) @ [0, 1, 0], [0, 0, 1], atol=1e-9))
        self.assertTrue(np.allclose(kinematics._rz(math.pi / 2) @ [1, 0, 0], [0, 1, 0], atol=1e-9))

    def test_ptc1_roundtrip(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            p = Path(td) / "c.bin"
            pos = np.array([[0.1, 0.2, 0.3], [-1.5, 2.0, 0.0], [3.0, -4.0, 5.0]], np.float32)
            col = np.array([[255, 0, 0], [0, 128, 255], [10, 20, 30]], np.uint8)
            sz = np.array([1.0, 2.5, 0.5], np.float32)
            kinematics.write_ptc1(p, pos, col, sz)
            self.assertEqual(p.read_bytes()[:4], b"PTC1")
            rp, rc, rs, n = kinematics.read_cloud(p)
            self.assertEqual(n, 3)
            self.assertTrue(np.allclose(np.asarray(rp), pos))
            self.assertTrue(np.array_equal(np.asarray(rc), col))
            self.assertTrue(np.allclose(np.asarray(rs), sz))
            # 头里 N 字段在偏移 8
            raw = p.read_bytes()
            self.assertEqual(struct.unpack("<I", raw[8:12])[0], 3)

    def _make_rig(self, td):
        d = Path(td)
        # 2 spine + 4 legs = 6 joints；腿挂在最后一节脊椎上
        joints = np.array([[0, 0, 0], [1, 0, 0], [1, -1, 0], [1, 1, 0], [1, 0, -1], [1, 0, 1]], np.float32)
        parent = np.array([0, 0, 1, 1, 1, 1], np.int32)
        rig = d / "rig.npz"
        np.savez(rig, joints=joints, parent=parent, nspine=2, ctr=np.array([0, 0, 0], np.float32),
                 widx=np.zeros((4, 4), np.int32), wwt=np.tile(np.array([1, 0, 0, 0], np.float32), (4, 1)))
        mesh = d / "mesh.npz"
        np.savez(mesh, P=np.array([[0, 0, 0], [1, 0, 0], [1, -1, 0], [1, 1, 0], [1, 0, -1], [1, 0, 1]], np.float32))
        cloud = d / "cloud.bin"
        pos = np.array([[0.2, 0.1, 0.0], [0.8, -0.2, 0.3], [1.2, 0.5, -0.4]], np.float32)
        col = np.array([[255, 153, 40], [25, 184, 255], [255, 153, 40]], np.uint8)
        sz = np.ones(3, np.float32)
        kinematics.write_ptc1(cloud, pos, col, sz)
        (d / "cloud.json").write_text(json.dumps({"trail": 1, "palette": "gold"}), encoding="utf-8")
        return rig, mesh, cloud, pos

    def test_rig_kinematics_bind_pose_skin_frame(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            rig, mesh, cloud, pos = self._make_rig(td)
            rk = kinematics.RigKinematics(rig, mesh, verbose=False)
            self.assertEqual((rk.NS, rk.NJ), (2, 6))
            self.assertTrue(np.allclose(rk.Jf[0], [0, 0, 0]))
            self.assertTrue(np.allclose(rk.Jf[1], [-1, 0, 0]))       # flip(-1,1,-1)
            rk.bind(cloud, verbose=False)
            self.assertEqual((rk.N, rk.pw_idx.shape, rk.pw_w.shape), (3, (3, 4), (3, 4)))
            # 尾迹：最后一个粒子绑到尾骨（NS-1=1），权重 [1,0,0,0]
            self.assertEqual(int(rk.pw_idx[-1, 0]), 1)
            self.assertEqual(float(rk.pw_w[-1, 0]), 1.0)
            self.assertIsNotNone(rk.flut_mask)
            self.assertEqual(rk.meta.get("palette"), "gold")

            Rg, X, Rglob, T = rk.pose({}, 0.0)
            self.assertEqual(Rg.shape, (6, 3, 3)) and X.shape == (6, 3)
            self.assertTrue(np.allclose(Rglob, np.eye(3)))
            self.assertTrue(np.allclose(T, [0, 0, 0]))
            # 默认姿势（无波、t=0）蒙皮后 ≈ 原点云
            out = rk.skin(Rg, X, Rglob, T, pos)
            self.assertTrue(np.allclose(out, pos, atol=1e-5))
            # 平移 root_z：整体 z + 2
            out2 = rk.frame({"root_z": 2.0}, 0.0)
            self.assertTrue(np.allclose(out2, pos + np.array([0, 0, 2.0]), atol=1e-4))
            # 旋转 + 波 + 腿摆 + 点头 + flutter 分支都能跑通且输出有限
            prm = {"wave_amp": 0.3, "wave_ampz": 0.2, "wave_cycles": 2, "curl": 10, "curl_y": 5,
                   "head_yaw": 30, "head_pitch": 5, "leg_swing": 20, "leg_lift": 10,
                   "root_bob": 0.05, "root_x": 0.1, "root_y": 0.2, "root_z": 0.3,
                   "gyaw": 15, "gpitch": 10, "groll": 5, "flutter": 0.02, "flutter_cycles": 6}
            out3 = rk.frame(prm, 0.5)
            self.assertEqual(out3.shape, pos.shape) and np.isfinite(out3).all() and not np.allclose(out3, out2)
            self.assertTrue(np.allclose(rk.frame({"root_x": 1.0}, 0.0), pos + np.array([1.0, 0, 0]), atol=1e-4))


if __name__ == "__main__":
    unittest.main(verbosity=2)
