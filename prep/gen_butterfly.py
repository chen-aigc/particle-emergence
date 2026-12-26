# -*- coding: utf-8 -*-
"""3D 粒子蝴蝶（参考图：蓝紫碎闪 + 青绿脉络 + 白色核心 + 细线轮廓 + 触角）。

结构（世界坐标：x 右, y 上, z 朝相机）：
    · 前翅 / 后翅：PIL 画平滑多边形 mask → 按径向渐变取色（青绿 → 蓝 → 紫 → 淡紫）
      粒子随机撒（ glitter）：多数暗、少量亮闪点
    · 翅脉：从翅根呈放射状到外缘的曲线（亮青线）
    · 轮廓：翅缘描边（细亮线）
    · 身体：头 / 胸 / 腹 + 白色发光核心；触角两条曲线 + 端部小棒
    · 3D：翅膀 z = 0.10*(|x|/0.9)^1.3 + 0.05*y + 0.03(前翅)（微微 V 形上翘）
          腹部往后收（z 负）；相机环绕时前/后翅、身体之间有视差

用法：
    python prep/gen_butterfly.py --out shots/butterfly/butterfly.bin
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import splprep, splev

sys.stdout.reconfigure(encoding="utf-8")
HDR_MAGIC = b"PTC1"
W, H = 1920, 1080
DIST, FOV = 3.6, 24.0
F = (H * 0.5) / np.tan(np.deg2rad(FOV * 0.5))
K = DIST / F * 1.27      # 再缩（环绕 ±18° 时不切边）


def write_ptc1(path, pos, col, size, meta):
    n = pos.shape[0]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(path, "wb") as f:
        f.write(HDR_MAGIC)
        f.write(np.array([1, n, 0, 0, 0], dtype=np.uint32).tobytes())
        pos.astype(np.float32, copy=False).tofile(f)
        col.astype(np.uint8, copy=False).tofile(f)
        size.astype(np.float32, copy=False).tofile(f)
    meta = dict(meta)
    meta.update({"magic": "PTC1", "version": 1, "n": int(n), "file_bytes": path.stat().st_size})
    (path.parent / (path.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  写出 %s：%.1f MB（%.1f s）" % (path, path.stat().st_size / 1048576, time.time() - t0))


def w2p(x, y):
    return (W * 0.5 + x / K, H * 0.5 - y / K)


def p2w(px, py):
    return (px - W * 0.5) * K, (H * 0.5 - py) * K


def smooth_closed(ctrl, n=260):
    pts = np.array(ctrl, dtype=np.float32)
    tck, u = splprep([pts[:, 0], pts[:, 1]], s=0, per=1, k=3)
    uu = np.linspace(0, 1, n)
    x, y = splev(uu, tck)
    return np.stack([x, y], axis=1)


def spline_open(ctrl, n=160):
    pts = np.array(ctrl, dtype=np.float32)
    tck, u = splprep([pts[:, 0], pts[:, 1]], s=0, k=min(3, len(pts) - 1))
    uu = np.linspace(0, 1, n)
    x, y = splev(uu, tck)
    return np.stack([x, y], axis=1)


# 右半翅控制点（镜像得到左半）
FORE = [(0.06, 0.06), (0.14, 0.30), (0.34, 0.50), (0.62, 0.62), (0.86, 0.58),
        (0.97, 0.44), (0.90, 0.27), (0.76, 0.11), (0.56, 0.00), (0.34, -0.045), (0.16, 0.00)]
HIND = [(0.055, -0.02), (0.30, -0.04), (0.52, -0.12), (0.68, -0.28), (0.68, -0.46),
        (0.56, -0.60), (0.36, -0.72), (0.27, -0.87), (0.22, -0.72), (0.18, -0.54),
        (0.12, -0.32), (0.07, -0.14)]


def make_masks():
    imF = Image.new("L", (W, H), 0)
    imH = Image.new("L", (W, H), 0)
    dF = ImageDraw.Draw(imF)
    dH = ImageDraw.Draw(imH)
    fpoly = smooth_closed(FORE, 300)
    hpoly = smooth_closed(HIND, 300)
    for sgn in (1, -1):
        pf = [(w2p(sgn * x, y)) for x, y in fpoly]
        ph = [(w2p(sgn * x, y)) for x, y in hpoly]
        dF.polygon(pf, fill=255)
        dH.polygon(ph, fill=255)
    mf = np.asarray(imF) > 127
    mh = np.asarray(imH) > 127
    # 后翅被前翅盖住的部分不重复算（视觉上被前翅遮住）→ 后翅 mask 减去前翅
    mh = mh & ~mf
    return mf, mh, fpoly, hpoly


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=r"D:\deepseek文件区\粒子涌现\shots\butterfly\butterfly.bin")
    ap.add_argument("--seed", type=int, default=20261228)
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    t0 = time.time()

    mf, mh, fpoly, hpoly = make_masks()
    print("  前翅 mask %d px, 后翅 %d px" % (mf.sum(), mh.sum()))

    pos_list, col_list, sz_list = [], [], []

    def add(p, c, s):
        pos_list.append(np.asarray(p, dtype=np.float32))
        col_list.append(np.asarray(c, dtype=np.float32))
        sz_list.append(np.asarray(s, dtype=np.float32))

    # ---------- ① 翅面碎闪 ----------
    n_wing = 2_800_000
    n_f = int(n_wing * mf.sum() / (mf.sum() + mh.sum()))
    n_h = n_wing - n_f

    def wing_particles(mask, n, is_fore):
        ys, xs = np.nonzero(mask)
        idx = rng.integers(0, len(xs), n)
        px = xs[idx].astype(np.float32) + rng.uniform(-0.5, 0.5, n).astype(np.float32)
        py = ys[idx].astype(np.float32) + rng.uniform(-0.5, 0.5, n).astype(np.float32)
        wx, wy = p2w(px, py)
        r = np.sqrt(wx * wx + wy * wy).astype(np.float32)
        ang = np.arctan2(wy, wx).astype(np.float32)        # 仰角
        # 径向渐变：内青绿 → 蓝 → 外紫 → 尖淡紫
        t = np.clip(r / 0.95, 0, 1).astype(np.float32)
        t = np.clip(t + 0.10 * rng.standard_normal(n).astype(np.float32), 0, 1)
        stops = np.array([0.0, 0.38, 0.72, 1.0], dtype=np.float32)
        cols = np.array([[0.00, 0.92, 0.70],
                         [0.04, 0.42, 1.00],
                         [0.42, 0.12, 1.00],
                         [0.68, 0.55, 1.00]], dtype=np.float32)
        cr = np.interp(t, stops, cols[:, 0]).astype(np.float32)
        cg = np.interp(t, stops, cols[:, 1]).astype(np.float32)
        cb = np.interp(t, stops, cols[:, 2]).astype(np.float32)
        # 后翅偏紫
        if not is_fore:
            cr = np.clip(cr * 1.10 + 0.05, 0, 1); cg = cg * 0.92; cb = np.clip(cb * 1.05, 0, 1)
        # 亮部：多数暗 + 重尾闪点
        b = rng.lognormal(mean=np.log(0.11), sigma=0.55, size=n).astype(np.float32)
        b = np.clip(b, 0.025, 0.55)
        spark = rng.random(n) < 0.028
        b = np.where(spark, rng.uniform(0.55, 1.0, n).astype(np.float32), b)
        # 沿翅脉方向稍亮（取 |sin(3*ang)| 的细条）
        veinband = 0.55 + 0.45 * np.abs(np.cos(7.0 * ang + 0.8))
        b = b * veinband
        c0 = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], axis=1)
        c0 = np.clip(c0 + (c0 - c0.mean(axis=1, keepdims=True)) * 0.55, 0, 1)   # 提饱和
        c = c0 * 255.0
        sz = rng.uniform(0.55, 1.2, n).astype(np.float32)
        sz = np.where(spark, sz * 2.0, sz)
        # 3D：翅膀微微上翘（越往外 z 越大）+ 前翅略高 + 抖动
        z = (0.11 * np.power(np.abs(wx) / 0.95, 1.3) + 0.05 * wy
             + (0.035 if is_fore else -0.015)
             + rng.normal(0, 0.010, n)).astype(np.float32)
        return np.stack([wx, wy, z], axis=1).astype(np.float32), c, sz

    p, c, s = wing_particles(mf, n_f, True); add(p, c, s)
    p, c, s = wing_particles(mh, n_h, False); add(p, c, s)
    print("    翅面 %.1fs" % (time.time() - t0))

    # ---------- ①b 亮闪点：每处叠 6 粒 → 白/青亮星 ----------
    t1 = time.time()
    for mask, is_fore, ns in [(mf, True, 21000), (mh, False, 16000)]:
        ys, xs = np.nonzero(mask)
        idx = rng.integers(0, len(xs), ns)
        px = xs[idx].astype(np.float32) + rng.uniform(-0.5, 0.5, ns).astype(np.float32)
        py = ys[idx].astype(np.float32) + rng.uniform(-0.5, 0.5, ns).astype(np.float32)
        wx, wy = p2w(px, py)
        r = np.sqrt(wx * wx + wy * wy).astype(np.float32)
        tt = np.clip(r / 0.95, 0, 1).astype(np.float32)
        # 内青白 → 外淡紫白
        cr = 0.62 + 0.32 * tt
        cg = 0.99 - 0.08 * tt
        cb = 0.97 + 0.03 * tt
        z = (0.11 * np.power(np.abs(wx) / 0.95, 1.3) + 0.05 * wy
             + (0.045 if is_fore else 0.0) + rng.normal(0, 0.008, ns)).astype(np.float32)
        gp = np.repeat(np.stack([wx, wy, z], axis=1), 6, axis=0)
        gc = np.repeat(np.stack([cr, cg, cb], axis=1) * 255.0, 6, axis=0)
        gs = np.repeat(rng.uniform(1.7, 2.9, ns).astype(np.float32), 6)
        add(gp, gc, gs)
    print("    亮闪点 %.1fs" % (time.time() - t1))

    # ---------- ①c 细密网状纹理（绕翅根的弧线 × 射线，细青线，叠在翅面上） ----------
    t1 = time.time()
    root_x, root_y = 0.06, 0.04
    arc_step, ray_n = 0.050, 30
    for mask, is_fore, ncand in [(mf, True, 2_600_000), (mh, False, 1_800_000)]:
        ys, xs = np.nonzero(mask)
        idx = rng.integers(0, len(xs), ncand)
        px = xs[idx].astype(np.float32) + rng.uniform(-0.5, 0.5, ncand).astype(np.float32)
        py = ys[idx].astype(np.float32) + rng.uniform(-0.5, 0.5, ncand).astype(np.float32)
        wx, wy = p2w(px, py)
        dx = np.abs(wx) - root_x
        dy = wy - root_y
        r = np.sqrt(dx * dx + dy * dy).astype(np.float32) + 1e-5
        th = np.arctan2(dy, dx).astype(np.float32)
        # 弧线：半径方向周期
        pr = (r / arc_step) % 1.0
        d_arc = np.minimum(pr, 1.0 - pr) * arc_step
        # 射线：角度方向周期
        ray_step = 2 * np.pi / ray_n
        pt = (th / ray_step) % 1.0
        d_ray = np.minimum(pt, 1.0 - pt) * ray_step * r
        dist = np.minimum(d_arc, d_ray)
        width = 0.0028
        wgt = np.clip(1.0 - dist / width, 0, 1) ** 1.5
        keep = rng.random(ncand) < wgt * 0.45
        wx = wx[keep]; wy = wy[keep]
        nm = len(wx)
        z = (0.11 * np.power(np.abs(wx) / 0.95, 1.3) + 0.05 * wy
             + (0.055 if is_fore else 0.01) + rng.normal(0, 0.004, nm)).astype(np.float32)
        b = rng.uniform(0.06, 0.20, nm).astype(np.float32)
        sp = rng.random(nm) < 0.02
        b = np.where(sp, 0.55, b)
        cc = np.stack([b * 0.36, b * 0.86, b * 0.95], axis=1) * 255.0
        szz = np.where(sp, rng.uniform(1.1, 1.7, nm), rng.uniform(0.6, 0.95, nm)).astype(np.float32)
        add(np.stack([wx, wy, z], axis=1), cc, szz)
        print("    网状纹理 %d 粒（%s）" % (nm, "前" if is_fore else "后"))
    print("    网格 %.1fs" % (time.time() - t1))

    # ---------- ② 翅脉（亮青线） ----------
    t1 = time.time()
    veins = []
    # 前翅：翅根 → 外缘
    for end in [(0.93, 0.46), (0.90, 0.34), (0.83, 0.22), (0.72, 0.11), (0.58, 0.02), (0.44, -0.02)]:
        mid = ((0.07 + end[0]) * 0.5 + 0.03, (0.06 + end[1]) * 0.5 + 0.03)
        veins.append([(0.07, 0.06), mid, end])
    # 后翅
    for end in [(0.66, -0.30), (0.67, -0.45), (0.58, -0.58), (0.41, -0.68), (0.28, -0.84)]:
        mid = ((0.07 + end[0]) * 0.5 + 0.02, (-0.02 + end[1]) * 0.5 - 0.02)
        veins.append([(0.07, -0.03), mid, end])
    n_per_vein = 24000
    for vi, ctrl in enumerate(veins):
        curve = spline_open(ctrl, 120)              # (120,2) right half
        for sgn in (1, -1):
            cx = curve[:, 0] * sgn
            cy = curve[:, 1]
            # 沿曲线采样（按弧长近似均匀）
            idx = rng.integers(0, len(curve), n_per_vein)
            jit = rng.normal(0, 0.0018, n_per_vein).astype(np.float32)
            wx = cx[idx].astype(np.float32) + jit
            wy = cy[idx].astype(np.float32) + jit
            z = (0.11 * np.power(np.abs(wx) / 0.95, 1.3) + 0.05 * wy + 0.04
                 + rng.normal(0, 0.004, n_per_vein)).astype(np.float32)
            b = rng.uniform(0.22, 0.65, n_per_vein).astype(np.float32)
            sp = rng.random(n_per_vein) < 0.05
            b = np.where(sp, np.minimum(1.0, b * 2.0), b)
            cc = np.stack([b * 0.30, b * 0.88, b * 0.95], axis=1) * 255.0
            sz = np.where(sp, rng.uniform(1.2, 1.8, n_per_vein), rng.uniform(0.6, 1.05, n_per_vein)).astype(np.float32)
            add(np.stack([wx, wy, z], axis=1), cc, sz)
    print("    翅脉 %.1fs" % (t1 - t0))

    # ---------- ③ 轮廓线 ----------
    t1 = time.time()
    n_out = 90000
    for poly, is_fore in [(fpoly, True), (hpoly, False)]:
        for sgn in (1, -1):
            cx = poly[:, 0] * sgn
            cy = poly[:, 1]
            idx = rng.integers(0, len(poly), n_out)
            wx = cx[idx].astype(np.float32) + rng.normal(0, 0.0012, n_out).astype(np.float32)
            wy = cy[idx].astype(np.float32) + rng.normal(0, 0.0012, n_out).astype(np.float32)
            z = (0.11 * np.power(np.abs(wx) / 0.95, 1.3) + 0.05 * wy + 0.04
                 + rng.normal(0, 0.003, n_out)).astype(np.float32)
            b = rng.uniform(0.30, 0.75, n_out).astype(np.float32)
            sp = rng.random(n_out) < 0.06
            b = np.where(sp, 1.0, b)
            cc = np.stack([b * 0.72, b * 0.95, b * 1.0], axis=1) * 255.0
            sz = np.where(sp, rng.uniform(1.2, 1.8, n_out), rng.uniform(0.65, 1.1, n_out)).astype(np.float32)
            add(np.stack([wx, wy, z], axis=1), cc, sz)
    print("    轮廓 %.1fs" % (t1 - t0))

    # ---------- ④ 身体：头 / 胸 / 腹 ----------
    t1 = time.time()
    def ellipsoid(n, cx, cy, rx, ry, zc):
        u = rng.random(n).astype(np.float32)
        th = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        rr = np.sqrt(u)
        wx = cx + rx * rr * np.cos(th)
        wy = cy + ry * rr * np.sin(th)
        z = zc + rng.normal(0, 0.026, n).astype(np.float32) - 0.16 * (wy - cy) * (1 if cy < 0 else 0)
        return wx.astype(np.float32), wy.astype(np.float32), z.astype(np.float32)

    n_thorax, n_abd, n_head = 520000, 380000, 160000
    tx, ty, tz = ellipsoid(n_thorax, 0, 0.02, 0.055, 0.13, 0.12)
    ax, ay, az = ellipsoid(n_abd, 0, -0.20, 0.040, 0.20, 0.04)
    hx, hy, hz = ellipsoid(n_head, 0, 0.18, 0.040, 0.045, 0.13)
    for (bx, by, bz, n) in [(tx, ty, tz, n_thorax), (ax, ay, az, n_abd), (hx, hy, hz, n_head)]:
        b = rng.uniform(0.10, 0.42, n).astype(np.float32)
        sp = rng.random(n) < 0.05
        b = np.where(sp, 0.9, b)
        cc = np.stack([b * 0.55, b * 0.88, b * 0.98], axis=1) * 255.0
        szs = np.where(sp, 1.5, rng.uniform(0.6, 1.1, n)).astype(np.float32)
        add(np.stack([bx, by, bz], axis=1), cc, szs)

    # 白色核心光团（叠粒）
    n_core = 9000
    cx0 = rng.normal(0, 0.030, n_core).astype(np.float32)
    cy0 = rng.normal(0.02, 0.075, n_core).astype(np.float32)
    cz0 = 0.15 + rng.normal(0, 0.02, n_core).astype(np.float32)
    cc = np.tile(np.array([[255, 250, 235]], dtype=np.float32), (n_core, 1))
    add(np.stack([cx0, cy0, cz0], axis=1), cc, rng.uniform(1.6, 3.0, n_core).astype(np.float32))

    # 触角：两条曲线 + 端部小棒
    for sgn in (1, -1):
        ctrl = [(0.015 * sgn, 0.21), (0.06 * sgn, 0.36), (0.13 * sgn, 0.52), (0.22 * sgn, 0.61), (0.30 * sgn, 0.66)]
        curve = spline_open(ctrl, 120)
        idx = rng.integers(0, len(curve), 32000)
        wx = curve[idx, 0].astype(np.float32) + rng.normal(0, 0.0013, 32000).astype(np.float32)
        wy = curve[idx, 1].astype(np.float32) + rng.normal(0, 0.0013, 32000).astype(np.float32)
        z = (0.13 - 0.10 * (wy / 0.66) + rng.normal(0, 0.004, 32000)).astype(np.float32)
        b = rng.uniform(0.25, 0.7, 32000).astype(np.float32)
        sp = rng.random(32000) < 0.06
        b = np.where(sp, 1.0, b)
        cc = np.stack([b * 0.75, b * 0.92, b * 1.0], axis=1) * 255.0
        add(np.stack([wx, wy, z], axis=1), cc, rng.uniform(0.6, 1.1, 32000).astype(np.float32))
        # 端部小棒
        ex, ey = float(curve[-1, 0]), float(curve[-1, 1])
        k = 7000
        bx = ex + rng.normal(0, 0.010, k).astype(np.float32)
        by = ey + rng.normal(0, 0.016, k).astype(np.float32)
        bz = 0.03 + rng.normal(0, 0.006, k).astype(np.float32)
        b = rng.uniform(0.35, 0.8, k).astype(np.float32)
        cc = np.stack([b * 0.8, b * 0.95, b * 1.0], axis=1) * 255.0
        add(np.stack([bx, by, bz], axis=1), cc, rng.uniform(0.7, 1.3, k).astype(np.float32))
    print("    身体/触角 %.1fs" % (t1 - t0))

    # ---------- ⑤ 青绿光晕（翅后） ----------
    t1 = time.time()
    m_all = mf | mh
    ys, xs = np.nonzero(m_all)
    ng = 420000
    idx = rng.integers(0, len(xs), ng)
    gpx = xs[idx].astype(np.float32) + rng.normal(0, 13, ng).astype(np.float32)
    gpy = ys[idx].astype(np.float32) + rng.normal(0, 13, ng).astype(np.float32)
    gwx, gwy = p2w(gpx, gpy)
    gp = np.stack([gwx, gwy, np.full(ng, -0.12, dtype=np.float32)], axis=1).astype(np.float32)
    gb = rng.uniform(0.008, 0.028, ng).astype(np.float32)
    gc = np.stack([gb * 0.45, gb * 0.85, gb * 1.0], axis=1) * 255.0
    add(gp, gc, rng.uniform(2.5, 7.0, ng).astype(np.float32))
    print("    光晕 %.1fs" % (time.time() - t1))

    # ---------- ⑥ 尘 / bokeh ----------
    nd = 260000
    dp = np.stack([rng.uniform(-1.5, 1.5, nd), rng.uniform(-0.9, 0.9, nd), rng.uniform(-0.9, 0.0, nd)], axis=1)
    db = rng.uniform(0.0015, 0.010, nd).astype(np.float32)
    dc = np.stack([db * 0.55, db * 0.85, db * 1.0], axis=1) * 255.0
    add(dp, dc, rng.uniform(0.6, 1.5, nd).astype(np.float32))
    nb = 220
    bp = np.stack([rng.uniform(-1.3, 1.3, nb), rng.uniform(-0.8, 0.8, nb), rng.uniform(-0.7, -0.2, nb)], axis=1)
    bb = rng.uniform(0.003, 0.012, nb).astype(np.float32)
    bc = np.stack([bb * 0.5, bb * 0.8, bb * 1.0], axis=1) * 255.0
    add(bp, bc, rng.uniform(6.0, 16.0, nb).astype(np.float32))

    pos = np.concatenate(pos_list)
    col = np.concatenate(col_list)
    size = np.concatenate(sz_list)
    print("  合计 %d 粒（%.1f MB）" % (len(pos), len(pos) * 19 / 1048576))
    meta = {"shot": "butterfly", "particles": int(len(pos)), "seed": a.seed,
            "hint": {"dist": 3.6, "fov_y_deg": 24, "exposure": 0.09, "bloom": 0.15, "bloom_thresh": 0.5}}
    write_ptc1(a.out, pos, col, size, meta)
    print("  总耗时 %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
