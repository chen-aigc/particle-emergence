# -*- coding: utf-8 -*-
"""银河系中心（PIA12348）→ 5 亿粒子「静态」复刻（流式写入，低内存）
  · 与 gen_gc_particles.py 完全相同的采样/亮度/尺寸公式；chunk=20M → 前 2 亿粒与 200M 版逐粒一致（同 seed）
  · 流式写 PTC1：header + pos[f32,N,3] + col[u8,N,3] + size[f32,N]，分块 seek 写入（不整块占 9.5GB 内存）
  输出：shots/gc/gc_500m.bin（500,000,000 粒 ≈ 9.5 GB）
用法：python prep/gen_gc_particles_500m.py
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
WX = 1.80
WY = 0.90
BG_LEVEL, BG_RGB, LEVELS = 0.045, 0.030, 0.90


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=500_000_000)
    ap.add_argument("--out", default=str(OUT / "gc_500m.bin"))
    ap.add_argument("--chunk", type=int, default=20_000_000)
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
    print("  photo %dx%d  N=%d" % (W, H, N))

    OUT.mkdir(parents=True, exist_ok=True)
    outp = Path(a.out)
    off_pos = 24
    off_col = 24 + 12 * N
    off_size = 24 + 15 * N
    with open(outp, "wb") as f:
        f.write(HDR); f.write(np.array([1, N, 0, 0, 0], np.uint32).tobytes())
        i0 = 0
        while i0 < N:
            n = min(a.chunk, N - i0)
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
            b = rng.lognormal(np.log(0.20), 0.70, n).astype(np.float32)
            b = np.clip(b, 0.02, 1.5)
            r = rng.random(n).astype(np.float32)
            mid = r < 0.030
            hi = r < 0.0080
            sup = r < 0.0012
            b[mid] = rng.uniform(1.0, 1.8, int(mid.sum())).astype(np.float32)
            b[hi] = rng.uniform(1.8, 3.0, int(hi.sum())).astype(np.float32)
            b[sup] = rng.uniform(3.0, 5.2, int(sup.sum())).astype(np.float32)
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
            zw = rng.normal(0, 1, n).astype(np.float32) * 0.0008
            f.seek(off_pos + i0 * 12)
            np.stack([xw, yw, zw], 1).astype(np.float32).tofile(f)
            f.seek(off_col + i0 * 3)
            (colout * 255).astype(np.uint8).tofile(f)
            f.seek(off_size + i0 * 4)
            size.tofile(f)
            i0 += n
            if i0 % 100_000_000 == 0 or i0 == N:
                print("  sampled %d / %d  (%.1fs)" % (i0, N, time.time() - t0), flush=True)
    meta = {"shot": "gc_particles_500m", "source": "PIA12348 — Great Observatories' Unique Views of the Milky Way / Galactic Center",
            "credit": "NASA/JPL-Caltech/ESA/CXC/STScI", "particles": int(N), "mode": "stars (not pixels)",
            "WX": WX, "WY": WY, "seed": a.seed, "gain": a.gain, "chunk": a.chunk,
            "note": "streaming write; first 200M particles identical to gc_200m.bin (same seed/chunk)",
            "render": "4480x2240, dist 2.2, fov 24, yaw 0, pitch 0"}
    (outp.parent / (outp.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  → %s  %.1f MB  (%.1fs)" % (outp.name, outp.stat().st_size / 1048576, time.time() - t0))


if __name__ == "__main__":
    main()
