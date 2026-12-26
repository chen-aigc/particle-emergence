# -*- coding: utf-8 -*-
"""缩小的银河系（Milky Way, mini scale）—— 粒子版：
   棒 + 核球 + 4 条主旋臂（2 主 2 次）+ HII 粉红星云结 + 球状星团 + 银晕 + 大小麦哲伦云 + 前景星

结构按银河系特征（棒旋、四臂、暖金核、蓝白臂、粉 HII 区）。
归一化半径 1 → 世界半径 R_W=0.50（小：直径占画面 ~43%）。
输出：shots/milkyway/mw_mini.bin（~50M 粒）

用法：python prep/gen_milkyway_mini.py
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
OUT = ROOT / "shots" / "milkyway"
HDR = b"PTC1"
R_W = 0.68          # 世界半径（比上一版大 1.36×；再配相机 dist ↓）
ARM_K = 1.55
R0 = 0.20
N_ARMS = 4
ARM_OFF = [0.0, np.pi / 2, np.pi, 3 * np.pi / 2]
ARM_W = [1.0, 0.62, 1.0, 0.62]     # 2 主 2 次


def put(arrs, p, c, s, i0, N):
    k = min(len(p), N - i0)
    arrs["pos"][i0:i0 + k] = p[:k]
    arrs["col"][i0:i0 + k] = np.clip(c[:k], 0, 255).astype(np.uint8)
    arrs["size"][i0:i0 + k] = s[:k]
    return i0 + k


def palette_arm(t):
    """半径 → 颜色：暖白 → 奶油金 → 粉 → 紫蓝 → 蓝白。"""
    t = np.clip(t, 0, 1).astype(np.float32)
    stops = np.array([0.05, 0.20, 0.38, 0.55, 0.72, 0.88, 1.0], np.float32)
    cols = np.array([
        [1.00, 0.84, 0.60],
        [1.00, 0.82, 0.64],
        [1.00, 0.80, 0.72],
        [0.90, 0.85, 0.92],
        [0.78, 0.84, 1.00],
        [0.68, 0.79, 1.00],
        [0.60, 0.72, 1.00],
    ], np.float32)
    r = np.interp(t, stops, cols[:, 0]).astype(np.float32)
    g = np.interp(t, stops, cols[:, 1]).astype(np.float32)
    b = np.interp(t, stops, cols[:, 2]).astype(np.float32)
    m = (r + g + b) / 3
    r = np.clip(m + (r - m) * 1.26, 0, 1); g = np.clip(m + (g - m) * 1.26, 0, 1); b = np.clip(m + (b - m) * 1.26, 0, 1)
    return r, g, b


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=100_000_000)
    ap.add_argument("--out", default=str(OUT / "mw_mini.bin"))
    ap.add_argument("--seed", type=int, default=20261220)
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    N = a.particles
    t0 = time.time()
    arrs = dict(pos=np.empty((N, 3), np.float32), col=np.empty((N, 3), np.uint8), size=np.empty(N, np.float32))
    i0 = 0
    CH = 4_000_000

    def chunks(n):
        d = 0
        while d < n:
            yield min(CH, n - d); d += CH

    # ---------- 1) 核球 bulge 5.5M ----------
    n_tot = int(N * 0.055)
    for n in chunks(n_tot):
        x, y, z = rng.normal(0, 0.044, n), rng.normal(0, 0.030, n), rng.normal(0, 0.044, n)
        rr = np.sqrt(x * x + y * y + z * z)
        tt = np.clip(rr / 0.30, 0, 1) * 0.5
        cr = 1.0 - 0.04 * tt; cg = 0.78 - 0.14 * tt; cb = 0.44 - 0.05 * tt
        b = rng.lognormal(np.log(0.032), 0.5, n) * (0.5 + 1.8 * np.exp(-rr / 0.10))
        b = np.clip(b, 0.01, 0.9)
        br = rng.random(n) < 0.03
        b = np.where(br, rng.uniform(0.6, 1.0, n), b)
        c = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], 1) * 255.0
        i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, rng.uniform(0.8, 1.6, n).astype(np.float32), i0, N)
    print("  bulge %.1fs" % (time.time() - t0))

    # ---------- 2) 棒 bar 8.5M（旋转 28°） ----------
    n_tot = int(N * 0.15)
    an = np.deg2rad(28.0)
    ca, sa = np.cos(an), np.sin(an)
    for n in chunks(n_tot):
        xb = rng.normal(0, 0.175, n).astype(np.float32)
        zb = rng.normal(0, 0.040, n).astype(np.float32)
        yb = rng.normal(0, 0.022, n).astype(np.float32)
        x = (xb * ca - zb * sa); z = (xb * sa + zb * ca)
        rr = np.sqrt(xb * xb + zb * zb)
        b = rng.lognormal(np.log(0.030), 0.55, n) * (0.45 + 1.9 * np.exp(-rr / 0.14))
        b = np.clip(b, 0.008, 0.9)
        br = rng.random(n) < 0.035
        b = np.where(br, rng.uniform(0.6, 1.0, n), b)
        cr, cg, cb = 1.0, 0.74, 0.42
        c = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], 1) * 255.0
        sz = rng.uniform(0.8, 1.45, n).astype(np.float32)
        sz = np.where(br, sz * 1.8, sz)
        i0 = put(arrs, np.stack([x, yb, z], 1).astype(np.float32), c, sz, i0, N)
    print("  bar %.1fs" % (time.time() - t0))

    # ---------- 3) 4 条旋臂 26M（2 主 2 次）+ 暗尘带（内缘挖空，拒采 ~22%） ----------
    n_tot = int(N * 0.58)
    for arm in range(N_ARMS):
        n_arm = int(n_tot * ARM_W[arm] / sum(ARM_W) / 0.76)   # /0.76 补偿 dust lane 拒采
        d = 0
        while d < n_arm:
            n = min(CH, n_arm - d); d += n
            u = rng.random(n).astype(np.float32)
            r = 0.12 + 0.88 * u ** 0.92
            th0 = ARM_OFF[arm] + ARM_K * np.log(r / R0)
            th = th0 + rng.normal(0, 0.085, n).astype(np.float32)
            # 暗尘带：沿旋臂内缘（+0.055 rad）挖空一条带，模拟尘埃吸收
            lane = (th - (th0 + 0.048) + np.pi) % (2 * np.pi) - np.pi
            keep = ~((np.abs(lane) < 0.034) & (r > 0.20))
            r = r[keep]; th = th[keep]; n = len(r)
            if n == 0:
                continue
            w = 0.009 + 0.030 * r
            r2 = np.maximum(0.02, r + rng.normal(0, 1, n).astype(np.float32) * w * 0.55)
            x = r2 * np.cos(th); z = r2 * np.sin(th)
            y = rng.normal(0, 1, n).astype(np.float32) * (0.010 + 0.028 * np.exp(-r / 0.28))
            tt = np.clip(r2 + rng.normal(0, 0.05, n).astype(np.float32), 0, 1)
            cr, cg, cb = palette_arm(tt)
            # 星族色调抖动：34% 偏蓝、16% 偏暖（写实星系里星色并不均匀）
            tint = rng.random(n).astype(np.float32)
            blue = tint < 0.34
            warm = (tint >= 0.34) & (tint < 0.50)
            cr = np.where(blue, cr * 0.90, np.where(warm, cr * 1.06, cr)).astype(np.float32)
            cg = np.where(blue, cg * 0.97, cg).astype(np.float32)
            cb = np.where(blue, cb * 1.08, np.where(warm, cb * 0.86, cb)).astype(np.float32)
            b = rng.lognormal(np.log(0.032), 0.66, n).astype(np.float32)
            b = np.clip(b, 0.002, 0.24) * (1.0 + 0.85 * np.exp(-r2 / 0.26)).astype(np.float32)
            # 沿臂亮度起伏（成团/断续，避免均匀霓虹带）
            b *= (0.52 + 0.95 * (0.5 + 0.5 * np.sin(7.3 * th + 5.1 * r2 + arm * 2.1)).astype(np.float32)).astype(np.float32)
            if arm in (1, 3):
                b *= 0.70
            br = rng.random(n) < 0.012
            b = np.where(br, rng.uniform(0.35, 0.9, n).astype(np.float32), b)
            c = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], 1) * 255.0
            sz = rng.uniform(0.6, 1.2, n).astype(np.float32)
            sz = np.where(br, sz * 1.9, sz)
            i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, sz, i0, N)
    print("  arms %.1fs" % (time.time() - t0))

    # ---------- 4) HII 粉红星云结 0.9M ----------
    n_tot = int(N * 0.014)
    n_knots = 700
    # 预生成 knot 表
    kk_r = 0.20 + 0.80 * rng.random(n_knots).astype(np.float32) ** 0.85
    kk_arm = rng.integers(0, N_ARMS, n_knots)
    kk_th = np.array(ARM_OFF)[kk_arm] + ARM_K * np.log(kk_r / R0) + rng.normal(0, 0.07, n_knots).astype(np.float32)
    kk_x = kk_r * np.cos(kk_th); kk_z = kk_r * np.sin(kk_th)
    kk_y = rng.normal(0, 0.010, n_knots).astype(np.float32)
    kk_sig = (0.0045 + 0.010 * kk_r).astype(np.float32)
    kk_pink = rng.random(n_knots) < 0.72
    d = 0
    while d < n_tot:
        n = min(CH, n_tot - d); d += n
        j = rng.integers(0, n_knots, n)
        sig = kk_sig[j]
        x = kk_x[j] + rng.normal(0, 1, n).astype(np.float32) * sig
        z = kk_z[j] + rng.normal(0, 1, n).astype(np.float32) * sig
        y = kk_y[j] + rng.normal(0, 1, n).astype(np.float32) * sig * 0.5
        pk = kk_pink[j]
        cr = np.where(pk, 1.0, 0.64); cg = np.where(pk, 0.36, 0.80); cb = np.where(pk, 0.34, 1.0)
        b = rng.uniform(0.24, 0.78, n).astype(np.float32)
        c = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], 1) * 255.0
        i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, rng.uniform(0.55, 1.1, n).astype(np.float32), i0, N)
    print("  HII knots %.1fs" % (time.time() - t0))

    # ---------- 4b) OB 星团（年轻蓝白星团）1100 × 120 ----------
    n_ob = 1400; per_ob = 120
    ob_r = 0.16 + 0.84 * rng.random(n_ob).astype(np.float32) ** 0.85
    ob_arm = rng.integers(0, N_ARMS, n_ob)
    ob_th = np.array(ARM_OFF)[ob_arm] + ARM_K * np.log(ob_r / R0) + rng.normal(0.09, 0.055, n_ob).astype(np.float32)
    ob_x = ob_r * np.cos(ob_th); ob_z = ob_r * np.sin(ob_th)
    ob_y = rng.normal(0, 0.008, n_ob).astype(np.float32)
    ob_sig = rng.uniform(0.004, 0.014, n_ob).astype(np.float32)
    x = np.repeat(ob_x, per_ob) + rng.normal(0, 1, n_ob * per_ob).astype(np.float32) * np.repeat(ob_sig, per_ob)
    z = np.repeat(ob_z, per_ob) + rng.normal(0, 1, n_ob * per_ob).astype(np.float32) * np.repeat(ob_sig, per_ob)
    y = np.repeat(ob_y, per_ob) + rng.normal(0, 1, n_ob * per_ob).astype(np.float32) * np.repeat(ob_sig, per_ob) * 0.5
    b = rng.uniform(0.30, 0.85, n_ob * per_ob).astype(np.float32)
    c = np.stack([np.clip(b * 0.80, 0, 1), np.clip(b * 0.89, 0, 1), np.clip(b * 1.0, 0, 1)], 1) * 255.0
    i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, rng.uniform(0.8, 1.45, n_ob * per_ob).astype(np.float32), i0, N)
    print("  OB clumps %.1fs" % (time.time() - t0))

    # ---------- 4c) 暗尘带粒子 3%：沿内缘（+0.055 rad）棕褐色低亮尘 ----------
    n_tot = int(N * 0.04)
    for n in chunks(n_tot):
        arm = rng.integers(0, N_ARMS, n)
        r = 0.20 + 0.80 * rng.random(n).astype(np.float32) ** 0.9
        th = np.array(ARM_OFF)[arm] + ARM_K * np.log(r / R0) + 0.055 + rng.normal(0, 0.020, n).astype(np.float32)
        r2 = r + rng.normal(0, 1, n).astype(np.float32) * (0.010 + 0.020 * r)
        x = r2 * np.cos(th); z = r2 * np.sin(th)
        y = rng.normal(0, 1, n).astype(np.float32) * (0.007 + 0.012 * np.exp(-r / 0.3))
        b = rng.uniform(0.04, 0.16, n).astype(np.float32)
        c = np.stack([np.clip(b * 0.80, 0, 1), np.clip(b * 0.54, 0, 1), np.clip(b * 0.34, 0, 1)], 1) * 255.0
        i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, rng.uniform(0.7, 1.5, n).astype(np.float32), i0, N)
    print("  dust %.1fs" % (time.time() - t0))

    # ---------- 5) 盘面场星 4.5M ----------
    n_tot = int(N * 0.09)
    for n in chunks(n_tot):
        r = 0.05 + 1.02 * rng.random(n).astype(np.float32) ** 0.88
        th = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        x = r * np.cos(th); z = r * np.sin(th)
        y = rng.normal(0, 1, n).astype(np.float32) * (0.012 + 0.028 * np.exp(-r / 0.28))
        cr, cg, cb = palette_arm(np.clip(r, 0, 1))
        b = rng.lognormal(np.log(0.016), 0.62, n).astype(np.float32)
        b = np.clip(b, 0.002, 0.18)
        br = rng.random(n) < 0.012
        b = np.where(br, rng.uniform(0.4, 0.9, n).astype(np.float32), b)
        c = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], 1) * 255.0
        sz = rng.uniform(0.55, 1.2, n).astype(np.float32)
        sz = np.where(br, sz * 1.8, sz)
        i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, sz, i0, N)
    print("  field %.1fs" % (time.time() - t0))

    # ---------- 6) 银晕 2.2M（球状分布，压扁） ----------
    n_tot = int(N * 0.022)
    for n in chunks(n_tot):
        r = 0.10 + 1.05 * rng.random(n).astype(np.float32) ** 0.62
        cz = rng.uniform(-1, 1, n).astype(np.float32)
        ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        sr = np.sqrt(1 - cz * cz)
        x = r * sr * np.cos(ph); z = r * sr * np.sin(ph); y = r * cz * 0.62
        b = rng.lognormal(np.log(0.006), 0.55, n).astype(np.float32) * (0.5 + 0.8 * np.exp(-r / 0.5))
        b = np.clip(b, 0.002, 0.12)
        br = rng.random(n) < 0.02
        b = np.where(br, rng.uniform(0.25, 0.7, n).astype(np.float32), b)
        c = np.stack([np.clip(b * 0.95, 0, 1), np.clip(b * 0.86, 0, 1), np.clip(b * 0.72, 0, 1)], 1) * 255.0
        i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, rng.uniform(0.55, 1.15, n).astype(np.float32), i0, N)
    print("  halo %.1fs" % (time.time() - t0))

    # ---------- 7) 球状星团 160 个 × 2500 = 0.4M ----------
    n_cl = 80; per = 1200
    rr = 0.10 + 0.95 * rng.random(n_cl).astype(np.float32) ** 0.55
    cz = rng.uniform(-1, 1, n_cl).astype(np.float32); ph = rng.uniform(0, 2 * np.pi, n_cl).astype(np.float32)
    sr = np.sqrt(1 - cz * cz)
    cx = rr * sr * np.cos(ph); czz = rr * sr * np.sin(ph); cy = rr * cz * 0.55
    x = np.repeat(cx, per) + rng.normal(0, 0.006, n_cl * per).astype(np.float32)
    y = np.repeat(cy, per) + rng.normal(0, 0.006, n_cl * per).astype(np.float32)
    z = np.repeat(czz, per) + rng.normal(0, 0.006, n_cl * per).astype(np.float32)
    b = rng.uniform(0.16, 0.48, n_cl * per).astype(np.float32)
    c = np.stack([np.clip(b * 1.0, 0, 1), np.clip(b * 0.85, 0, 1), np.clip(b * 0.60, 0, 1)], 1) * 255.0
    i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, rng.uniform(0.75, 1.25, n_cl * per).astype(np.float32), i0, N)
    print("  globulars %.1fs" % (time.time() - t0))

    # ---------- 8) 大小麦哲伦云（两个小卫星星系）1.3M ----------
    for (sx, sy, sz, sig, cnt, cb_, cg_, cr_) in [(0.97, -0.20, 0.42, 0.026, 0.34, 1.0, 0.90, 0.82),
                                                  (0.80, -0.26, 0.16, 0.016, 0.18, 1.0, 0.84, 0.72)]:
        n_tot = int(N * 0.026 * cnt)
        for n in chunks(n_tot):
            x = sx + rng.normal(0, sig * 1.7, n) + rng.normal(0, sig, n) * 0.4
            z = sz + rng.normal(0, sig * 0.8, n)
            y = sy + rng.normal(0, sig * 0.65, n)
            b = rng.lognormal(np.log(0.016), 0.65, n).astype(np.float32)
            b = np.clip(b, 0.002, 0.14)
            br = rng.random(n) < 0.02
            b = np.where(br, rng.uniform(0.25, 0.6, n).astype(np.float32), b)
            c = np.stack([np.clip(b * 0.82, 0, 1), np.clip(b * 0.90, 0, 1), np.clip(b * 1.0, 0, 1)], 1) * 255.0
            i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, rng.uniform(0.65, 1.35, n).astype(np.float32), i0, N)
    print("  satellites %.1fs" % (time.time() - t0))

    # ---------- 9) 前景亮星（4 芒 flare）~24 颗 ----------
    nfl = 26
    for k in range(nfl):
        if k < 16:
            th = rng.uniform(0, 2 * np.pi); rr = rng.uniform(0.2, 0.95)
            fx, fz = rr * np.cos(th), rr * np.sin(th)
            fy = rng.normal(0, 0.01)
        else:
            fx = rng.uniform(-2.2, 2.2); fy = rng.uniform(-0.9, 0.9); fz = rng.uniform(-0.8, 0.8)
        c0 = np.array([fx, fy, fz], np.float32)
        cp = c0[None, :] + rng.normal(0, 0.0015, (12, 3)).astype(np.float32)
        i0 = put(arrs, cp, np.tile(np.array([[255, 246, 232]], np.float32), (12, 1)), rng.uniform(1.6, 2.6, 12).astype(np.float32), i0, N)
        L = rng.uniform(0.035, 0.075) if k < 16 else rng.uniform(0.05, 0.10)
        nr = 16
        for d in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            tt = np.linspace(0.08, 1.0, nr).astype(np.float32) * L
            rp = np.stack([fx + d[0] * tt, np.full(nr, fy), fz + d[1] * tt], 1) + rng.normal(0, 0.0008, (nr, 3)).astype(np.float32)
            br = (1.0 - 0.85 * tt / L) * rng.uniform(0.7, 1.0, nr).astype(np.float32)
            rc = np.stack([br * 1.0, br * 0.95, br * 0.85], 1) * 255.0
            i0 = put(arrs, np.tile(rp.astype(np.float32), (2, 1)), np.tile(rc, (2, 1)), np.tile(np.maximum(0.5, 0.9 * (1 - 0.5 * tt / L)), 2).astype(np.float32), i0, N)

    # ---------- 10) 远景星场 380k（不再铺满背景） ----------
    n_far = min(N - i0, 60_000)
    for n in chunks(n_far):
        x = rng.uniform(-3.0, 3.0, n).astype(np.float32)
        y = rng.uniform(-1.45, 1.45, n).astype(np.float32)
        z = rng.uniform(-1.1, 1.1, n).astype(np.float32)
        k = len(x)
        fam = rng.random(k)
        b = rng.uniform(0.08, 0.60, k).astype(np.float32) ** 1.8
        c = np.where(fam[:, None] < 0.45, np.array([0.85, 0.92, 1.0], np.float32),
                     np.where(fam[:, None] < 0.75, np.array([1.0, 0.93, 0.80], np.float32), np.array([1.0, 0.75, 0.86], np.float32)))
        c = c * b[:, None] * 255.0
        sz = rng.uniform(0.7, 1.7, k).astype(np.float32)
        big = rng.random(k) < 0.05
        sz[big] = rng.uniform(1.9, 2.8, int(big.sum())).astype(np.float32)
        i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, sz, i0, N)

    print("  far field %.1fs  i0=%d" % (time.time() - t0, i0))
    # ---------- 11) 余量 → 额外盘面场星（贴近星系，不污染背景） ----------
    n_rest = N - i0
    for n in chunks(n_rest):
        r = 0.05 + 1.05 * rng.random(n).astype(np.float32) ** 0.88
        th = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        x = r * np.cos(th); z = r * np.sin(th)
        y = rng.normal(0, 1, n).astype(np.float32) * (0.012 + 0.028 * np.exp(-r / 0.28))
        cr, cg, cb = palette_arm(np.clip(r, 0, 1))
        b = rng.lognormal(np.log(0.014), 0.62, n).astype(np.float32)
        b = np.clip(b, 0.002, 0.16)
        br = rng.random(n) < 0.012
        b = np.where(br, rng.uniform(0.3, 0.7, n).astype(np.float32), b)
        c = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], 1) * 255.0
        sz = rng.uniform(0.55, 1.2, n).astype(np.float32)
        sz = np.where(br, sz * 1.8, sz)
        i0 = put(arrs, np.stack([x, y, z], 1).astype(np.float32), c, sz, i0, N)
    print("  extra field %.1fs  total i0=%d / %d" % (time.time() - t0, i0, N))
    assert i0 == N, (i0, N)
    # 缩放：归一化 → world（R_W）
    arrs["pos"] *= np.float32(R_W)
    OUT.mkdir(parents=True, exist_ok=True)
    outp = Path(a.out)
    with open(outp, "wb") as f:
        f.write(HDR)
        f.write(np.array([1, N, 0, 0, 0], np.uint32).tobytes())
        arrs["pos"].tofile(f); arrs["col"].tofile(f); arrs["size"].tofile(f)
    meta = {"shot": "milkyway_mini", "particles": int(N), "seed": a.seed, "R_W": R_W,
            "structure": "bar + bulge + 4 arms (2 major, 2 minor) + HII knots + globulars + halo + LMC/SMC + far field",
            "note": "normalized radius 1 → world 0.50 (mini); camera dist ~3.05, pitch -32"}
    (outp.parent / "mw_mini.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  → %s  %.1f MB  (%.1fs)" % (outp.name, outp.stat().st_size / 1048576, time.time() - t0))


if __name__ == "__main__":
    main()
