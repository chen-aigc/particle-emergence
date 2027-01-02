# -*- coding: utf-8 -*-
"""kinematics —— 骨架 FK + 线性混合蒙皮（LBS）

输入：rig.npz（auto_rig 产出：25 脊椎关节 + 4 腿链 + top-4 权重）、mesh、点云
一套统一的「参数化姿态」 prm（见 PARAM_DEFAULTS）：
  wave_*    沿脊椎行波（累积角 A_i=amp·s^whip·sin(2π(k s−cycles t+phase)) 绕 Z；B_i 绕 Y）
  head_yaw  头/颈 绕 Y 转向镜头的累积角（度；s<head_end 余弦衰减）
  root_*    整体位移（x,y,z；z>0 靠近镜头）+ root_bob 竖向浮动
  gyaw/gpitch/groll  整体偏航(Y)/俯仰(Z)/滚转(X)（度；用于飞行姿态、俯冲、侧倾）
pose(prm,t) → Rg(全局关节旋转), X(关节位置), Rglob(整体旋转), T(整体平移)
skin(...)   → 逐粒坐标（top-4 权重 LBS，然后整体旋转+平移）
"""
import json
import math
import struct
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from . import assets

PARAM_DEFAULTS = dict(
    wave_amp=0.0, wave_ampz=0.0, wave_k=1.30, wave_cycles=2.0, wave_phase=0.0, wave_whip=1.10,
    curl=0.0, curl_y=0.0,          # 度：沿体轴的静态累积弯曲（盘曲/卷身）：curl 面内(绕Z) / curl_y 侧向(绕Y)
    head_yaw=0.0, head_end=0.30,
    root_x=0.0, root_y=0.0, root_z=0.0,
    root_bob=0.02, root_bob_cycles=1.0,
    gyaw=0.0, gpitch=0.0, groll=0.0,
    # 电影感细节：头/颈点头、四腿划动、鬃须/鳍/尾焰粒子微颤（secondary motion）
    head_pitch=0.0,
    leg_swing=0.0, leg_lift=0.0, leg_cycles=1.8, leg_phase=0.0,
    flutter=0.0, flutter_cycles=6.0,
)
ANGLE_DEG = ("head_yaw", "head_pitch", "gyaw", "gpitch", "groll", "leg_swing", "leg_lift")


def _rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], np.float64)


def _ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], np.float64)


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], np.float64)


def read_cloud(path):
    """读 PTC1 点云 → (pos memmap, col memmap, size memmap, N)"""
    path = Path(path)
    with open(path, "rb") as f:
        hdr = f.read(24)
    N = int(struct.unpack("<5I", hdr[4:24])[1])
    pos = np.memmap(path, dtype=np.float32, mode="r", offset=24, shape=(N, 3))
    col = np.memmap(path, dtype=np.uint8, mode="r", offset=24 + 12 * N, shape=(N, 3))
    sz = np.memmap(path, dtype=np.float32, mode="r", offset=24 + 15 * N, shape=(N,))
    return pos, col, sz, N


def write_ptc1(path, pos, col, sz):
    pos = np.asarray(pos, dtype=np.float32)
    with open(path, "wb") as f:
        f.write(b"PTC1"); f.write(np.array([1, len(pos), 0, 0, 0], np.uint32).tobytes())
        pos.tofile(f); np.asarray(col, np.uint8).tofile(f); np.asarray(sz, np.float32).tofile(f)


class RigKinematics:
    def __init__(self, rig_path=None, mesh_path=None, verbose=True):
        r = np.load(rig_path or assets.RIG)
        self.J = r["joints"].astype(np.float64)      # centered frame, 原始朝向 (nose -x)
        self.parent = r["parent"].astype(int)
        self.NS = int(r["nspine"]); self.NJ = len(self.J)
        self.ctr = r["ctr"].astype(np.float32)
        self.widx = r["widx"].astype(np.int32); self.wwt = r["wwt"].astype(np.float32)
        self.flip = np.array([-1, 1, -1], np.float64)   # → 飞行云坐标（头朝 +x）
        self.Jf = self.J * self.flip
        self.dvec = np.zeros_like(self.Jf)
        for i in range(1, self.NJ):
            self.dvec[i] = self.Jf[i] - self.Jf[self.parent[i]]
        self.si = np.linspace(0.0, 1.0, self.NS)
        if verbose:
            print("  rig: %d joints (%d spine + %d legs), %d bones" % (self.NJ, self.NS, (self.NJ - self.NS) // 4, self.NJ - 1))
        # 网格顶点（飞行帧）→ 最近邻权重查询
        d = np.load(mesh_path or assets.MESH)
        self.Pv = (d["P"] - self.ctr) * self.flip
        self.tree = cKDTree(self.Pv)

    # ---------- 绑定：给点云每粒取最近顶点的 top-4 权重；尾迹绑尾尖骨 ----------
    def bind(self, cloud_path=None, verbose=True):
        cloud_path = Path(cloud_path or assets.DEFAULT_CLOUD)
        pos, col, sz, N = read_cloud(cloud_path)
        self.cloud_path = cloud_path
        self.pos_mm, self.col, self.sz, self.N = pos, np.asarray(col), np.asarray(sz), N
        pw_idx = np.empty((N, 4), np.int32); pw_w = np.empty((N, 4), np.float32)
        CH = 1_000_000
        for s0 in range(0, N, CH):
            s1 = min(N, s0 + CH)
            _, vi = self.tree.query(np.asarray(pos[s0:s1]), k=1, workers=-1)
            pw_idx[s0:s1] = self.widx[vi]; pw_w[s0:s1] = self.wwt[vi]
        trail = 0
        jp = Path(str(cloud_path)[:-4] + ".json")
        if jp.exists():
            trail = int(json.loads(jp.read_text(encoding="utf-8")).get("trail", 0))
        if trail > 0:
            pw_idx[N - trail:] = self.NS - 1; pw_w[N - trail:] = 0.0; pw_w[N - trail:, 0] = 1.0
        self.pw_idx, self.pw_w = pw_idx, pw_w
        # 鬃须/鳍/尾焰 微颤 mask：按配色里 base↔accent 的 R/G 比识别 accent 粒子
        pal_name = "gold"; self.meta = {}
        if jp.exists():
            self.meta = json.loads(jp.read_text(encoding="utf-8")); pal_name = self.meta.get("palette", "gold")
        try:
            from .palettes import get_palette
            _pal = get_palette(pal_name)
            rb = float(_pal["base"][0] / max(_pal["base"][1], 1e-3)); ra = float(_pal["accent"][0] / max(_pal["accent"][1], 1e-3))
            r = self.col[:, 0].astype(np.float32) / (self.col[:, 1].astype(np.float32) + 1.0)
            self.flut_mask = np.clip((rb - r) / max(rb - ra, 1e-3), 0, 1).astype(np.float32)
        except Exception:
            self.flut_mask = None
        _rng = np.random.default_rng(1234)
        self.flut_ph1 = _rng.uniform(0, 2 * math.pi, N).astype(np.float32)
        self.flut_ph2 = _rng.uniform(0, 2 * math.pi, N).astype(np.float32)
        self.flut_ph3 = _rng.uniform(0, 2 * math.pi, N).astype(np.float32)
        if verbose:
            print("  bound cloud: %s  N=%d  trail=%d → tail bone" % (cloud_path.name, N, trail))
        return self

    # ---------- 参数化姿态 → FK ----------
    def pose(self, prm, t):
        p = dict(PARAM_DEFAULTS); p.update(prm or {})
        si = self.si
        wgt = si ** float(p["wave_whip"])
        ph = 2 * math.pi * (float(p["wave_k"]) * si - float(p["wave_cycles"]) * t + float(p["wave_phase"]))
        A = float(p["wave_amp"]) * wgt * np.sin(ph) + math.radians(float(p["curl"])) * si
        B = float(p["wave_ampz"]) * wgt * np.sin(ph + math.pi / 2) + math.radians(float(p["curl_y"])) * si
        dA = np.diff(A, prepend=0.0); dB = np.diff(B, prepend=0.0)
        # 头/颈累积 yaw（度 → 弧度），s<head_end 余弦衰减
        hyaw = math.radians(float(p["head_yaw"]))
        he = max(float(p["head_end"]), 1e-3)
        g = np.where(si < he, 0.5 * (1 + np.cos(math.pi * np.clip(si / he, 0, 1))), 0.0)
        Hc = hyaw * g
        dH = np.diff(Hc, prepend=0.0); dH[0] = Hc[0]
        # 头/颈 点头（绕 Z，同一 g 衰减）
        hp = math.radians(float(p["head_pitch"]))
        Pc = hp * g
        dP = np.diff(Pc, prepend=0.0); dP[0] = Pc[0]
        Q = np.zeros((self.NJ, 3, 3))
        Q[:self.NS] = np.array([_ry(dB[i] + dH[i]) @ _rz(dA[i] + dP[i]) for i in range(self.NS)])
        # 四腿划动：每条腿根骨绕 Z 前后摆 (leg_swing) / 绕 X 侧抬 (leg_lift)；对角腿成对 (0,π,π,0)
        Q[self.NS:] = np.eye(3)
        ls = math.radians(float(p["leg_swing"])); ll = math.radians(float(p["leg_lift"]))
        lcy = float(p["leg_cycles"]); lph = float(p["leg_phase"])
        offs = [0.0, math.pi, math.pi, 0.0]
        for li, root in enumerate(range(self.NS, self.NJ, 4)):
            if root >= self.NJ: break
            a = 2 * math.pi * (lcy * t + lph) + offs[li % 4]
            Q[root] = _rx(ll * math.sin(a + math.pi / 2)) @ _rz(ls * math.sin(a))
        Rg = np.zeros((self.NJ, 3, 3)); X = np.zeros((self.NJ, 3))
        bob = float(p["root_bob"]) * math.sin(2 * math.pi * float(p["root_bob_cycles"]) * t)
        Rg[0] = Q[0]; X[0] = self.Jf[0] + np.array([0.0, bob, 0.0])
        for i in range(1, self.NJ):
            par = self.parent[i]
            Rg[i] = Rg[par] @ Q[i] if i < self.NS else Rg[par]
            X[i] = X[par] + Rg[par] @ self.dvec[i]
        # 整体旋转/平移
        Rglob = _rz(math.radians(float(p["gpitch"]))) @ _rx(math.radians(float(p["groll"]))) @ _ry(math.radians(float(p["gyaw"])))
        T = np.array([float(p["root_x"]), float(p["root_y"]), float(p["root_z"])])
        return Rg, X, Rglob, T

    # ---------- LBS 蒙皮 ----------
    def skin(self, Rg, X, Rglob, T, pos, chunk=1_000_000):
        pos = np.asarray(pos, dtype=np.float32)
        out = np.empty_like(pos)
        Rg32 = Rg.astype(np.float32); X32 = X.astype(np.float32); Jf32 = self.Jf.astype(np.float32)
        for s0 in range(0, len(pos), chunk):
            s1 = min(len(pos), s0 + chunk)
            p = pos[s0:s1]; acc = np.zeros_like(p)
            for k in range(4):
                idx = self.pw_idx[s0:s1, k]; w = self.pw_w[s0:s1, k]
                v = p - Jf32[idx]
                q = np.einsum("nij,nj->ni", Rg32[idx], v) + X32[idx]
                acc += w[:, None] * q
            out[s0:s1] = acc
        out = out @ Rglob.T.astype(np.float32) + T.astype(np.float32)
        return out

    def frame(self, prm, t, pos=None):
        """参数化姿态 → 逐粒新坐标（含 secondary flutter）"""
        p = dict(PARAM_DEFAULTS); p.update(prm or {})
        Rg, X, Rglob, T = self.pose(p, t)
        out = self.skin(Rg, X, Rglob, T, self.pos_mm if pos is None else pos)
        amp = float(p.get("flutter", 0.0))
        if amp > 0.0 and getattr(self, "flut_mask", None) is not None:
            a = 2 * math.pi * float(p["flutter_cycles"]) * t
            m = self.flut_mask * amp
            out[:, 0] += m * np.sin(a + self.flut_ph1)
            out[:, 1] += m * np.sin(a * 1.17 + self.flut_ph2)
            out[:, 2] += m * np.sin(a * 0.83 + self.flut_ph3)
        return out
