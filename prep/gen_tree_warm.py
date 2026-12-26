# -*- coding: utf-8 -*-
"""光粒子树 · 暖金版（v6，参考「金色闪光圣诞树」）—— 1 亿粒子目标点云。

与 v5 的区别（按参考图重做气质）：
    · 主体不是「白丝」而是「暖金 + 白 的闪烁针叶」：80% 粒子是密集小亮点（分团簇，像金粉）
    · 金色缎带：螺旋绕树 4.2 圈（宽 ~20px 的亮金带）
    · 顶星：五角星 + 十字光芒；背景：深蓝青（--ambient）+ 冷色 bokeh；飘雪 + 地面倒影

用法：
    python prep/gen_tree_warm.py --particles 100000000 --out shots/tree/warm_100m.bin
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")

HDR_MAGIC = b"PTC1"
TOP_Y, BOT_Y, R0 = 0.52, -0.62, 0.36
TREE_H = TOP_Y - BOT_Y
N_TIERS = 10


def R_of(t):
    return R0 * np.power(np.maximum(t, 0.0), 1.05)


def y_of(t):
    return TOP_Y - t * TREE_H


def organic(th):
    return (1.0 + 0.10 * np.sin(3 * th + 0.7) + 0.06 * np.sin(7 * th + 2.1)
            + 0.035 * np.sin(13 * th + 0.3))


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
    (path.parent / "warm_target.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  写出 %s：%.1f MB（%.1f s）" % (path, path.stat().st_size / 1048576, time.time() - t0))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=100_000_000)
    ap.add_argument("--out", default=r"D:\deepseek文件区\粒子涌现\shots\tree\warm_100m.bin")
    ap.add_argument("--seed", type=int, default=20261220)
    args = ap.parse_args(argv)
    N = args.particles
    rng = np.random.default_rng(args.seed)
    t_start = time.time()

    # 配额（按 N 的比例；bg 是固定 180 个大 bokeh）
    n_bg = 180
    n_foliage = int(N * 0.815)
    n_ribbon = int(N * 0.060)
    n_glitter = int(N * 0.008)      # 以「簇」出现：每簇 30 粒同点
    n_star = int(N * 0.006)
    n_snow = int(N * 0.020)
    n_reflect = int(N * 0.060)
    n_floor = int(N * 0.010)
    n_bauble = int(N * 0.004)
    used = n_bg + n_foliage + n_ribbon + n_glitter + n_star + n_snow + n_reflect + n_floor + n_bauble
    if used != N:
        n_snow += N - used
    print("  配额：叶 %d | 缎带 %d | 闪点 %d | 星 %d | 雪 %d | 倒影 %d | 地光 %d | 饰球 %d | 背景 %d"
          % (n_foliage, n_ribbon, n_glitter, n_star, n_snow, n_reflect, n_floor, n_bauble, n_bg))

    pos = np.empty((N, 3), dtype=np.float32)
    col = np.empty((N, 3), dtype=np.uint8)
    size = np.empty(N, dtype=np.float32)
    i0 = 0

    def put(i_start, p, c, sz):
        n = p.shape[0]
        pos[i_start:i_start + n] = p
        col[i_start:i_start + n] = np.clip(c, 0, 255).astype(np.uint8)
        size[i_start:i_start + n] = sz

    def sample_tree(n, outer_bias=0.0):
        t = rng.random(n).astype(np.float32) ** 0.62
        th = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
        rmax = R_of(t) * organic(th).astype(np.float32)
        u = rng.random(n).astype(np.float32)
        if outer_bias > 0:
            u = u * (1 - outer_bias) + outer_bias
        rr = rmax * np.sqrt(u) * 0.97
        y = y_of(t) + rng.standard_normal(n, dtype=np.float32) * 0.006
        return np.stack([rr * np.cos(th), y, rr * np.sin(th)], axis=1).astype(np.float32)

    # ---------- ① 针叶（暖金/白 闪光小点，60% 成团簇） ----------
    t0 = time.time()
    n_clumps = 12000
    cpos = sample_tree(n_clumps)
    crad = rng.uniform(0.012, 0.042, n_clumps).astype(np.float32)
    n_cp = int(n_foliage * 0.60)
    cid = rng.integers(0, n_clumps, n_cp)
    p1 = cpos[cid] + rng.standard_normal((n_cp, 3), dtype=np.float32) * crad[cid][:, None]
    p2 = sample_tree(n_foliage - n_cp)
    p = np.concatenate([p1, p2])
    del p1, p2, cid

    pick = rng.random(n_foliage)
    cr = np.where(pick < 0.52, 1.0, np.where(pick < 0.78, 1.0, np.where(pick < 0.90, 0.86, 1.0))).astype(np.float32)
    cg = np.where(pick < 0.52, 0.75, np.where(pick < 0.78, 0.93, np.where(pick < 0.90, 0.92, 0.60))).astype(np.float32)
    cb = np.where(pick < 0.52, 0.38, np.where(pick < 0.78, 0.80, np.where(pick < 0.90, 1.00, 0.22))).astype(np.float32)
    bright = rng.uniform(0.006, 0.020, n_foliage).astype(np.float32)
    bright[:n_cp] *= 1.8
    spark = rng.random(n_foliage) < 0.0015
    bright = np.where(spark, rng.uniform(0.5, 1.0, n_foliage).astype(np.float32), bright)
    c = np.stack([bright * cr, bright * cg, bright * cb], axis=1) * 255.0
    sz = rng.uniform(0.55, 1.15, n_foliage).astype(np.float32)
    sz = np.where(spark, sz * 2.0, sz)
    put(i0, p, c, sz)
    i0 += n_foliage
    del p, cr, cg, cb, bright, sz, pick
    print("    针叶 %.1fs" % (time.time() - t0))

    # ---------- ② 闪点（每簇 30 粒同点，暖白/金 → 大亮星点 + bloom） ----------
    t0 = time.time()
    per_gl = 18
    n_gl = n_glitter // per_gl
    gc = sample_tree(n_gl, outer_bias=0.45)
    gj = rng.standard_normal((n_gl, 3), dtype=np.float32) * 0.0012
    gc += gj
    gp = np.repeat(gc, per_gl, axis=0)
    gsel = rng.random(n_gl)
    gr = np.where(gsel < 0.55, 1.0, 0.80).astype(np.float32)
    gg = np.where(gsel < 0.55, 0.93, 0.90).astype(np.float32)
    gb = np.where(gsel < 0.55, 0.78, 1.00).astype(np.float32)
    gc_col = np.stack([gr * 0.7, gg * 0.7, gb * 0.7], axis=1) * 255.0
    gc_col = np.repeat(gc_col, per_gl, axis=0)
    gsz = np.repeat(rng.uniform(2.0, 4.2, n_gl).astype(np.float32), per_gl)
    put(i0, gp, gc_col, gsz)
    i0 += n_gl * per_gl
    del gp, gc_col, gsz, gc, gj
    print("    闪点 %.1fs" % (time.time() - t0))

    # ---------- ③ 金色缎带：螺旋 4.2 圈，宽 ~20px（半宽 0.019 world） ----------
    t0 = time.time()
    turns = 4.2
    g = rng.random(n_ribbon).astype(np.float32) * 0.96 + 0.02
    th = (2 * np.pi * turns * g + 0.6).astype(np.float32)
    rr = R_of(g) * organic(th).astype(np.float32) * 0.97 + 0.012
    # 带宽：主要在 y 方向 ±0.019 + 径向 ±0.008
    yoff = rng.normal(0, 0.011, n_ribbon).astype(np.float32)
    roff = rng.normal(0, 0.006, n_ribbon).astype(np.float32)
    yy = y_of(g) + yoff
    rr = rr + roff
    p = np.stack([rr * np.cos(th), yy, rr * np.sin(th)], axis=1).astype(np.float32)
    b = rng.uniform(0.14, 0.42, n_ribbon).astype(np.float32)
    sp_r = rng.random(n_ribbon) < 0.04
    b = np.where(sp_r, rng.uniform(0.7, 1.0, n_ribbon).astype(np.float32), b)
    c = np.stack([b * 1.0, b * 0.78, b * 0.32], axis=1) * 255.0
    sz = rng.uniform(0.7, 1.45, n_ribbon).astype(np.float32)
    sz = np.where(sp_r, sz * 1.9, sz)
    put(i0, p, c, sz)
    i0 += n_ribbon
    print("    缎带 %.1fs" % (time.time() - t0))

    # ---------- ④ 顶星：五角星 + 十字光芒 + 光晕 ----------
    t0 = time.time()
    star_cy = TOP_Y + 0.095
    n_star_body = int(n_star * 0.45)
    n_star_ray = int(n_star * 0.12)
    n_star_halo = n_star - n_star_body - n_star_ray
    ph = rng.uniform(0, 2 * np.pi, n_star_body).astype(np.float32)
    # 五角星：r(φ) = r_out*(0.28 + 0.72*|cos(2.5*(φ-π/2))|^2.2)
    rmax_s = 0.095
    rstar = rmax_s * (0.20 + 0.80 * np.abs(np.cos(2.5 * (ph - np.pi / 2))) ** 7.0)
    rr = rstar * np.sqrt(rng.random(n_star_body)).astype(np.float32)
    p1 = np.stack([rr * np.cos(ph), star_cy + rr * np.sin(ph), rng.normal(0, 0.003, n_star_body)], axis=1).astype(np.float32)
    b1 = rng.uniform(0.25, 0.55, n_star_body).astype(np.float32)
    c1 = np.stack([b1 * 1.0, b1 * 0.95, b1 * 0.80], axis=1) * 255.0
    s1 = rng.uniform(1.0, 2.2, n_star_body).astype(np.float32)
    # 十字光芒：横竖两条细线（±x 0.20，±y 0.16），亮度递减
    h0 = n_star_ray // 2
    rx = rng.uniform(-0.20, 0.20, h0).astype(np.float32)
    ry = rng.uniform(-0.16, 0.16, n_star_ray - h0).astype(np.float32)
    p2 = np.concatenate([
        np.stack([rx, star_cy + rng.normal(0, 0.0018, h0), rng.normal(0, 0.003, h0)], axis=1),
        np.stack([rng.normal(0, 0.0018, n_star_ray - h0), star_cy + ry, rng.normal(0, 0.003, n_star_ray - h0)], axis=1),
    ]).astype(np.float32)
    rdist = np.concatenate([np.abs(rx), np.abs(ry)])
    bb = (0.30 * np.exp(-rdist * 14)).astype(np.float32)
    c2 = np.stack([bb * 1.0, bb * 0.96, bb * 0.86], axis=1) * 255.0
    s2 = np.full(n_star_ray, 1.0, dtype=np.float32)
    # 光晕
    p3 = np.stack([rng.normal(0, 0.045, n_star_halo), star_cy + rng.normal(0, 0.045, n_star_halo),
                   rng.normal(0, 0.01, n_star_halo)], axis=1).astype(np.float32)
    b3 = rng.uniform(0.008, 0.03, n_star_halo).astype(np.float32)
    c3 = np.stack([b3 * 1.0, b3 * 0.92, b3 * 0.75], axis=1) * 255.0
    s3 = rng.uniform(2.0, 5.0, n_star_halo).astype(np.float32)
    put(i0, np.concatenate([p1, p2, p3]), np.concatenate([c1, c2, c3]), np.concatenate([s1, s2, s3]))
    i0 += n_star
    print("    顶星 %.1fs" % (time.time() - t0))

    # ---------- ⑤ 小饰球：24 颗暖金/白金小球 ----------
    t0 = time.time()
    nb = 24
    per = max(1, n_bauble // nb)
    n_ba = per * nb
    bt = rng.uniform(0.12, 0.90, nb)
    bth = rng.uniform(0, 2 * np.pi, nb)
    br = rng.uniform(0.014, 0.026, nb)
    rr_b = R_of(bt) * rng.uniform(0.78, 0.98, nb)
    bc = np.stack([rr_b * np.cos(bth), y_of(bt) - 0.01, rr_b * np.sin(bth)], axis=1)
    bid = np.repeat(np.arange(nb), per)
    nrm = rng.normal(size=(n_ba, 3)).astype(np.float32)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    p = bc[bid] + nrm * br[bid][:, None]
    light = np.array([0.25, 0.8, 0.55], dtype=np.float32)
    light /= np.linalg.norm(light)
    view = np.array([0.0, 0.1, 1.0], dtype=np.float32)
    view /= np.linalg.norm(view)
    half = (light + view) / np.linalg.norm(light + view)
    ndl = np.clip(nrm @ light, 0, 1)
    ndv = np.clip(nrm @ view, 0, 1)
    spec = np.clip(nrm @ half, 0, 1) ** 40
    brg = (0.12 + 0.85 * ndl ** 1.2 * (0.35 + 0.65 * ndv) + 2.4 * spec).astype(np.float32)
    gold = rng.random(nb)[bid] < 0.65
    cr = np.ones(n_ba, dtype=np.float32)
    cg = np.where(gold, 0.72, 0.88) + 0.6 * spec
    cb = np.where(gold, 0.28, 0.72) + 0.6 * spec
    c = np.stack([brg * cr, brg * cg, brg * cb], axis=1) * 255.0
    sz = rng.uniform(0.9, 1.5, n_ba).astype(np.float32)
    put(i0, p, c, sz)
    i0 += n_ba
    print("    饰球 %.1fs" % (time.time() - t0))

    # ---------- ⑥ 倒影（把树镜像到地面以下，压扁 0.55、压暗） ----------
    t0 = time.time()
    rp = sample_tree(n_reflect)
    rp[:, 1] = -1.24 - rp[:, 1] * 0.55
    rp[:, 0] *= 0.92
    rp[:, 2] *= 0.92
    rb = rng.uniform(0.03, 0.1, n_reflect).astype(np.float32)
    rc = np.stack([rb * 1.0, rb * 0.82, rb * 0.52], axis=1) * 255.0
    rsz = rng.uniform(0.7, 1.3, n_reflect).astype(np.float32)
    put(i0, rp, rc, rsz)
    i0 += n_reflect
    print("    倒影 %.1fs" % (time.time() - t0))

    # ---------- ⑦ 地面光带（y≈-0.63 一条暖光） ----------
    t0 = time.time()
    p = np.stack([rng.normal(0, 0.30, n_floor), -0.62 - np.abs(rng.normal(0, 0.012, n_floor)),
                  rng.normal(0, 0.14, n_floor)], axis=1).astype(np.float32)
    b = rng.uniform(0.08, 0.3, n_floor).astype(np.float32)
    c = np.stack([b * 1.0, b * 0.78, b * 0.42], axis=1) * 255.0
    put(i0, p, c, rng.uniform(0.7, 1.4, n_floor).astype(np.float32))
    i0 += n_floor
    print("    地光 %.1fs" % (time.time() - t0))

    # ---------- ⑧ 飘雪 + 大散景雪 ----------
    t0 = time.time()
    n_big_snow = min(900, n_snow // 10)
    n_small = n_snow - n_big_snow
    p = np.stack([rng.uniform(-1.05, 1.05, n_small), rng.uniform(-0.62, 0.85, n_small),
                  rng.uniform(-0.6, 0.5, n_small)], axis=1).astype(np.float32)
    b = rng.uniform(0.15, 0.6, n_small).astype(np.float32)
    c = np.stack([b * 0.86, b * 0.92, b * 1.0], axis=1) * 255.0
    put(i0, p, c, rng.uniform(0.6, 1.5, n_small).astype(np.float32))
    i0 += n_small
    p = np.stack([rng.uniform(-1.05, 1.05, n_big_snow), rng.uniform(-0.6, 0.85, n_big_snow),
                  rng.uniform(-0.6, 0.4, n_big_snow)], axis=1).astype(np.float32)
    b = rng.uniform(0.4, 1.0, n_big_snow).astype(np.float32)
    c = np.stack([b * 0.85, b * 0.92, b * 1.0], axis=1) * 255.0
    put(i0, p, c, rng.uniform(3.5, 8.5, n_big_snow).astype(np.float32))
    i0 += n_big_snow
    print("    雪 %.1fs" % (time.time() - t0))

    # ---------- ⑨ 背景大 bokeh：冷蓝青 / 暖金 柔光团 ----------
    t0 = time.time()
    p = np.stack([rng.uniform(-1.25, 1.25, n_bg), rng.uniform(-0.75, 0.9, n_bg),
                  rng.uniform(-0.9, -0.2, n_bg)], axis=1).astype(np.float32)
    pick = rng.random(n_bg)
    b = rng.uniform(0.15, 0.45, n_bg).astype(np.float32)
    cr = np.where(pick < 0.7, 0.45, 1.0)
    cg = np.where(pick < 0.7, 0.72, 0.85)
    cb = np.where(pick < 0.7, 1.0, 0.55)
    c = np.stack([b * cr, b * cg, b * cb], axis=1) * 255.0
    put(i0, p, c, rng.uniform(6.0, 18.0, n_bg).astype(np.float32))
    i0 += n_bg
    print("    背景 %.1fs" % (time.time() - t0))

    assert i0 <= N
    if i0 < N:
        n_pad = N - i0
        put(i0, np.zeros((n_pad, 3), dtype=np.float32), np.zeros((n_pad, 3)), np.zeros(n_pad, dtype=np.float32))
        i0 = N
    meta = {"shot": "tree_warm", "particles": N, "seed": args.seed,
            "groups": {"foliage": n_foliage, "glitter": n_gl, "ribbon": n_ribbon,
                       "star": n_star, "bauble": n_ba, "reflect": n_reflect,
                       "floor": n_floor, "snow": n_snow, "bg": n_bg},
            "hint": {"dist": 3.6, "fov_y_deg": 24, "exposure": 0.03, "bloom": 0.12,
                     "ambient": "0.004,0.010,0.016"}}
    write_ptc1(args.out, pos, col, size, meta)
    print("  总耗时 %.1fs" % (time.time() - t_start))


if __name__ == "__main__":
    main()
