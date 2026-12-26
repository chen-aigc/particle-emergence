# -*- coding: utf-8 -*-
"""NGC 1300 · 2 亿粒子「复刻」版 —— 不把粒子当像素：
  照片只作参考（结构/色相/亮度权重），每粒是独立恒星：亮度按 lognormal + 少量亮星/大光点，
  位置 jitter ±1.4px（破像素网格），有 3D 厚度（核球厚、盘薄）+ 银晕 + 球状星团。
  输入：work/astrophoto/ngc1300_esa.jpg（Hubble ACS 6637×3787 → 缩到 3840×2191）
  输出：shots/galaxy_photo/ngc1300_200m.bin（200,000,000 粒 ≈ 3.8 GB）
用法：python prep/gen_galaxy_photo_200m.py
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
SRC = ROOT / "work" / "astrophoto" / "ngc1300.jpg"
OUT = ROOT / "shots" / "galaxy_photo"
HDR = b"PTC1"
R_HALF = 0.72
CX, CY, EA, EB = 1900.0, 1050.0, 1900.0, 1120.0
BG_LEVEL, BG_RGB, LEVELS = 0.050, 0.045, 0.85
WW, HH = 3840, 2191

N_HALO = 2_500_000
N_GLOB = 250_000
N_FLARE = 60


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=200_000_000)
    ap.add_argument("--out", default=str(OUT / "ngc1300_200m.bin"))
    ap.add_argument("--seed", type=int, default=20261220)
    ap.add_argument("--gain", type=float, default=1.0)
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    N = a.particles
    t0 = time.time()
    im = Image.open(SRC).convert("RGB").resize((WW, HH), Image.LANCZOS)
    A = np.asarray(im).astype(np.float32) / 255.0
    L = (0.2126 * A[..., 0] + 0.7152 * A[..., 1] + 0.0722 * A[..., 2]).astype(np.float32)
    Lv = np.clip((L - BG_LEVEL) / LEVELS, 0, 1)
    C = np.clip((A - BG_RGB) / LEVELS, 0, 1) ** 0.95
    YY, XX = np.mgrid[0:HH, 0:WW].astype(np.float32)
    RHO = np.sqrt(((XX - CX) / EA) ** 2 + ((YY - CY) / EB) ** 2)
    WIN = np.clip((1.0 - RHO) / 0.14, 0, 1); WIN = WIN * WIN * (3 - 2 * WIN)
    mask = (Lv > 0.028) & (WIN > 0.01)
    ys, xs = np.where(mask)
    nm = len(xs)
    w = ((0.10 + Lv[ys, xs] ** 1.05) * WIN[ys, xs]).astype(np.float64)
    w /= w.sum()
    print("  photo %dx%d  mask %.1f%% (%d px)" % (WW, HH, mask.mean() * 100, nm))

    arrs = dict(pos=np.empty((N, 3), np.float32), col=np.empty((N, 3), np.uint8), size=np.empty(N, np.float32))
    i0 = 0
    CH = 20_000_000
    n_photo = N - N_HALO - 120 * 2083 - N_FLARE * 122
    d = 0
    while d < n_photo:
        n = min(CH, n_photo - d); d += n
        sel = rng.choice(nm, size=n, p=w)
        px = xs[sel].astype(np.float32) + rng.uniform(-1.4, 1.4, n).astype(np.float32)
        py = ys[sel].astype(np.float32) + rng.uniform(-1.4, 1.4, n).astype(np.float32)
        np.clip(px, 0, WW - 1.001, out=px); np.clip(py, 0, HH - 1.001, out=py)
        x0 = np.floor(px).astype(np.int32); y0 = np.floor(py).astype(np.int32)
        x1 = np.minimum(x0 + 1, WW - 1); y1 = np.minimum(y0 + 1, HH - 1)
        fx = (px - x0)[:, None]; fy = (py - y0)[:, None]
        col = ((C[y0, x0] * (1 - fx) + C[y0, x1] * fx) * (1 - fy) + (C[y1, x0] * (1 - fx) + C[y1, x1] * fx) * fy)
        lv = ((Lv[y0, x0] * (1 - fx[:, 0]) + Lv[y0, x1] * fx[:, 0]) * (1 - fy[:, 0])
              + (Lv[y1, x0] * (1 - fx[:, 0]) + Lv[y1, x1] * fx[:, 0]) * fy[:, 0])
        # 色相（归一化到最大通道=1）× 结构亮度 × 每粒独立亮度
        hue = col / np.maximum(col.max(axis=1, keepdims=True), 1e-3)
        b = rng.lognormal(np.log(0.12), 0.75, n).astype(np.float32)
        b = np.clip(b, 0.008, 1.0)
        # 更粒子：底光更暗、亮星更多更亮更大（4% / 0.8% / 0.1% 三级）
        r = rng.random(n).astype(np.float32)
        mid = r < 0.050
        hi = r < 0.015
        sup = r < 0.0030
        b[mid] = rng.uniform(1.1, 2.0, int(mid.sum())).astype(np.float32)
        b[hi] = rng.uniform(2.0, 3.2, int(hi.sum())).astype(np.float32)
        b[sup] = rng.uniform(3.2, 5.2, int(sup.sum())).astype(np.float32)
        # 星色抖动：蓝/橙
        tint = rng.random(n).astype(np.float32)
        blue = tint < 0.14
        warm = (tint >= 0.14) & (tint < 0.26)
        hue[:, 0] = np.where(blue, hue[:, 0] * 0.82, np.where(warm, hue[:, 0] * 1.08, hue[:, 0])).astype(np.float32)
        hue[:, 1] = np.where(blue, hue[:, 1] * 0.93, hue[:, 1]).astype(np.float32)
        hue[:, 2] = np.where(blue, hue[:, 2] * 1.12, np.where(warm, hue[:, 2] * 0.82, hue[:, 2])).astype(np.float32)
        B = (lv ** 0.95) * b * 0.80 * a.gain
        colout = np.clip(hue * B[:, None], 0, 1)
        size = rng.uniform(0.55, 1.15, n).astype(np.float32)
        size[mid] = rng.uniform(1.25, 1.85, int(mid.sum())).astype(np.float32)
        size[hi] = rng.uniform(1.85, 2.6, int(hi.sum())).astype(np.float32)
        size[sup] = rng.uniform(2.6, 4.2, int(sup.sum())).astype(np.float32)
        xw = (px - CX) / EA * R_HALF
        zw = (py - CY) / EA * R_HALF
        rr = np.sqrt(xw * xw + zw * zw)
        sig_y = (0.0035 + 0.018 * np.exp(-rr / 0.30)).astype(np.float32)
        yw = rng.normal(0, 1, n).astype(np.float32) * sig_y
        if i0 + n > N:
            n = N - i0
        arrs["pos"][i0:i0 + n] = np.stack([xw[:n], yw[:n], zw[:n]], 1)
        arrs["col"][i0:i0 + n] = (colout[:n] * 255).astype(np.uint8)
        arrs["size"][i0:i0 + n] = size[:n]
        i0 += n
    print("  photo 200M sampled: %.1fs (i0=%d)" % (time.time() - t0, i0))

    # ---------- 银晕 4M（三维球状，暖暗星 + 少量蓝） ----------
    n = N_HALO
    r = 0.28 + 1.15 * rng.random(n).astype(np.float32) ** 0.60
    cz = rng.uniform(-1, 1, n).astype(np.float32); ph = rng.uniform(0, 2 * np.pi, n).astype(np.float32)
    sr = np.sqrt(1 - cz * cz)
    x = r * sr * np.cos(ph); z = r * sr * np.sin(ph); y = r * cz * 0.55 + rng.normal(0, 0.01, n).astype(np.float32)
    b = rng.lognormal(np.log(0.020), 0.85, n).astype(np.float32)
    b = np.clip(b, 0.004, 0.35)
    hi = rng.random(n) < 0.0012
    b[hi] = rng.uniform(0.5, 1.1, int(hi.sum())).astype(np.float32)
    cf = rng.random(n).astype(np.float32)
    cr = np.where(cf < 0.55, 1.0, 0.82); cg = np.where(cf < 0.55, 0.88, 0.88); cb = np.where(cf < 0.55, 0.72, 1.0)
    col = np.stack([np.clip(b * cr, 0, 1), np.clip(b * cg, 0, 1), np.clip(b * cb, 0, 1)], 1) * 255.0
    sz = rng.uniform(0.55, 1.05, n).astype(np.float32); sz[hi] = rng.uniform(1.1, 1.9, int(hi.sum())).astype(np.float32)
    arrs["pos"][i0:i0 + n] = np.stack([x, y, z], 1).astype(np.float32)
    arrs["col"][i0:i0 + n] = col.astype(np.uint8); arrs["size"][i0:i0 + n] = sz
    i0 += n
    print("  halo: %.1fs" % (time.time() - t0))

    # ---------- 球状星团 120 × ~2083 ----------
    n_cl = 120; per = 2083
    rr = 0.18 + 0.95 * rng.random(n_cl).astype(np.float32) ** 0.55
    cz = rng.uniform(-1, 1, n_cl).astype(np.float32); ph = rng.uniform(0, 2 * np.pi, n_cl).astype(np.float32)
    sr = np.sqrt(1 - cz * cz)
    cx = rr * sr * np.cos(ph); czz = rr * sr * np.sin(ph); cyy = rr * cz * 0.55
    m = n_cl * per
    x = np.repeat(cx, per) + rng.normal(0, 0.006, m).astype(np.float32)
    z = np.repeat(czz, per) + rng.normal(0, 0.006, m).astype(np.float32)
    y = np.repeat(cyy, per) + rng.normal(0, 0.006, m).astype(np.float32)
    b = rng.uniform(0.22, 0.68, m).astype(np.float32)
    col = np.stack([np.clip(b * 1.0, 0, 1), np.clip(b * 0.86, 0, 1), np.clip(b * 0.62, 0, 1)], 1) * 255.0
    arrs["pos"][i0:i0 + m] = np.stack([x, y, z], 1).astype(np.float32)
    arrs["col"][i0:i0 + m] = col.astype(np.uint8); arrs["size"][i0:i0 + m] = rng.uniform(0.65, 1.15, m).astype(np.float32)
    i0 += m

    # ---------- 前景亮星 + 4 芒 flare 60 颗 ----------
    for k in range(N_FLARE):
        if k < 40:
            th = rng.uniform(0, 2 * np.pi); rr2 = rng.uniform(0.72, 1.35)
            fx_ = rr2 * np.cos(th); fz_ = rr2 * np.sin(th) * 0.6
            fy_ = rng.normal(0, 0.02)
        else:
            fx_ = rng.uniform(-1.5, 1.5); fy_ = rng.uniform(-0.9, 0.9); fz_ = rng.uniform(-0.7, 0.7)
        cp = np.array([[fx_, fy_, fz_]], np.float32) + rng.normal(0, 0.0012, (10, 3)).astype(np.float32)
        arrs["pos"][i0:i0 + 10] = cp
        arrs["col"][i0:i0 + 10] = np.array([255, 246, 232], np.uint8)
        arrs["size"][i0:i0 + 10] = rng.uniform(1.3, 2.4, 10).astype(np.float32)
        i0 += 10
        Lf = rng.uniform(0.035, 0.085) if k < 40 else rng.uniform(0.06, 0.13)
        nr = 14
        for dx_, dz_ in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            tt = np.linspace(0.06, 1.0, nr).astype(np.float32) * Lf
            rp = np.stack([fx_ + dx_ * tt, np.full(nr, fy_), fz_ + dz_ * tt], 1).astype(np.float32) + rng.normal(0, 0.0008, (nr, 3)).astype(np.float32)
            br_ = (1.0 - 0.86 * tt / Lf) * rng.uniform(0.7, 1.0, nr).astype(np.float32)
            rc = np.stack([br_ * 1.0, br_ * 0.95, br_ * 0.84], 1) * 255.0
            arrs["pos"][i0:i0 + 2 * nr] = np.tile(rp, (2, 1))
            arrs["col"][i0:i0 + 2 * nr] = np.tile(rc, (2, 1)).astype(np.uint8)
            arrs["size"][i0:i0 + 2 * nr] = np.tile(np.maximum(0.5, 0.9 * (1 - 0.5 * tt / Lf)), 2).astype(np.float32)
            i0 += 2 * nr
    print("  extras done: i0=%d / N=%d" % (i0, N))
    assert i0 == N, (i0, N)

    OUT.mkdir(parents=True, exist_ok=True)
    outp = Path(a.out)
    with open(outp, "wb") as f:
        f.write(HDR); f.write(np.array([1, N, 0, 0, 0], np.uint32).tobytes())
        arrs["pos"].tofile(f); arrs["col"].tofile(f); arrs["size"].tofile(f)
    meta = {"shot": "galaxy_photo_200m", "source": "NGC 1300 — Hubble Space Telescope ACS (2005), ESA/Hubble opo0501a",
            "credit": "NASA, ESA, and The Hubble Heritage Team (STScI/AURA)",
            "particles": int(N), "photo_sampled": int(n_photo), "halo": N_HALO, "globulars": N_GLOB, "flares": N_FLARE,
            "mode": "stars (not pixels): hue from photo × per-particle lognormal brightness + bright-star subset, 3D thickness, jitter ±1.4px",
            "R_HALF": R_HALF, "seed": a.seed, "gain": a.gain}
    (outp.parent / "ngc1300_200m.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  → %s  %.1f MB  (%.1fs)" % (outp.name, outp.stat().st_size / 1048576, time.time() - t0))


if __name__ == "__main__":
    main()
