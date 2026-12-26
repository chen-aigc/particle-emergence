# -*- coding: utf-8 -*-
"""银河系中心（NASA Great Observatories / PIA12348）→ 2 亿粒子「静态」复刻（不把粒子当像素）
  参考图：work/astrophoto/PIA12348.jpg（2896×1448，NASA/JPL-Caltech/ESA/CXC/STScI）
  · 照片只作参考：色相 hue + 结构亮度 lv + 采样权重
  · 每粒独立：亮度 lognormal + 亮星三级（3% / 0.8% / 0.12%）、jitter ±1.6px、size、星色微抖
  · 平面映射 x∈±0.90 / y∈±0.45 world + 小深度 z 抖动（±0.02）→ 相机 dist 2.2 / fov 24 → 3200×1600 满幅
  输出：shots/gc/gc_200m.bin（200,000,000 粒）
用法：python prep/gen_gc_particles.py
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
SRC = ROOT / "work" / "astrophoto" / "PIA12348.jpg"
OUT = ROOT / "shots" / "gc"
HDR = b"PTC1"
WX = 1.80           # world 宽（x ∈ ±0.90）
WY = 0.90           # world 高（y ∈ ±0.45）
BG_LEVEL, BG_RGB, LEVELS = 0.045, 0.030, 0.90


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=200_000_000)
    ap.add_argument("--out", default=str(OUT / "gc_200m.bin"))
    ap.add_argument("--seed", type=int, default=20261220)
    ap.add_argument("--gain", type=float, default=1.0)
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    N = a.particles
    t0 = time.time()
    im = Image.open(SRC).convert("RGB")
    W, H = im.size
    A = np.asarray(im).astype(np.float32) / 255.0
    L = (0.2126 * A[..., 0] + 0.7152 * A[..., 1] + 0.0722 * A[..., 2]).astype(np.float32)
    Lv = np.clip((L - BG_LEVEL) / LEVELS, 0, 1)
    C = np.clip((A - BG_RGB) / LEVELS, 0, 1) ** 0.95
    w = (0.06 + Lv ** 1.05).astype(np.float64)
    w /= w.sum()
    wflat = w.ravel()
    print("  photo %dx%d  mean Lv %.3f  (weighted sampling, full frame)" % (W, H, float((w.ravel() * Lv.ravel()).sum() / (Lv.size))))

    arrs = dict(pos=np.empty((N, 3), np.float32), col=np.empty((N, 3), np.uint8), size=np.empty(N, np.float32))
    i0 = 0
    CH = 20_000_000
    d = 0
    while d < N:
        n = min(CH, N - d); d += n
        sel = rng.choice(W * H, size=n, p=wflat)
        sy_ = (sel // W).astype(np.float32); sx_ = (sel % W).astype(np.float32)
        px = sx_ + rng.uniform(-1.3, 1.3, n).astype(np.float32)
        py = sy_ + rng.uniform(-1.3, 1.3, n).astype(np.float32)
        np.clip(px, 0, W - 1.001, out=px); np.clip(py, 0, H - 1.001, out=py)
        x0 = np.floor(px).astype(np.int32); y0 = np.floor(py).astype(np.int32)
        x1 = np.minimum(x0 + 1, W - 1); y1 = np.minimum(y0 + 1, H - 1)
        fx = (px - x0)[:, None]; fy = (py - y0)[:, None]
        col = ((C[y0, x0] * (1 - fx) + C[y0, x1] * fx) * (1 - fy) + (C[y1, x0] * (1 - fx) + C[y1, x1] * fx) * fy)
        lv = ((Lv[y0, x0] * (1 - fx[:, 0]) + Lv[y0, x1] * fx[:, 0]) * (1 - fy[:, 0])
              + (Lv[y1, x0] * (1 - fx[:, 0]) + Lv[y1, x1] * fx[:, 0]) * fy[:, 0])
        hue = col / np.maximum(col.max(axis=1, keepdims=True), 1e-3)
        # 每粒独立亮度：底光 + 亮星三级
        b = rng.lognormal(np.log(0.20), 0.70, n).astype(np.float32)
        b = np.clip(b, 0.02, 1.5)
        r = rng.random(n).astype(np.float32)
        mid = r < 0.030
        hi = r < 0.0080
        sup = r < 0.0012
        b[mid] = rng.uniform(1.0, 1.8, int(mid.sum())).astype(np.float32)
        b[hi] = rng.uniform(1.8, 3.0, int(hi.sum())).astype(np.float32)
        b[sup] = rng.uniform(3.0, 5.2, int(sup.sum())).astype(np.float32)
        # 星色微抖
        tint = rng.random(n).astype(np.float32)
        blue = tint < 0.12
        warm = (tint >= 0.12) & (tint < 0.22)
        hue[:, 0] = np.where(blue, hue[:, 0] * 0.86, np.where(warm, hue[:, 0] * 1.08, hue[:, 0])).astype(np.float32)
        hue[:, 1] = np.where(blue, hue[:, 1] * 0.95, hue[:, 1]).astype(np.float32)
        hue[:, 2] = np.where(blue, hue[:, 2] * 1.10, np.where(warm, hue[:, 2] * 0.86, hue[:, 2])).astype(np.float32)
        B = (lv ** 0.90) * b * 0.85 * a.gain
        colout = np.clip(hue * B[:, None], 0, 1)
        size = rng.uniform(0.55, 1.15, n).astype(np.float32)
        size[mid] = rng.uniform(1.25, 1.85, int(mid.sum())).astype(np.float32)
        size[hi] = rng.uniform(1.85, 2.6, int(hi.sum())).astype(np.float32)
        size[sup] = rng.uniform(2.6, 3.8, int(sup.sum())).astype(np.float32)
        xw = (px / W - 0.5) * WX
        yw = (0.5 - py / H) * WY
        zw = rng.normal(0, 1, n).astype(np.float32) * 0.0008   # 深度几乎为 0（否则透视把粒子径向拉成放射条纹）
        arrs["pos"][i0:i0 + n] = np.stack([xw, yw, zw], 1).astype(np.float32)
        arrs["col"][i0:i0 + n] = (colout * 255).astype(np.uint8)
        arrs["size"][i0:i0 + n] = size
        i0 += n
        print("  sampled %d / %d  (%.1fs)" % (i0, N, time.time() - t0), flush=True)
    assert i0 == N

    OUT.mkdir(parents=True, exist_ok=True)
    outp = Path(a.out)
    with open(outp, "wb") as f:
        f.write(HDR); f.write(np.array([1, N, 0, 0, 0], np.uint32).tobytes())
        arrs["pos"].tofile(f); arrs["col"].tofile(f); arrs["size"].tofile(f)
    meta = {"shot": "gc_particles", "source": "PIA12348 — Great Observatories' Unique Views of the Milky Way / Galactic Center",
            "credit": "NASA/JPL-Caltech/ESA/CXC/STScI", "particles": int(N), "mode": "stars (not pixels)",
            "WX": WX, "WY": WY, "seed": a.seed, "gain": a.gain,
            "render": "dist 2.2, fov 24, yaw 0, pitch 0, 3200x1600"}
    (outp.parent / "gc_200m.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  → %s  %.1f MB  (%.1fs)" % (outp.name, outp.stat().st_size / 1048576, time.time() - t0))


if __name__ == "__main__":
    main()
