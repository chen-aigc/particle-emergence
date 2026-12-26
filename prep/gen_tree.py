# -*- coding: utf-8 -*-
"""光粒子树（v0.4 第 5 段）的目标点云生成器 —— 分层枝条版。

输出：PTC1 二进制（pos f32[n,3] → color u8[n,3] → size f32[n]），全程序化生成，不用素材。
    python prep/gen_tree.py --particles 50000000 --out shots/tree/target.bin

坐标：y 向上，树底 y=-0.62、树顶 y=+0.52，底半径 0.36；相机在 (0, 0, +dist) 看向原点。
造型：11 层「裙摆」枝条（每层从内向外、下垂的细丝），层与层之间留缝 → 像参考图的尖锥松树；
      4 条金色螺旋灯串 + 48 颗红/金装饰球 + 顶星 + 飘雪。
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
STRANDS_PER_TIER = 38          # 每层 38 根 → 380 根


def R_of(t):
    """圆锥半径：t=0 树顶，t=1 树底（下宽上窄）。"""
    return R0 * np.power(np.maximum(t, 0.0), 1.15)


def y_of(t):
    return TOP_Y - t * TREE_H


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
    meta.update({"magic": "PTC1", "version": 1, "n": int(n),
                 "layout": {"pos": "f32[n,3]", "color": "u8[n,3]", "size": "f32[n]"},
                 "file_bytes": path.stat().st_size})
    (path.parent / "target.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  写出 %s：%.1f MB（%.1f s）" % (path, path.stat().st_size / 1048576, time.time() - t0))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=50_000_000)
    ap.add_argument("--out", default=r"D:\deepseek文件区\粒子涌现\shots\tree\target.bin")
    ap.add_argument("--seed", type=int, default=20261219)
    args = ap.parse_args(argv)
    N = args.particles
    rng = np.random.default_rng(args.seed)
    t_start = time.time()

    # 分组配额
    n_strand = int(N * 0.820)
    n_rim = int(N * 0.030)        # 每层底缘亮边（分层感）
    n_glow = int(N * 0.012)       # 大发光点（灯点 / 星点）
    n_body = int(N * 0.005)
    n_garland = int(N * 0.080)
    n_orn = int(N * 0.030)
    n_star = int(N * 0.007)
    n_orn_actual = (n_orn // 48) * 48          # 48 颗均分；余数并入飘雪
    n_snow = N - (n_strand + n_rim + n_glow + n_body + n_garland + n_orn_actual + n_star)
    print("  分组：光丝 %d | 层缘 %d | 发光点 %d | 树体 %d | 金珠 %d | 装饰球 %d | 顶星 %d | 飘雪 %d"
          % (n_strand, n_rim, n_glow, n_body, n_garland, n_orn_actual, n_star, n_snow))

    pos = np.empty((N, 3), dtype=np.float32)
    col = np.empty((N, 3), dtype=np.uint8)
    size = np.empty(N, dtype=np.float32)

    def put(i0, p, c, sz):
        n = p.shape[0]
        pos[i0:i0 + n] = p
        col[i0:i0 + n] = np.clip(c, 0, 255).astype(np.uint8)
        size[i0:i0 + n] = sz

    # ---------- ① 分层裙摆光丝：10 层 × 38 根（从层顶轴心向外下垂到层底外缘） ----------
    t0 = time.time()
    strands_per_tier = STRANDS_PER_TIER
    nb_total = N_TIERS * strands_per_tier
    tier_of_branch = np.repeat(np.arange(N_TIERS), strands_per_tier)
    t_lo = tier_of_branch / N_TIERS
    t_hi = (tier_of_branch + 1) / N_TIERS
    y_top_b = y_of(t_lo)
    y_bot_b = y_of(t_hi)
    Rk = R_of(t_hi)                                   # 该层底外缘半径
    theta_b = rng.uniform(0, 2 * np.pi, nb_total)
    lf_b = rng.uniform(0.38, 1.14, nb_total)          # 长短差更大 → 边缘更参差、不整齐
    twist_b = rng.uniform(-0.30, 0.30, nb_total)
    # 有机轮廓：同样半径处，不同方位角的外缘不一样（不再是一个光滑圆锥）
    organic = (1.0 + 0.10 * np.sin(3 * theta_b + 0.7) + 0.06 * np.sin(7 * theta_b + 2.1)
               + 0.035 * np.sin(13 * theta_b + 0.3))
    Rk_eff = Rk * lf_b * organic
    wob_ph = rng.uniform(0, 2 * np.pi, nb_total).astype(np.float32)
    wob_amp = rng.uniform(0.004, 0.016, nb_total).astype(np.float32)

    bid = rng.integers(0, nb_total, n_strand)
    s = np.power(rng.random(n_strand).astype(np.float32), 0.9)   # 0=层顶轴心 → 1=层底外缘
    r = Rk_eff[bid] * (0.08 + 0.92 * np.power(s, 1.15)) + wob_amp[bid] * np.sin(6.0 * s + wob_ph[bid])
    th = theta_b[bid] + twist_b[bid] * np.power(s, 1.3)
    yy = y_top_b[bid] - (y_top_b[bid] - y_bot_b[bid]) * np.power(s, 0.92)
    jit = rng.standard_normal((n_strand, 3), dtype=np.float32) * 0.0036
    p = np.stack([r * np.cos(th) + jit[:, 0], yy + jit[:, 1], r * np.sin(th) + jit[:, 2]], axis=1).astype(np.float32)

    # 颜色：冰白 → 浅蓝；外端更亮；少量暖白闪光
    tip = 0.50 + 0.70 * s ** 1.4
    # 绝大多数粒子很暗（只铺结构），约 1.5% 是亮闪点 → 1 亿密度下仍是颗粒 / 星点，不是白线
    base = rng.uniform(0.02, 0.085, n_strand).astype(np.float32) * tip
    spark = rng.random(n_strand) < 0.015
    base = np.where(spark, rng.uniform(0.8, 1.9, n_strand).astype(np.float32) * tip, base)
    # 闪点给大一点、偏白
    sz_spark = 1.6
    tint = rng.uniform(0.0, 1.0, n_strand).astype(np.float32)
    cr = 0.58 + 0.30 * tint
    cg = 0.76 + 0.21 * tint
    cb = 1.00 - 0.04 * tint
    warm = rng.random(n_strand) < 0.025
    cr = np.where(warm, 1.0, cr)
    cg = np.where(warm, 0.90, cg)
    cb = np.where(warm, 0.68, cb)
    c = np.stack([base * cr, base * cg, base * cb], axis=1) * 255.0
    sz = rng.uniform(0.55, 1.1, n_strand).astype(np.float32)
    sz = np.where(spark, sz * sz_spark, sz)
    put(0, p, c, sz)
    print("    光丝 %.1fs" % (time.time() - t0))

    # ---------- ② 树体：很淡的锥形内雾（让树有体积，不抢戏） ----------
    t0 = time.time()
    i0 = n_strand
    t = rng.random(n_body) ** 0.55
    th = rng.uniform(0, 2 * np.pi, n_body)
    rr = R_of(t) * np.sqrt(rng.random(n_body)) * 0.88
    p = np.stack([rr * np.cos(th), y_of(t) + rng.normal(0, 0.008, n_body),
                  rr * np.sin(th)], axis=1).astype(np.float32)
    b = rng.uniform(0.08, 0.25, n_body).astype(np.float32)
    c = np.stack([b * 0.62, b * 0.80, b * 1.0], axis=1) * 255.0
    put(i0, p, c, rng.uniform(0.50, 0.90, n_body).astype(np.float32))
    print("    树体 %.1fs" % (time.time() - t0))

    # ---------- ③ 金珠灯串：4 条绕锥螺旋（贴着枝条外侧） ----------
    t0 = time.time()
    i0 += n_body
    n_hel = 4
    h_id = rng.integers(0, n_hel, n_garland)
    g = rng.random(n_garland).astype(np.float32)
    turns = 5.5
    th = (h_id + g * turns * 2 * np.pi + h_id * 1.7).astype(np.float32)
    tg = 0.03 + 0.94 * g
    rr = R_of(tg) * 0.90 + 0.02 + rng.normal(0, 0.012, n_garland).astype(np.float32)
    p = np.stack([rr * np.cos(th), y_of(tg) + rng.normal(0, 0.006, n_garland),
                  rr * np.sin(th)], axis=1).astype(np.float32)
    bead = rng.random(n_garland) < 0.05
    b = np.where(bead, rng.uniform(0.8, 1.5, n_garland), rng.uniform(0.28, 0.7, n_garland)).astype(np.float32)
    c = np.stack([b * 1.0, b * 0.76, b * 0.36], axis=1) * 255.0
    sz = np.where(bead, rng.uniform(1.7, 2.8, n_garland), rng.uniform(0.65, 1.2, n_garland)).astype(np.float32)
    put(i0, p, c, sz)
    print("    金珠 %.1fs" % (time.time() - t0))

    # ---------- ④ 装饰球：48 颗（红 80% / 金 20%） ----------
    t0 = time.time()
    i0 += n_garland
    n_ball = 48
    per = n_orn_actual // n_ball
    bt = rng.uniform(0.14, 0.93, n_ball)
    bth = rng.uniform(0, 2 * np.pi, n_ball)
    br = rng.uniform(0.026, 0.046, n_ball)
    rr_b = R_of(bt) * rng.uniform(0.80, 1.06, n_ball)
    bc = np.stack([rr_b * np.cos(bth), y_of(bt) - 0.012, rr_b * np.sin(bth)], axis=1)
    bidx = np.repeat(np.arange(n_ball), per)
    nrm = rng.normal(size=(n_orn_actual, 3)).astype(np.float32)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    p = bc[bidx] + nrm * br[bidx][:, None]
    light = np.array([0.25, 0.80, 0.55], dtype=np.float32)
    light /= np.linalg.norm(light)
    view = np.array([0.0, 0.10, 1.0], dtype=np.float32)
    view /= np.linalg.norm(view)
    half = light + view
    half /= np.linalg.norm(half)
    ndl = np.clip(nrm @ light, 0, 1)
    ndv = np.clip(nrm @ view, 0, 1)                 # 视线因子：球边缘 → 0（边缘暗）
    spec = np.clip(nrm @ half, 0, 1) ** 60          # 高光点（球面反射，更集中）
    # 漫反射底 + 边缘暗 + 高光：更像一颗实心球
    brg = (0.05 + 1.15 * ndl ** 1.2 * (0.30 + 0.70 * ndv ** 0.7) + 2.8 * spec).astype(np.float32)
    gold = rng.random(n_ball)[bidx] < 0.2
    # 红球 / 金球；高光处往白偏
    cr = np.where(gold, 1.0, 1.0)
    cg = np.where(gold, 0.66, 0.07) + 0.90 * spec
    cb = np.where(gold, 0.24, 0.09) + 0.90 * spec
    c = np.stack([brg * cr, brg * cg, brg * cb], axis=1) * 255.0
    sz = np.where(spec > 0.3, rng.uniform(1.0, 1.5, n_orn_actual), rng.uniform(0.8, 1.25, n_orn_actual)).astype(np.float32)
    put(i0, p, c, sz)
    i0 += n_orn_actual
    print("    装饰球 %.1fs" % (time.time() - t0))

    # ---------- ⑤ 顶星：四芒星 + 光晕 ----------
    t0 = time.time()
    star_cy = TOP_Y + 0.085
    n_star_halo = int(n_star * 0.45)
    n_star_body = n_star - n_star_halo
    ph = rng.uniform(0, 2 * np.pi, n_star_body).astype(np.float32)
    rmax = 0.085
    rs = rmax * (0.06 + 0.94 * np.abs(np.cos(2 * ph)) ** 9)
    r = rs * np.sqrt(rng.random(n_star_body))
    p1 = np.stack([r * np.cos(ph), star_cy + r * np.sin(ph), rng.normal(0, 0.004, n_star_body)], axis=1).astype(np.float32)
    b1 = rng.uniform(0.7, 1.5, n_star_body).astype(np.float32)
    c1 = np.stack([b1 * 1.0, b1 * 0.97, b1 * 0.86], axis=1) * 255.0
    s1 = rng.uniform(1.0, 2.0, n_star_body).astype(np.float32)
    p2 = np.stack([rng.normal(0, 0.04, n_star_halo),
                   star_cy + rng.normal(0, 0.04, n_star_halo),
                   rng.normal(0, 0.01, n_star_halo)], axis=1).astype(np.float32)
    b2 = rng.uniform(0.08, 0.28, n_star_halo).astype(np.float32)
    c2 = np.stack([b2 * 1.0, b2 * 0.94, b2 * 0.80], axis=1) * 255.0
    s2 = rng.uniform(1.5, 3.0, n_star_halo).astype(np.float32)
    put(i0, np.concatenate([p1, p2]), np.concatenate([c1, c2]), np.concatenate([s1, s2]))
    i0 += n_star
    print("    顶星 %.1fs" % (time.time() - t0))

    # ---------- ⑤b 层底缘亮边（每层底边一圈更亮的粒子 → 看清「一层一层」） ----------
    t0 = time.time()
    rid = rng.integers(0, N_TIERS, n_rim)
    th_r = rng.uniform(0, 2 * np.pi, n_rim).astype(np.float32)
    org_r = (1.0 + 0.10 * np.sin(3 * th_r + 0.7) + 0.06 * np.sin(7 * th_r + 2.1)
             + 0.035 * np.sin(13 * th_r + 0.3))
    Rk_r = R_of((rid + 1) / N_TIERS).astype(np.float32) * org_r * rng.uniform(0.93, 1.10, n_rim).astype(np.float32)
    # 弧段调制：一圈里只亮 2~3 段（像枝头挂的灯），再加径向散开 → 不成「底座光环」
    gate_r = 0.35 + 0.65 * np.clip(np.sin(3.0 * th_r + rid * 1.7 + 0.6), 0, 1)
    gate_r = gate_r * rng.uniform(0.35, 1.0, n_rim).astype(np.float32)
    rr = Rk_r * rng.uniform(0.94, 1.06, n_rim).astype(np.float32)
    yy = (y_of((rid + 1) / N_TIERS).astype(np.float32)
          + rng.normal(0, 0.010, n_rim).astype(np.float32)
          - rng.uniform(0.0, 0.05, n_rim).astype(np.float32))
    p = np.stack([rr * np.cos(th_r), yy, rr * np.sin(th_r)], axis=1).astype(np.float32)
    b = rng.uniform(0.22, 0.62, n_rim).astype(np.float32) * gate_r
    sp_r = rng.random(n_rim) < 0.03
    b = np.where(sp_r, np.minimum(1.8, b * 2.6), b)
    c = np.stack([b * 0.70, b * 0.85, b * 1.0], axis=1) * 255.0
    sz = rng.uniform(0.7, 1.25, n_rim).astype(np.float32)
    sz = np.where(sp_r, sz * 1.8, sz)
    put(i0, p, c, sz)
    i0 += n_rim
    print("    层缘 %.1fs" % (time.time() - t0))

    # ---------- ⑤c 大发光点：树上的灯点 / 星点（暖白 / 冷白 / 金） ----------
    t0 = time.time()
    gid = rng.integers(0, nb_total, n_glow)
    gs = np.power(rng.random(n_glow).astype(np.float32), 0.7)
    gr = Rk_eff[gid] * (0.08 + 0.92 * np.power(gs, 1.15))
    gth = theta_b[gid] + twist_b[gid] * np.power(gs, 1.3)
    gyy = y_top_b[gid] - (y_top_b[gid] - y_bot_b[gid]) * np.power(gs, 0.92)
    gj = rng.standard_normal((n_glow, 3), dtype=np.float32) * 0.004
    p = np.stack([gr * np.cos(gth) + gj[:, 0], gyy + gj[:, 1], gr * np.sin(gth) + gj[:, 2]], axis=1).astype(np.float32)
    pick = rng.random(n_glow)
    gr_c = np.where(pick < 0.62, 1.0, np.where(pick < 0.82, 0.72, 1.0)).astype(np.float32)
    gg_c = np.where(pick < 0.62, 0.92, np.where(pick < 0.82, 0.88, 0.76)).astype(np.float32)
    gb_c = np.where(pick < 0.62, 0.70, np.where(pick < 0.82, 1.0, 0.38)).astype(np.float32)
    c = np.stack([gr_c, gg_c, gb_c], axis=1) * 255.0
    sz = rng.uniform(1.6, 3.2, n_glow).astype(np.float32)
    sz = np.where(rng.random(n_glow) < 0.15, sz * 1.6, sz)
    put(i0, p, c, sz)
    i0 += n_glow
    print("    发光点 %.1fs" % (time.time() - t0))

    # ---------- ⑥ 飘雪：体积随机点 ----------
    t0 = time.time()
    p = np.stack([rng.uniform(-0.80, 0.80, n_snow),
                  rng.uniform(-0.68, 0.80, n_snow),
                  rng.uniform(-0.65, 0.65, n_snow)], axis=1).astype(np.float32)
    b = rng.uniform(0.10, 0.55, n_snow).astype(np.float32)
    tw = rng.random(n_snow) < 0.08
    b = np.where(tw, b * 1.9, b)
    c = np.stack([b * 0.72, b * 0.86, b * 1.0], axis=1) * 255.0
    sz = rng.uniform(0.55, 1.2, n_snow).astype(np.float32)
    put(i0, p, c, sz)
    print("    飘雪 %.1fs" % (time.time() - t0))

    meta = {"shot": "tree", "particles": int(N), "seed": args.seed,
            "groups": {"strands": n_strand, "rim": n_rim, "glow": n_glow, "body": n_body,
                       "garland": n_garland, "ornaments": n_orn_actual, "star": n_star, "snow": n_snow},
            "camera_hint": {"target": [0, -0.04, 0], "dist": 3.6, "fov_y_deg": 24, "yaw_deg": 0, "pitch_deg": 0}}
    write_ptc1(args.out, pos, col, size, meta)
    print("  总耗时 %.1fs" % (time.time() - t_start))


if __name__ == "__main__":
    main()
