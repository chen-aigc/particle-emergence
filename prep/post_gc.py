# -*- coding: utf-8 -*-
"""GC 星云粒子静态图后期：grade → unsharp → 4 芒星芒 → PNG/JPG（按分辨率自适应）
用法：python prep/post_gc.py --input out/gc_500m_raw.ppm --out out/gc_particles_500m.png
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
OUT = ROOT / "out"


def grade(a, lo=0.012, div=0.86, gam=0.95, sat=1.45, con=1.20):
    x = np.clip((a - lo) / div, 0, 1) ** gam
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    x = np.clip(lum + (x - lum) * sat, 0, 1)
    x = np.clip((x - 0.5) * con + 0.5, 0, 1)
    return np.clip(x, 0, 1)


def glints(g, s=1.0, thresh=0.42):
    """s = 分辨率缩放（3200 宽为 1）：间距/长度/核都按 s 放大。"""
    H, W = g.shape[:2]
    min_dist = int(round(26 * s))
    max_sites = int(round(1400 * s))
    k = int(round(11 * s)) | 1
    lum = 0.2126 * g[..., 0] + 0.7152 * g[..., 1] + 0.0722 * g[..., 2]
    mx = cv2.dilate(lum, np.ones((k, k), np.uint8))
    cand = np.argwhere((lum == mx) & (lum > thresh) & (lum < 0.97))
    cand = cand[np.argsort(-lum[cand[:, 0], cand[:, 1]])][:int(12000 * s)]
    sites = []
    for y, x in cand:
        ok = True
        for sx, sy in sites:
            if (x - sx) ** 2 + (y - sy) ** 2 < min_dist * min_dist:
                ok = False
                break
        if ok:
            sites.append((int(x), int(y)))
        if len(sites) >= max_sites:
            break
    out = g.copy()
    for (x, y) in sites:
        h = (x * 12.9898 + y * 78.233) % 1.0
        h2 = (x * 39.346 + y * 11.135) % 1.0
        amp = 0.20 + 0.42 * h
        L = (5.0 + 11.0 * h2) * s
        R = int(L * 1.6) + 4
        x0, x1 = max(0, x - R), min(W, x + R + 1)
        y0, y1 = max(0, y - R), min(H, y + R + 1)
        dx = (np.arange(x0, x1) - x).astype(np.float32)[None, :]
        dy = (np.arange(y0, y1) - y).astype(np.float32)[:, None]
        k1 = np.exp(-np.abs(dx) / (L * 0.30)) * np.exp(-(dy / (0.9 * s)) ** 2)
        k2 = np.exp(-np.abs(dy) / (L * 0.30)) * np.exp(-(dx / (0.9 * s)) ** 2)
        core = np.exp(-(dx * dx + dy * dy) / (2 * (2.1 * s) ** 2))
        add = (k1 + k2) * 0.8 + core * 1.1
        out[y0:y1, x0:x1] += add[..., None] * amp * np.array([1.0, 0.96, 0.86], np.float32)
    print("  glint sites:", len(sites), " (s=%.3f)" % s)
    return np.clip(out, 0, 1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(OUT / "gc_particles_raw.ppm"))
    ap.add_argument("--out", default=str(OUT / "gc_particles.png"))
    ap.add_argument("--glint", type=int, default=1)
    a = ap.parse_args(argv)
    im = Image.open(a.input).convert("RGB")
    W, H = im.size
    s = W / 3200.0
    arr = np.asarray(im).astype(np.float32) / 255.0
    g = grade(arr)
    blur = cv2.GaussianBlur(g, (0, 0), 1.6 * s)
    g = np.clip(g + 0.25 * (g - blur), 0, 1)
    if a.glint:
        g = glints(g, s=s)
    out = Image.fromarray((g * 255).astype(np.uint8))
    out.save(a.out, optimize=True)
    stem = Path(a.out).stem
    out.resize((1920, int(round(1920 * H / W))), Image.LANCZOS).save(OUT / (stem + "_1920.jpg"), quality=92)
    # 中心 1600×900 细节裁切（1:1 pixel）
    x0 = W // 2 - 800; y0 = H // 2 - 450
    out.crop((x0, y0, x0 + 1600, y0 + 900)).save(OUT / (stem + "_crop.png"))
    print("  → %s  %dx%d  %.1f MB  (+ _1920.jpg, _crop.png)" % (Path(a.out).name, W, H, Path(a.out).stat().st_size / 1048576))


if __name__ == "__main__":
    main()
