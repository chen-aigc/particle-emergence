# -*- coding: utf-8 -*-
"""上亿粒子版星海漩涡（暖金核 → 玫红/洋红旋臂 → 蓝紫外缘，像参考图那种彩色星云银河）。

结构（盘面 XZ，y 厚度，相机 pitch 俯视）：
    · 旋臂 80M：3 条对数螺旋，宽旋臂 + 径向散开；颜色按半径：金橙→玫红→洋红→紫→蓝紫
    · 核 8M：暖金密集核，高亮 → 白热中心 + 金色光晕
    · 场星 5M+：全盘随机星点（蓝白/粉/紫）
    · 雾 4M：大尺寸柔光点（粉/紫/蓝）→ 星云底色
    · 大亮星 ~50 颗（4 芒 flare）
    · 尘埃 / bokeh

分块生成（每块 4M）控制内存；输出 PTC1（~1.9 GB / 1 亿粒）。

用法：
    python prep/gen_galaxy100m.py --particles 100000000 --out shots/galaxy/galaxy_100m.bin
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
HDR_MAGIC = b"PTC1"
ARM_K = 2.05
R_MIN, R_MAX = 0.05, 1.06
N_ARMS = 3
CH = 4_000_000


def palette(t):
    """t ∈ [0,1] 半径归一化 → 颜色 (r,g,b) 0..1：金橙→玫红→洋红→紫→蓝紫。"""
    t = np.clip(t, 0, 1).astype(np.float32)
    stops = np.array([0.0, 0.16, 0.34, 0.52, 0.70, 0.86, 1.0], dtype=np.float32)
    cols = np.array([[1.00, 0.84, 0.44],
                     [1.00, 0.58, 0.26],
                     [1.00, 0.26, 0.40],
                     [0.96, 0.16, 0.62],
                     [0.62, 0.20, 0.97],
                     [0.32, 0.26, 1.00],
                     [0.20, 0.40, 1.00]], dtype=np.float32)
    r = np.interp(t, stops, cols[:, 0]).astype(np.float32)
    g = np.interp(t, stops, cols[:, 1]).astype(np.float32)
    b = np.interp(t, stops, cols[:, 2]).astype(np.float32)
    m = (r + g + b) / 3.0
    r = np.clip(m + (r - m) * 1.35, 0, 1); g = np.clip(m + (g - m) * 1.35, 0, 1); b = np.clip(m + (b - m) * 1.35, 0, 1)
    return r, g, b


def write_ptc1(path, pos, col, size, meta):
    n = pos.shape[0]
    with open(path, "wb") as f:
        f.write(HDR_MAGIC)
        f.write(np.array([1, n, 0, 0, 0], dtype=np.uint32).tobytes())
        pos.astype(np.float32, copy=False).tofile(f)
        col.astype(np.uint8, copy=False).tofile(f)
        size.astype(np.float32, copy=False).tofile(f)
    meta = dict(meta)
    meta.update({"magic": "PTC1", "version": 1, "n": int(n), "file_bytes": Path(path).stat().st_size})
    (Path(path).parent / "galaxy_100m.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")



def star_poly_radius(phi, n_pts=5, r_in=0.45, r_out=1.0):
    verts = []
    for k in range(2 * n_pts):
        ang = np.pi / 2 + k * np.pi / n_pts
        rr = r_out if k % 2 == 0 else r_in
        verts.append((rr * np.cos(ang), rr * np.sin(ang)))
    verts = np.array(verts)
    d = np.stack([np.cos(phi), np.sin(phi)], axis=1)
    best = np.full(phi.shape, 0.0, dtype=np.float32)
    for k in range(len(verts)):
        a = verts[k]; b = verts[(k + 1) % len(verts)]; e = b - a
        den = d[:, 0] * e[1] - d[:, 1] * e[0]
        t_ = (a[0] * e[1] - a[1] * e[0]) / np.where(np.abs(den) < 1e-8, 1e-8, den)
        u_ = (a[0] * d[:, 1] - a[1] * d[:, 0]) / np.where(np.abs(den) < 1e-8, 1e-8, den)
        ok = (t_ > 0) & (u_ >= 0) & (u_ <= 1)
        best = np.where(ok & (t_ > best), t_, best)
    return best


def icon_outline(kind, n):
    if kind == "heart":
        tt = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        x = 16 * np.sin(tt) ** 3
        y = 13 * np.cos(tt) - 5 * np.cos(2 * tt) - 2 * np.cos(3 * tt) - np.cos(4 * tt)
        return x / 17, y / 17
    if kind == "bubble":
        ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        x = 0.85 * np.cos(ph); y = 0.58 * np.sin(ph) + 0.14
        nt = int(n * 0.16)
        x[:nt] = rng.uniform(-0.66, -0.16, nt)
        y[:nt] = rng.uniform(-0.98, -0.52, nt)
        return x, y
    ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
    if kind == "play":
        rb = star_poly_radius(ph, 3, 0.62, 1.0); return rb * np.cos(ph) * 0.9 + 0.06, rb * np.sin(ph) * 0.9
    if kind == "star":
        rb = star_poly_radius(ph, 5, 0.42, 1.0); return rb * np.cos(ph), rb * np.sin(ph) * 0.95
    rb = star_poly_radius(ph, 4, 0.30, 1.0); return rb * np.cos(ph) * 0.95, rb * np.sin(ph) * 0.95


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=100_000_000)
    ap.add_argument("--out", default=r"D:\deepseek文件区\粒子涌现\shots\galaxy\galaxy_100m.bin")
    ap.add_argument("--seed", type=int, default=20261230)
    ap.add_argument("--exposure", type=float, default=0.05)
    ap.add_argument("--memmap", type=int, default=0)
    a = ap.parse_args(argv)
    global rng
    rng = np.random.default_rng(a.seed)
    N = a.particles
    BF = 100_000_000.0 / N   # 粒子变多时把大组亮度同比压低（曝光/外观保持 100M 时的样子）
    t0 = time.time()
    if a.memmap:
        op = Path(a.out); op.parent.mkdir(parents=True, exist_ok=True)
        total = 24 + N * 19
        with open(op, 'wb') as f:
            f.write(HDR_MAGIC)
            f.write(np.array([1, N, 0, 0, 0], dtype=np.uint32).tobytes())
            f.truncate(total)
        pos = np.memmap(op, dtype=np.float32, mode='r+', offset=24, shape=(N, 3))
        col = np.memmap(op, dtype=np.uint8, mode='r+', offset=24 + N * 12, shape=(N, 3))
        size = np.memmap(op, dtype=np.float32, mode='r+', offset=24 + N * 12 + N * 3, shape=(N,))
        print('  memmap:', op, '%.0f MB' % (op.stat().st_size / 1048576))
    else:
        pos = np.empty((N, 3), dtype=np.float32)
        col = np.empty((N, 3), dtype=np.uint8)
        size = np.empty(N, dtype=np.float32)
    i0 = 0

    def flushmm():
        if a.memmap:
            pos.flush(); col.flush(); size.flush()

    def put(p, c, s):
        nonlocal i0
        k = p.shape[0]
        if i0 + k > N:
            k = N - i0
        pos[i0:i0 + k] = p[:k]
        col[i0:i0 + k] = np.clip(c[:k], 0, 255).astype(np.uint8)
        size[i0:i0 + k] = s[:k]
        i0 += k

    # ---------- 旋臂 80% ----------
    n_arm = int(N * 0.80)
    done = 0
    while done < n_arm:
        n = min(CH, n_arm - done)
        s = rng.uniform(0, 1, n).astype(np.float32) ** 1.30
        r = R_MIN * (R_MAX / R_MIN) ** s
        arm = rng.integers(0, N_ARMS, n)
        th = arm * (2 * np.pi / N_ARMS) + ARM_K * np.log(r / R_MIN) + rng.normal(0, 0.16, n).astype(np.float32)
        w = 0.020 + 0.065 * (r / R_MAX) ** 1.15
        r2 = r + rng.normal(0, 1, n).astype(np.float32) * w * 0.55
        # 暗尘带：在每条旋臂内侧偏移 0.62 rad 处挖一条空带（拒采）
        dth = th - (arm * (2 * np.pi / N_ARMS) + ARM_K * np.log(np.maximum(r, 1e-4) / R_MIN) + 0.62)
        dth = (dth + np.pi) % (2 * np.pi) - np.pi
        keep = (np.abs(dth) > 0.13)
        th = th[keep]; r2 = r2[keep]; r = r[keep]; x_keep = True
        n = len(th)
        x = r2 * np.cos(th); z = r2 * np.sin(th)
        hgt = 0.012 + 0.055 * np.exp(-r / 0.22)
        y = rng.normal(0, 1, n).astype(np.float32) * hgt
        p = np.stack([x, y, z], axis=1).astype(np.float32)
        # 颜色：半径 → 渐变（± 抖动）+ 少量偏色
        tt = np.clip(r2 / 1.06, 0, 1)
        tt = np.clip(tt + rng.normal(0, 0.07, n).astype(np.float32), 0, 1)
        cr, cg, cb = palette(tt)
        # 亮度：多数很暗（雾感），重尾闪点
        b = rng.lognormal(mean=np.log(0.024), sigma=0.62, size=n).astype(np.float32)
        b = np.clip(b * BF, 0.004 * BF, 0.22 * BF)
        br = rng.random(n) < 0.018
        b = np.where(br, rng.uniform(0.35, 1.0, n).astype(np.float32), b)
        # 内圈略亮
        b *= (1.0 + 0.9 * np.exp(-r2 / 0.26)).astype(np.float32)
        c = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], axis=1) * 255.0
        sz = rng.uniform(0.55, 1.25, n).astype(np.float32)
        sz = np.where(br, sz * 1.9, sz)
        put(p, c, sz)
        done += n
        if a.memmap and (done % (CH * 8) == 0):
            pos.flush(); col.flush(); size.flush()
    flushmm()
    print("  旋臂 %.1fs" % (time.time() - t0))

    # ---------- 核 8%：暖金 ----------
    n_core = int(N * 0.08)
    done = 0
    while done < n_core:
        n = min(CH, n_core - done)
        rc = np.abs(rng.normal(0, 0.085, n)).astype(np.float32) + 0.004
        th = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        rc = rc + 0.25 * rc * np.abs(rng.normal(0, 0.5, n)).astype(np.float32)
        x = rc * np.cos(th); z = rc * np.sin(th)
        y = rng.normal(0, 0.035, n).astype(np.float32) * (0.5 + 0.5 * np.exp(-rc / 0.1))
        p = np.stack([x, y, z], axis=1).astype(np.float32)
        tt = np.clip(rc / 0.45, 0, 1) * 0.42
        cr, cg, cb = palette(tt)
        b = rng.lognormal(mean=np.log(0.06), sigma=0.55, size=n).astype(np.float32)
        b = np.clip(b * BF, 0.01 * BF, 0.4 * BF) * (0.55 + 2.2 * np.exp(-rc / 0.13)).astype(np.float32)
        br = rng.random(n) < 0.04
        b = np.where(br, rng.uniform(0.5, 1.0, n).astype(np.float32), b)
        c = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], axis=1) * 255.0
        sz = rng.uniform(0.65, 1.5, n).astype(np.float32)
        sz = np.where(br, sz * 1.8, sz)
        put(p, c, sz)
        done += n
        if a.memmap and (done % (CH * 8) == 0):
            pos.flush(); col.flush(); size.flush()
    flushmm()
    print("  核 %.1fs" % (time.time() - t0))

    # ---------- 雾 4%：大柔光点（粉/紫/蓝） ----------
    n_glow = int(N * 0.003)     # 大柔光点很贵（高斯核 40x40）→ 只留 30 万，其余补场星
    done = 0
    while done < n_glow:
        n = min(CH, n_glow - done)
        s = rng.uniform(0, 1, n).astype(np.float32) ** 0.85
        r = R_MIN + (R_MAX * 1.05 - R_MIN) * s
        arm = rng.integers(0, N_ARMS, n)
        th = arm * (2 * np.pi / N_ARMS) + ARM_K * np.log(np.maximum(r, 1e-4) / R_MIN) + rng.normal(0, 0.30, n).astype(np.float32)
        x = r * np.cos(th) + rng.normal(0, 0.03, n).astype(np.float32)
        z = r * np.sin(th) + rng.normal(0, 0.03, n).astype(np.float32)
        y = rng.normal(0, 0.02, n).astype(np.float32)
        p = np.stack([x, y, z], axis=1).astype(np.float32)
        cr, cg, cb = palette(np.clip(r / 1.06, 0, 1) + 0.05)
        gb = rng.uniform(0.010, 0.040, n).astype(np.float32) * BF
        c = np.stack([gb * cr, gb * cg, gb * cb], axis=1) * 255.0
        put(p, c, rng.uniform(4.0, 12.0, n).astype(np.float32))
        done += n
        if a.memmap and (done % (CH * 8) == 0):
            pos.flush(); col.flush(); size.flush()
    flushmm()
    print("  雾 %.1fs" % (time.time() - t0))

    # ---------- 冲击环粒子 1.2M：r≈0.60 的亮环（--bang-ring 会把它先甩出去再收回） ----------
    t1 = time.time()
    n_ring = 1_200_000
    th_r = rng.uniform(0, 2 * np.pi, n_ring).astype(np.float32)
    rr_r = 0.60 + rng.normal(0, 0.022, n_ring).astype(np.float32)
    xr = rr_r * np.cos(th_r); zr = rr_r * np.sin(th_r)
    yr = rng.normal(0, 0.012, n_ring).astype(np.float32)
    crr, cgr, cbr = palette(np.clip(rr_r / 1.06, 0, 1) * 0.55 + rng.normal(0, 0.05, n_ring).astype(np.float32))
    br_ = rng.uniform(0.10, 0.42, n_ring).astype(np.float32)
    spr = rng.random(n_ring) < 0.08
    br_ = np.where(spr, 1.0, br_)
    cr_ = np.stack([np.clip(br_ * crr, 0, 1), np.clip(br_ * cgr, 0, 1), np.clip(br_ * cbr, 0, 1)], axis=1) * 255.0
    sr_ = np.where(spr, 1.8, rng.uniform(0.7, 1.25, n_ring)).astype(np.float32)
    put(np.stack([xr, yr, zr], axis=1).astype(np.float32), cr_, sr_)
    print("  冲击环 %.1fs" % (time.time() - t1))

    # ---------- 冲击环 2/3：r≈0.80（青白）与 r≈0.92（紫白） ----------
    t1 = time.time()
    for r0, n_ring, colmain, spk in [(0.80, 800_000, (0.72, 0.95, 1.0), 0.05), (0.92, 700_000, (0.88, 0.66, 1.0), 0.05)]:
        th_r = rng.uniform(0, 2 * np.pi, n_ring).astype(np.float32)
        rr_r = r0 + rng.normal(0, 0.020, n_ring).astype(np.float32)
        xr = rr_r * np.cos(th_r); zr = rr_r * np.sin(th_r)
        yr = rng.normal(0, 0.012, n_ring).astype(np.float32)
        br_ = rng.uniform(0.10, 0.42, n_ring).astype(np.float32)
        spr = rng.random(n_ring) < spk
        br_ = np.where(spr, 1.0, br_)
        cr_ = np.stack([np.clip(br_ * colmain[0], 0, 1), np.clip(br_ * colmain[1], 0, 1), np.clip(br_ * colmain[2], 0, 1)], axis=1) * 255.0
        sr_ = np.where(spr, 1.8, rng.uniform(0.7, 1.25, n_ring)).astype(np.float32)
        put(np.stack([xr, yr, zr], axis=1).astype(np.float32), cr_, sr_)
    print("  冲击环2/3 %.1fs" % (time.time() - t1))

    # ---------- 图标线稿 ×30（每 6000 粒 → 亮白） ----------
    t1 = time.time()
    kinds = ["heart", "star", "bubble", "play", "plus"]
    n_icons, per_icon = 30, 6000
    ic_r = 0.22 + 0.72 * rng.random(n_icons).astype(np.float32) ** 0.8
    ic_arm = rng.integers(0, N_ARMS, n_icons)
    ic_th = ic_arm * (2 * np.pi / N_ARMS) + ARM_K * np.log(ic_r / R_MIN) + rng.normal(0, 0.10, n_icons).astype(np.float32)
    ic_sz = rng.uniform(0.045, 0.078, n_icons).astype(np.float32)
    ic_rot = rng.uniform(0, 2 * np.pi, n_icons).astype(np.float32)
    ic_kind = rng.integers(0, len(kinds), n_icons)
    for ii in range(n_icons):
        u, v = icon_outline(kinds[ic_kind[ii]], per_icon)
        ca, sa = np.cos(ic_rot[ii]), np.sin(ic_rot[ii])
        wx = ic_r[ii] * np.cos(ic_th[ii]) + (u * ca - v * sa) * ic_sz[ii]
        wz = ic_r[ii] * np.sin(ic_th[ii]) + (u * sa + v * ca) * ic_sz[ii]
        wy = rng.normal(0, 0.010, per_icon).astype(np.float32)
        put(np.stack([wx, wy, wz], axis=1).astype(np.float32),
            np.tile(np.array([[252, 246, 234]], dtype=np.float32), (per_icon, 1)),
            np.full(per_icon, 1.08, dtype=np.float32))
    flushmm()
    print("  图标 %.1fs" % (time.time() - t1))

    # ---------- 星团 ×600：沿旋臂的亮星簇 ----------
    t1 = time.time()
    n_knots, per_k = 600, 36
    kr = R_MIN * (R_MAX / R_MIN) ** rng.random(n_knots).astype(np.float32) ** 0.9
    ka = rng.integers(0, N_ARMS, n_knots)
    kth = ka * (2 * np.pi / N_ARMS) + ARM_K * np.log(kr / R_MIN) + rng.normal(0, 0.13, n_knots).astype(np.float32)
    kcx = kr * np.cos(kth); kcz = kr * np.sin(kth)
    kcy = rng.normal(0, 0.012, n_knots).astype(np.float32)
    ksg = rng.uniform(0.008, 0.028, n_knots).astype(np.float32)
    kp = np.repeat(np.stack([kcx, kcy, kcz], axis=1), per_k, axis=0)
    kp += rng.normal(0, 1, (n_knots * per_k, 3)).astype(np.float32) * np.repeat(ksg, per_k)[:, None] * np.array([1, 0.6, 1], dtype=np.float32)
    kb = rng.uniform(0.35, 0.9, n_knots * per_k).astype(np.float32)
    kc = np.stack([kb * 1.0, kb * 0.94, kb * 0.84], axis=1) * 255.0
    put(kp.astype(np.float32), kc, rng.uniform(1.1, 2.0, n_knots * per_k).astype(np.float32))
    flushmm()
    print("  星团 %.1fs" % (time.time() - t1))

    # ---------- 核心光芒 ×8（径向光柱） ----------
    t1 = time.time()
    for j in range(8):
        ang = j * (2 * np.pi / 8) + rng.uniform(-0.15, 0.15)
        nb_ = 14000
        rr = (rng.random(nb_).astype(np.float32) ** 0.75) * 1.15 + 0.06
        wd = 0.003 + 0.012 * rr
        rx = rr * np.cos(ang) + rng.normal(0, 1, nb_).astype(np.float32) * wd
        rz = rr * np.sin(ang) + rng.normal(0, 1, nb_).astype(np.float32) * wd
        ry = rng.normal(0, 0.008, nb_).astype(np.float32)
        bb_ = (0.42 * np.exp(-rr * 1.6) + 0.03) * rng.uniform(0.5, 1.0, nb_).astype(np.float32)
        bc_ = np.stack([bb_ * 1.0, bb_ * 0.88, bb_ * 0.68], axis=1) * 255.0
        put(np.stack([rx, ry, rz], axis=1).astype(np.float32), bc_, rng.uniform(0.7, 1.25, nb_).astype(np.float32))
    # 斜向光束 ×4（屏幕方向）
    for (dx, dz) in [(1.0, 0.42), (1.0, -0.38), (-0.9, -0.5), (-0.75, 0.55)]:
        nb_ = 30000
        tt = rng.uniform(0.05, 1.45, nb_).astype(np.float32)
        bx = dx * tt + rng.normal(0, 0.003, nb_).astype(np.float32)
        bz = dz * tt + rng.normal(0, 0.003, nb_).astype(np.float32)
        by = rng.normal(0, 0.006, nb_).astype(np.float32)
        bb_ = (0.55 * np.exp(-tt * 1.3) + 0.05) * rng.uniform(0.5, 1.0, nb_).astype(np.float32)
        bc_ = np.stack([bb_ * 0.85, bb_ * 0.92, bb_ * 1.0], axis=1) * 255.0
        put(np.stack([bx, by, bz], axis=1).astype(np.float32), bc_, rng.uniform(0.8, 1.4, nb_).astype(np.float32))
    flushmm()
    print("  光芒+光束 %.1fs" % (time.time() - t1))

    # ---------- 大亮星 flare ×50 ----------
    nfl = 90
    sfl = rng.uniform(0.08, 1.0, nfl).astype(np.float32)
    rfl = R_MIN * (R_MAX / R_MIN) ** sfl
    armfl = rng.integers(0, N_ARMS, nfl)
    thfl = armfl * (2 * np.pi / N_ARMS) + ARM_K * np.log(rfl / R_MIN) + rng.normal(0, 0.10, nfl).astype(np.float32)
    fx = rfl * np.cos(thfl); fz = rfl * np.sin(thfl); fy = rng.normal(0, 0.012, nfl).astype(np.float32)
    for k in range(nfl):
        c0 = np.array([fx[k], fy[k], fz[k]], dtype=np.float32)
        cp = c0[None, :] + rng.normal(0, 0.002, (30, 3)).astype(np.float32)
        put(cp.astype(np.float32), np.tile(np.array([[255, 246, 232]], dtype=np.float32), (30, 1)), rng.uniform(2.4, 3.6, 30).astype(np.float32))
        L = rng.uniform(0.09, 0.17)
        n_r = 24
        for d in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            tt = np.linspace(0.06, 1.0, n_r).astype(np.float32) * L
            rp = np.stack([fx[k] + d[0] * tt, np.full(n_r, fy[k]), fz[k] + d[1] * tt], axis=1)
            rp = rp + rng.normal(0, 0.0012, (n_r, 3)).astype(np.float32)
            br = (1.0 - 0.85 * tt / L) * rng.uniform(0.6, 1.0, n_r).astype(np.float32)
            rc2 = np.stack([br * 1.0, br * 0.95, br * 0.85], axis=1) * 255.0
            rs = np.full(n_r, 0.95, dtype=np.float32) * (1.0 - 0.5 * tt / L)
            put(np.tile(rp.astype(np.float32), (3, 1)), np.tile(rc2, (3, 1)), np.tile(rs.astype(np.float32), 3))
    flushmm()
    print("  亮星 %.1fs" % (time.time() - t0))

    # ---------- 其余补场星（全盘随机星点，蓝白/粉/紫） ----------
    n_rest = N - i0
    done = 0
    while done < n_rest:
        n = min(CH, n_rest - done)
        r = R_MAX * 1.08 * np.sqrt(rng.random(n).astype(np.float32))
        th = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        x = r * np.cos(th); z = r * np.sin(th)
        y = rng.normal(0, 0.02, n).astype(np.float32)
        p = np.stack([x, y, z], axis=1).astype(np.float32)
        cr, cg, cb = palette(np.clip(r / 1.06, 0, 1) * 0.9 + 0.08 + rng.normal(0, 0.05, n).astype(np.float32))
        b = rng.lognormal(mean=np.log(0.016), sigma=0.62, size=n).astype(np.float32)
        b = np.clip(b * BF, 0.003 * BF, 0.2 * BF)
        br = rng.random(n) < 0.015
        b = np.where(br, rng.uniform(0.3, 0.9, n).astype(np.float32), b)
        c = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], axis=1) * 255.0
        sz = rng.uniform(0.55, 1.3, n).astype(np.float32)
        sz = np.where(br, sz * 1.8, sz)
        put(p, c, sz)
        done += n
        if a.memmap and (done % (CH * 8) == 0):
            pos.flush(); col.flush(); size.flush()
    flushmm()
    print("  场星 %.1fs" % (time.time() - t0))
    assert i0 == N, (i0, N)
    meta = {"shot": "galaxy100m", "particles": N, "seed": a.seed,
            "arms": n_arm, "core": n_core, "glow": n_glow,
            "hint": {"dist": 4.0, "fov_y_deg": 24, "pitch": -28, "exposure": a.exposure, "bloom": 0.10}}
    if a.memmap:
        pos.flush(); col.flush(); size.flush()
        meta = dict(meta); meta.update({"magic": "PTC1", "version": 1, "n": int(N), "file_bytes": Path(a.out).stat().st_size})
        (Path(a.out).parent / "galaxy_100m.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        print("  写出 %s：%.1f MB（总 %.1fs）" % (a.out, Path(a.out).stat().st_size / 1048576, time.time() - t0))
    else:
        write_ptc1(a.out, pos, col, size, meta)
        print("  写出 %s：%.1f MB（总 %.1fs）" % (a.out, Path(a.out).stat().st_size / 1048576, time.time() - t0))


if __name__ == "__main__":
    main()
