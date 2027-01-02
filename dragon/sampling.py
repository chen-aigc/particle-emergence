# -*- coding: utf-8 -*-
"""sampling —— mesh → 粒子点云 PTC1（面积均匀采样 + 配色 + 发光眼 + 亮度/尺寸分布）
可选参数：粒子数、配色 palette（见 palettes.py）、随机种子、输出路径。
输出：<out>.bin + <out>_s.u8（每粒沿体轴坐标 s，供骨架/行波使用）+ <out>.json
"""
import json
import math
import time
from pathlib import Path

import numpy as np

from . import assets
from .palettes import get_palette

# 眼睛：居中坐标中心（眼位来自对照原图 + 高曲率点）
EYE_CENTER = np.array([-0.4155, 0.1693, 0.0695], np.float32)
EYE_SIGMA = 0.0145

# 「粒子质感」预设（--look）：控制粒径 / 亮星占比 / 亮度 —— 目标：近看轮廓清楚、远看像星星粒子
LOOKS = {
    "solid": dict(title="实心细节（默认）",
                  b_med=0.55, b_sig=0.45, mid=0.012, hi=0.0015, b_mid=(1.6, 2.8), b_hi=(2.8, 4.6),
                  sz=(0.42, 0.95), sz_mid=(1.0, 1.5), sz_hi=(1.5, 2.2), exposure_gain=1.0),
    "star": dict(title="星粒 · 细尘+亮星（远看星星粒子）",
                 b_med=0.46, b_sig=0.52, mid=0.030, hi=0.0045, b_mid=(1.9, 3.4), b_hi=(3.4, 5.4),
                 sz=(0.24, 0.62), sz_mid=(0.72, 1.12), sz_hi=(1.22, 1.85), exposure_gain=1.35),
    "star2": dict(title="星粒·更疏更闪（强星点）",
                  b_med=0.42, b_sig=0.58, mid=0.045, hi=0.0070, b_mid=(2.0, 3.6), b_hi=(3.6, 5.8),
                  sz=(0.20, 0.52), sz_mid=(0.62, 1.00), sz_hi=(1.05, 1.65), exposure_gain=1.8),
}


def sample_dragon(particles=5_000_000, out=None, palette="gold", seed=20261220, verbose=True, look="solid"):
    t0 = time.time()
    pal = get_palette(palette)
    lk = LOOKS[look]
    rng = np.random.default_rng(seed)
    d = np.load(assets.MESH)
    P = d["P"].astype(np.float32); N = d["N"].astype(np.float32); I = d["I"].astype(np.int64)
    f = np.load(assets.FEAT)
    curv = f["curv"].astype(np.float32); s = f["s"].astype(np.float32); tlum = f["tlum"].astype(np.float32)
    ctr = (P.min(0) + P.max(0)) / 2.0
    P = P - ctr
    if verbose:
        print("  mesh %d verts / %d tris | palette=%s | look=%s | particles=%d" % (len(P), len(I), palette, look, particles))
    weye_v = np.exp(-((P - EYE_CENTER) ** 2).sum(1) / (2 * EYE_SIGMA ** 2)).astype(np.float32)
    e1 = P[I[:, 1]] - P[I[:, 0]]; e2 = P[I[:, 2]] - P[I[:, 0]]
    ar = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1).astype(np.float64); ar /= ar.sum()
    cum = np.cumsum(ar)
    Ntot = int(particles)
    if out is None:
        out = assets.SHOTS / ("dragon_%sm.bin" % (("%g" % (Ntot / 1e6)).replace(".", "p")))
    outp = Path(out); outp.parent.mkdir(parents=True, exist_ok=True)
    fout = open(outp, "wb")
    fout.write(b"PTC1"); fout.write(np.array([1, Ntot, 0, 0, 0], np.uint32).tobytes())
    OFF_POS = 24; OFF_COL = 24 + 12 * Ntot; OFF_SIZE = 24 + 15 * Ntot
    sout = open(str(outp)[:-4] + "_s.u8", "wb")
    L = np.array([-0.35, 0.55, 0.76], np.float32); L /= np.linalg.norm(L)
    GOLD, CYAN, RED, EYE = pal["base"], pal["accent"], pal["tail"], pal["eye"]
    wc_a, wc_b = pal["wc"]; wcu_a, wcu_b = pal["wc_up"]; wr_a, wr_b = pal["wr"]
    CH = 4_000_000
    i0 = 0
    while i0 < Ntot:
        n = min(CH, Ntot - i0)
        ti = np.searchsorted(cum, rng.random(n), side="right"); np.minimum(ti, len(I) - 1, out=ti)
        uu = rng.random(n).astype(np.float32); vv = rng.random(n).astype(np.float32)
        m = uu + vv > 1.0
        uu[m] = 1.0 - uu[m]; vv[m] = 1.0 - vv[m]
        r1 = np.sqrt(uu); b0 = (1 - r1)[:, None]; b1 = (r1 * (1 - vv))[:, None]; b2 = (r1 * vv)[:, None]
        ia = I[ti, 0]; ib = I[ti, 1]; ic = I[ti, 2]
        p = b0 * P[ia] + b1 * P[ib] + b2 * P[ic]
        nn = b0 * N[ia] + b1 * N[ib] + b2 * N[ic]
        nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
        cu = b0[:, 0] * curv[ia] + b1[:, 0] * curv[ib] + b2[:, 0] * curv[ic]
        ss = b0[:, 0] * s[ia] + b1[:, 0] * s[ib] + b2[:, 0] * s[ic]
        tl = b0[:, 0] * tlum[ia] + b1[:, 0] * tlum[ib] + b2[:, 0] * tlum[ic]
        eye = np.clip((b0[:, 0] * weye_v[ia] + b1[:, 0] * weye_v[ib] + b2[:, 0] * weye_v[ic]) * 1.6, 0, 1)
        diff = np.clip(nn @ L, 0, 1)
        shade = 0.36 + 0.60 * diff + 0.22 * np.clip(nn[:, 2], 0, 1)
        wc0 = np.clip((cu - wc_a) / wc_b, 0, 1) ** 0.85
        upf = np.clip((nn[:, 1] - 0.02) / 0.42, 0, 1)
        wc = np.clip(wc0 * 0.75 + upf * np.clip((cu - wcu_a) / wcu_b, 0, 1) ** 0.8 * 0.85, 0, 1)
        wr = np.clip((ss - wr_a) / wr_b, 0, 1) ** 1.1
        c = GOLD[None, :] * (1 - wc[:, None]) * (1 - wr[:, None]) + CYAN[None, :] * wc[:, None] * (1 - wr[:, None] * 0.7) + RED[None, :] * wr[:, None]
        c = c * (1 - eye[:, None]) + EYE[None, :] * eye[:, None]
        tlf = np.clip((tl - 0.33) / 0.36, 0.60, 1.20)
        b = rng.lognormal(np.log(lk["b_med"]), lk["b_sig"], n).astype(np.float32); b = np.clip(b, 0.10, 1.6)
        rr = rng.random(n).astype(np.float32)
        mid = rr < lk["mid"]; hi = rr < lk["hi"]
        b[mid] = rng.uniform(*lk["b_mid"], int(mid.sum())).astype(np.float32)
        b[hi] = rng.uniform(*lk["b_hi"], int(hi.sum())).astype(np.float32)
        colf = np.clip(c * (shade * tlf)[:, None] * b[:, None] * (1.0 + 2.2 * eye[:, None]), 0, 1)
        sz = rng.uniform(*lk["sz"], n).astype(np.float32)
        sz[mid] = rng.uniform(*lk["sz_mid"], int(mid.sum())).astype(np.float32)
        sz[hi] = rng.uniform(*lk["sz_hi"], int(hi.sum())).astype(np.float32)
        sz = (sz * (1.0 + 0.45 * eye)).astype(np.float32)
        fout.seek(OFF_POS + i0 * 12); p.astype(np.float32).tofile(fout)
        fout.seek(OFF_COL + i0 * 3); (colf * 255).astype(np.uint8).tofile(fout)
        fout.seek(OFF_SIZE + i0 * 4); sz.tofile(fout)
        sout.write((np.clip(ss, 0, 1) * 255).astype(np.uint8).tobytes())
        i0 += n
        if verbose and (i0 % 4_000_000 == 0 or i0 == Ntot):
            print("  sampled %d/%d (%.1fs)" % (i0, Ntot, time.time() - t0), flush=True)
    fout.close(); sout.close()
    meta = {"kind": "dragon_particles", "particles": Ntot, "palette": palette, "look": look,
            "exposure_gain": float(lk["exposure_gain"]), "seed": seed,
            "center": [float(x) for x in ctr], "source": "Hunyuan3D GLB (即梦龙.png)", "scheme": "palette-based: base/accent/tail/eye + baked shade + texture lum + lognormal b + bright tiers"}
    (outp.parent / (outp.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        print("  → %s  %.1f MB  (%.1fs)" % (outp.name, outp.stat().st_size / 1048576, time.time() - t0))
    return outp
