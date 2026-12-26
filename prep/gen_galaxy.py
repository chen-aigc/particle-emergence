# -*- coding: utf-8 -*-
"""星海漩涡（第 2 段）：3 条对数螺旋旋臂 + 星点 + 图标（心/星/气泡/播放/加号）+ 流光 + 亮星。

盘面在 XZ 平面（y 为厚度），相机用 --pitch 俯视 → 椭圆漩涡；动画用 --anim（尘云→旋臂）。
用法：
    python prep/gen_galaxy.py --particles 20000000 --out shots/galaxy/galaxy_20m.bin
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
HDR_MAGIC = b"PTC1"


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
    (path.parent / "galaxy_target.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  写出 %s：%.1f MB（%.1f s）" % (path, path.stat().st_size / 1048576, time.time() - t0))


ARM_K = 2.35
R_MIN, R_MAX = 0.045, 1.02
N_ARMS = 3


def arm_theta(r, arm, rng=None):
    """对数螺旋：θ = arm基角 + k*ln(r/r_min)（内圈卷得紧）。"""
    th = arm * (2 * np.pi / N_ARMS) + ARM_K * np.log(np.maximum(r, 1e-4) / R_MIN)
    return th


def sample_arms(n):
    """在旋臂上撒点：r 用幂律（内密外疏），θ 由螺旋 + 散开，半径/垂直方向加噪声。"""
    s = rng.uniform(0, 1, n).astype(np.float32) ** 1.35     # 外圈稀疏一点
    r = R_MIN * (R_MAX / R_MIN) ** s
    arm = rng.integers(0, N_ARMS, n)
    th = arm_theta(r, arm) + rng.normal(0, 0.11, n).astype(np.float32)
    # 旋臂宽度随半径增大
    w = 0.018 + 0.055 * (r / R_MAX) ** 1.2
    r2 = r + rng.normal(0, 1, n).astype(np.float32) * w * 0.5
    x = r2 * np.cos(th)
    z = r2 * np.sin(th)
    h = 0.012 + 0.05 * np.exp(-r / 0.22)                    # 中心厚、外圈薄
    y = rng.normal(0, 1, n).astype(np.float32) * h
    return np.stack([x, y, z], axis=1).astype(np.float32)


def star_poly_radius(phi, n_pts=5, r_in=0.45, r_out=1.0):
    """径向函数：射线 φ 与 n 角星多边形边界的交点半径（填满星形用）。"""
    verts = []
    for k in range(2 * n_pts):
        ang = np.pi / 2 + k * np.pi / n_pts
        rr = r_out if k % 2 == 0 else r_in
        verts.append((rr * np.cos(ang), rr * np.sin(ang)))
    verts = np.array(verts)
    phi = phi.astype(np.float32)
    d = np.stack([np.cos(phi), np.sin(phi)], axis=1)       # (n,2)
    best = np.full(phi.shape, 0.0, dtype=np.float32)
    for k in range(len(verts)):
        a = verts[k]
        b = verts[(k + 1) % len(verts)]
        e = b - a
        den = d[:, 0] * e[1] - d[:, 1] * e[0]
        t = (a[0] * e[1] - a[1] * e[0]) / np.where(np.abs(den) < 1e-8, 1e-8, den)
        u = (a[0] * d[:, 1] - a[1] * d[:, 0]) / np.where(np.abs(den) < 1e-8, 1e-8, den)
        ok = (t > 0) & (u >= 0) & (u <= 1)
        best = np.where(ok & (t > best), t, best)
    return best


def icon_points(kind, n):
    """生成图标形状的归一化平面点 (u,v)∈[-1,1]²。"""
    if kind == "heart":
        t = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        x = 16 * np.sin(t) ** 3
        y = 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
        k = np.sqrt(rng.random(n)).astype(np.float32) * 0.95 + 0.05
        return x / 17 * k, y / 17 * k
    if kind == "star":
        ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        rb = star_poly_radius(ph, 5, 0.42, 1.0)
        rr = rb * np.sqrt(rng.random(n))
        return rr * np.cos(ph), rr * np.sin(ph) * 0.95
    if kind == "bubble":
        a, b = 1.0, 0.72
        ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        rr = np.sqrt(rng.random(n)) * 0.92
        x = a * rr * np.cos(ph)
        y = b * rr * np.sin(ph) + 0.12
        # 小尾巴
        nt = min(n // 5, 60)
        tx = rng.uniform(-0.55, -0.05, nt); ty = rng.uniform(-1.0, -0.35, nt)
        ok = ty < (-0.35 - 0.9 * (tx + 0.05))
        x[:nt] = np.where(ok, tx, x[:nt]); y[:nt] = np.where(ok, ty, y[:nt])
        return x * 0.85, y * 0.85
    if kind == "play":
        # 圆角三角形
        ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        rb = star_poly_radius(ph, 3, 0.62, 1.0)
        rr = rb * np.sqrt(rng.random(n))
        return rr * np.cos(ph) * 0.9 + 0.06, rr * np.sin(ph) * 0.9
    # plus
    ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
    rb = star_poly_radius(ph, 4, 0.30, 1.0)
    rr = rb * np.sqrt(rng.random(n))
    return rr * np.cos(ph) * 0.95, rr * np.sin(ph) * 0.95



def icon_outline(kind, n):
    """空心线稿图标：只取轮廓上的点。"""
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
    if kind == "play":
        ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        rb = star_poly_radius(ph, 3, 0.62, 1.0)
        return rb * np.cos(ph) * 0.9 + 0.06, rb * np.sin(ph) * 0.9
    if kind == "star":
        ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        rb = star_poly_radius(ph, 5, 0.42, 1.0)
        return rb * np.cos(ph), rb * np.sin(ph) * 0.95
    ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
    rb = star_poly_radius(ph, 4, 0.30, 1.0)
    return rb * np.cos(ph) * 0.95, rb * np.sin(ph) * 0.95


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=20_000_000)
    ap.add_argument("--out", default=r"D:\deepseek文件区\粒子涌现\shots\galaxy\galaxy_20m.bin")
    ap.add_argument("--seed", type=int, default=20261221)
    args = ap.parse_args(argv)
    global rng
    rng = np.random.default_rng(args.seed)
    N = args.particles
    t_start = time.time()

    n_arm = int(N * 0.815)
    n_core = int(N * 0.065)
    n_sparkle = int(N * 0.022)      # 亮星（4 芒小星 + 十字）
    n_arc = int(N * 0.045)          # 流光弧线
    n_icon = int(N * 0.025)         # 图标
    n_bokeh = 400
    n_bg = N - (n_arm + n_core + n_sparkle + n_arc + n_icon + n_bokeh)
    print("  配额：旋臂 %d | 核心 %d | 亮星 %d | 流光 %d | 图标 %d | 散景 %d | 背景星 %d"
          % (n_arm, n_core, n_sparkle, n_arc, n_icon, n_bokeh, n_bg))

    pos = np.empty((N, 3), dtype=np.float32)
    col = np.empty((N, 3), dtype=np.uint8)
    size = np.empty(N, dtype=np.float32)
    i0 = 0

    def put(i_start, p, c, sz):
        n = p.shape[0]
        pos[i_start:i_start + n] = p
        col[i_start:i_start + n] = np.clip(c, 0, 255).astype(np.uint8)
        size[i_start:i_start + n] = sz

    def galaxy_colors(n, bright_lo, bright_hi):
        pick = rng.random(n)
        cr = np.where(pick < 0.40, 0.86, np.where(pick < 0.62, 0.58, np.where(pick < 0.80, 0.74, np.where(pick < 0.94, 0.55, 1.0)))).astype(np.float32)
        cg = np.where(pick < 0.40, 0.93, np.where(pick < 0.62, 0.72, np.where(pick < 0.80, 0.58, np.where(pick < 0.94, 0.88, 0.86)))).astype(np.float32)
        cb = np.where(pick < 0.40, 1.00, np.where(pick < 0.62, 1.00, np.where(pick < 0.80, 1.00, np.where(pick < 0.94, 1.00, 0.55)))).astype(np.float32)
        b = rng.uniform(bright_lo, bright_hi, n).astype(np.float32)
        return np.stack([b * cr, b * cg, b * cb], axis=1) * 255.0

    # ---------- ① 旋臂星点 ----------
    t0 = time.time()
    p = sample_arms(n_arm)
    c = galaxy_colors(n_arm, 0.035, 0.16)
    # 内圈更亮
    r = np.sqrt(p[:, 0] ** 2 + p[:, 2] ** 2)
    c *= (1.0 + 1.3 * np.exp(-r / 0.28))[:, None]
    sz = rng.uniform(0.55, 1.2, n_arm).astype(np.float32)
    sp = rng.random(n_arm) < 0.006
    c = np.where(sp[:, None], c * 2.2, c)
    sz = np.where(sp, sz * 1.9, sz)
    put(i0, p, c, sz)
    i0 += n_arm
    del p, c, sz
    print("    旋臂 %.1fs" % (time.time() - t0))

    # ---------- ② 核心（亮核） ----------
    t0 = time.time()
    r_c = np.abs(rng.normal(0, 0.085, n_core)).astype(np.float32)
    th_c = rng.uniform(0, 2 * np.pi, n_core).astype(np.float32)
    p = np.stack([r_c * np.cos(th_c), rng.normal(0, 0.035, n_core).astype(np.float32), r_c * np.sin(th_c)], axis=1).astype(np.float32)
    c = galaxy_colors(n_core, 0.10, 0.32)
    c *= (1.4 * np.exp(-r_c / 0.09) + 0.6)[:, None]
    sz = rng.uniform(0.7, 1.5, n_core).astype(np.float32)
    put(i0, p, c, sz)
    i0 += n_core
    print("    核心 %.1fs" % (time.time() - t0))

    # ---------- ③ 亮星：4 芒小星（每颗 = 核 + 4 条短芒） ----------
    t0 = time.time()
    per_sp = 26
    n_sp = n_sparkle // per_sp
    sp0 = sample_arms(n_sp)
    # 一部分亮星放到核心附近/外圈
    m_core = rng.random(n_sp) < 0.18
    rr0 = np.abs(rng.normal(0, 0.12, n_sp)).astype(np.float32)
    tt0 = rng.uniform(0, 2 * np.pi, n_sp).astype(np.float32)
    sp0[m_core] = np.stack([rr0 * np.cos(tt0), rng.normal(0, 0.02, n_sp), rr0 * np.sin(tt0)], axis=1)[m_core].astype(np.float32)
    # 每颗星的粒子：核 8 粒 + 4 个方向各 4~5 粒（短芒）
    dx = rng.normal(0, 0.0028, (n_sp, per_sp)).astype(np.float32)
    dy = rng.normal(0, 0.0028, (n_sp, per_sp)).astype(np.float32)
    dz = rng.normal(0, 0.0030, (n_sp, per_sp)).astype(np.float32)
    # 芒：粒子 j 沿着 4 个方向之一偏移
    dirs = np.array([[1, 0], [-1, 0], [0, 1], [0, -1]], dtype=np.float32)
    j = np.arange(per_sp)
    use_ray = j >= 8
    d_idx = (j[use_ray] - 8) % 4
    mag = (j[use_ray] // 4 + 1).astype(np.float32) * 0.0075
    dx[:, use_ray] += dirs[d_idx, 0] * mag
    dy[:, use_ray] += dirs[d_idx, 1] * mag
    px = sp0[:, 0:1] + dx
    py = sp0[:, 1:2] + dy
    pz = sp0[:, 2:3] + dz
    sp_pos = np.stack([px, py, pz], axis=2).reshape(-1, 3).astype(np.float32)
    sp_col = np.tile(np.array([[255, 250, 235]], dtype=np.float32), (n_sp * per_sp, 1))
    # 核心亮，芒稍暗
    wgt = np.where(use_ray, 0.62, 1.0).astype(np.float32)
    sp_col = sp_col * np.repeat(wgt, n_sp)[:, None]
    sp_sz = np.repeat(np.where(use_ray, 0.9, 1.8), n_sp).astype(np.float32)
    put(i0, sp_pos, sp_col, sp_sz)
    i0 += n_sp * per_sp
    print("    亮星 %.1fs" % (time.time() - t0))

    # ---------- ④ 流光弧线：沿旋臂的细亮弧段 ----------
    t0 = time.time()
    n_seg = 260
    # 每段：起点 r0, 长度 dr, 所在 arm；粒子沿弧分布（用同一 log 螺旋线）
    seg_r0 = (R_MIN * (R_MAX / R_MIN) ** rng.random(n_seg)).astype(np.float32)
    seg_arm = rng.integers(0, N_ARMS, n_seg)
    seg_len = rng.uniform(0.25, 0.95, n_seg).astype(np.float32)
    seg_id = rng.integers(0, n_seg, n_arc)
    ss = rng.random(n_arc).astype(np.float32)
    r_a = seg_r0[seg_id] * (1.0 + seg_len[seg_id] * ss)
    th_a = arm_theta(r_a, seg_arm[seg_id]) + rng.normal(0, 0.004, n_arc).astype(np.float32)
    # 只保留 r<=R_MAX*1.05
    r_a = np.minimum(r_a, R_MAX * 1.05)
    p = np.stack([r_a * np.cos(th_a), rng.normal(0, 0.010, n_arc).astype(np.float32), r_a * np.sin(th_a)], axis=1).astype(np.float32)
    b = (rng.uniform(0.25, 0.65, n_arc).astype(np.float32) * (0.4 + 0.6 * np.sin(np.pi * ss)))
    pick = rng.random(n_arc)
    c = np.stack([b * np.where(pick < 0.5, 0.80, 0.55), b * np.where(pick < 0.5, 0.88, 0.82), b * 1.0], axis=1) * 255.0
    put(i0, p, c, rng.uniform(0.7, 1.2, n_arc).astype(np.float32))
    i0 += n_arc
    print("    流光 %.1fs" % (time.time() - t0))

    # ---------- ⑤ 图标：心 / 星 / 气泡 / 播放 / 加号 ----------
    t0 = time.time()
    kinds = ["heart", "star", "bubble", "play", "plus"]
    per_icon = 6000          # 每图标 6000 粒 → 描边处 ~40 粒/px → 亮白线稿
    n_icons = n_icon // per_icon
    # 图标中心：沿旋臂（避开最中心）
    s_ic = rng.uniform(0.12, 1.0, n_icons).astype(np.float32)
    r_ic = R_MIN * (R_MAX / R_MIN) ** s_ic
    arm_ic = rng.integers(0, N_ARMS, n_icons)
    th_ic = arm_theta(r_ic, arm_ic) + rng.normal(0, 0.16, n_icons).astype(np.float32)
    # 图标大小 ~0.045~0.085 world（1080p 下约 18~34px）
    sc_ic = rng.uniform(0.055, 0.095, n_icons).astype(np.float32)
    rot_ic = rng.uniform(0, 2 * np.pi, n_icons).astype(np.float32)
    k_idx = rng.integers(0, len(kinds), n_icons)
    pts = np.zeros((n_icons, per_icon, 3), dtype=np.float32)
    cols = np.zeros((n_icons, per_icon, 3), dtype=np.float32)
    for k, kind in enumerate(kinds):
        idx = np.where(k_idx == k)[0]
        if len(idx) == 0:
            continue
        u, v = icon_outline(kind, len(idx) * per_icon)
        u = u.reshape(len(idx), per_icon); v = v.reshape(len(idx), per_icon)
        # 图标平面 → 世界（在 XZ 盘面内，绕 y 轴旋转）
        ang = rot_ic[idx][:, None]
        uu = u * sc_ic[idx][:, None]; vv = v * sc_ic[idx][:, None]
        wx = r_ic[idx][:, None] * np.cos(th_ic[idx])[:, None] + uu * np.cos(ang) - vv * np.sin(ang)
        wz = r_ic[idx][:, None] * np.sin(th_ic[idx])[:, None] + uu * np.sin(ang) + vv * np.cos(ang)
        wy = np.zeros_like(wx) + 0.02
        pts[idx] = np.stack([wx, wy, wz], axis=2)
        cc = np.zeros((len(idx), per_icon, 3), dtype=np.float32)
        cc[:] = np.array([255, 248, 232], dtype=np.float32) * 0.95
        cols[idx] = cc
    p = pts.reshape(-1, 3)
    c = cols.reshape(-1, 3)
    # 图标稍微亮一点、大小 1.0~1.4（双线性 splat）
    put(i0, p, c, np.full(n_icons * per_icon, 1.08, dtype=np.float32))
    i0 += n_icons * per_icon
    print("    图标 %.1fs (%d 个)" % (time.time() - t0, n_icons))

    # ---------- ⑥ 背景大 bokeh ----------
    t0 = time.time()
    p = np.stack([rng.uniform(-1.4, 1.4, n_bokeh), rng.uniform(-0.9, 0.9, n_bokeh),
                  rng.uniform(-0.5, 0.2, n_bokeh)], axis=1).astype(np.float32)
    pick = rng.random(n_bokeh)
    b = rng.uniform(0.10, 0.32, n_bokeh).astype(np.float32)
    c = np.stack([b * np.where(pick < 0.7, 0.45, 0.9), b * np.where(pick < 0.7, 0.62, 0.8),
                  b * np.where(pick < 0.7, 1.0, 0.6)], axis=1) * 255.0
    put(i0, p, c, rng.uniform(6.0, 16.0, n_bokeh).astype(np.float32))
    i0 += n_bokeh
    print("    背景 %.1fs" % (time.time() - t0))

    # ---------- ⑦ 背景星 / 尘埃 ----------
    t0 = time.time()
    p = np.stack([rng.uniform(-1.5, 1.5, n_bg), rng.uniform(-0.95, 0.95, n_bg),
                  rng.uniform(-0.7, 0.3, n_bg)], axis=1).astype(np.float32)
    b = rng.uniform(0.08, 0.5, n_bg).astype(np.float32)
    pick = rng.random(n_bg)
    c = np.stack([b * np.where(pick < 0.6, 0.78, 1.0), b * np.where(pick < 0.6, 0.86, 0.85),
                  b * np.where(pick < 0.6, 1.0, 0.62)], axis=1) * 255.0
    tw = rng.random(n_bg) < 0.05
    c = np.where(tw[:, None], c * 2.0, c)
    put(i0, p, c, rng.uniform(0.6, 1.6, n_bg).astype(np.float32))
    i0 += n_bg
    print("    背景星 %.1fs" % (time.time() - t0))

    if i0 < N:
        put(i0, np.zeros((N - i0, 3), dtype=np.float32), np.zeros((N - i0, 3)), np.zeros(N - i0, dtype=np.float32))

    # ---------- ⑧ 大亮星（4 芒 flare）+ 斜向光束 ----------
    t0 = time.time()
    ex_pos, ex_col, ex_size = [], [], []
    n_fl = 60
    s_fl = rng.uniform(0.12, 1.0, n_fl).astype(np.float32)
    r_fl = R_MIN * (R_MAX / R_MIN) ** s_fl
    arm_fl = rng.integers(0, N_ARMS, n_fl)
    th_fl = arm_theta(r_fl, arm_fl) + rng.normal(0, 0.08, n_fl).astype(np.float32)
    fx = r_fl * np.cos(th_fl); fz = r_fl * np.sin(th_fl)
    fy = rng.normal(0, 0.012, n_fl).astype(np.float32)
    for k in range(n_fl):
        c0 = np.array([fx[k], fy[k], fz[k]], dtype=np.float32)
        cp = c0[None, :] + rng.normal(0, 0.002, (30, 3)).astype(np.float32)
        ex_pos.append(cp.astype(np.float32))
        ex_col.append(np.tile(np.array([[255, 250, 236]], dtype=np.float32), (30, 1)))
        ex_size.append(rng.uniform(2.6, 3.8, 30).astype(np.float32))
        L = rng.uniform(0.10, 0.19)
        n_r = 26
        for d in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            tt = np.linspace(0.06, 1.0, n_r).astype(np.float32) * L
            rp = np.stack([fx[k] + d[0] * tt, np.full(n_r, fy[k]), fz[k] + d[1] * tt], axis=1)
            rp = rp + rng.normal(0, 0.0012, (n_r, 3)).astype(np.float32)
            br = (1.0 - 0.85 * tt / L) * rng.uniform(0.6, 1.0, n_r).astype(np.float32)
            rc = np.stack([br * 1.0, br * 0.96, br * 0.86], axis=1) * 255.0
            rs = np.full(n_r, 0.95, dtype=np.float32) * (1.0 - 0.5 * tt / L)
            ex_pos.append(np.tile(rp.astype(np.float32), (3, 1))); ex_col.append(np.tile(rc, (3, 1))); ex_size.append(np.tile(rs.astype(np.float32), 3))
    for (dx, dz) in [(1.0, 0.42), (1.0, -0.38), (-0.9, -0.5), (-0.75, 0.55)]:
        nb_ = 36000
        tt = rng.uniform(0.05, 1.45, nb_).astype(np.float32)
        bx = dx * tt + rng.normal(0, 0.003, nb_).astype(np.float32)
        bz = dz * tt + rng.normal(0, 0.003, nb_).astype(np.float32)
        by = rng.normal(0, 0.006, nb_).astype(np.float32)
        bb = (0.9 * np.exp(-tt * 1.2) + 0.10) * rng.uniform(0.5, 1.0, nb_).astype(np.float32)
        bc = np.stack([bb * 0.78, bb * 0.90, bb * 1.0], axis=1) * 255.0
        bs_ = rng.uniform(0.8, 1.5, nb_).astype(np.float32)
        ex_pos.append(np.stack([bx, by, bz], axis=1).astype(np.float32)); ex_col.append(bc); ex_size.append(bs_)
    n_extra = sum(len(e) for e in ex_pos)
    pos = np.concatenate([pos] + ex_pos).astype(np.float32)
    col = np.concatenate([col] + ex_col).astype(np.float32)
    size = np.concatenate([size] + ex_size).astype(np.float32)
    print("    亮星+光束 %d 粒  %.1fs" % (n_extra, time.time() - t0))

    meta = {"shot": "galaxy", "particles": int(len(pos)), "seed": args.seed,
            "groups": {"arms": n_arm, "core": n_core, "sparkles": n_sp, "arcs": n_arc,
                       "icons": n_icons, "bokeh": n_bokeh, "bg": n_bg},
            "hint": {"dist": 4.0, "fov_y_deg": 24, "pitch": -42, "yaw": 0, "exposure": 0.05, "bloom": 0.12,
                     "ambient": "0.004,0.008,0.016"}}
    write_ptc1(args.out, pos, col, size, meta)
    print("  总耗时 %.1fs" % (time.time() - t_start))


if __name__ == "__main__":
    main()
