# -*- coding: utf-8 -*-
"""天文照片 → 粒子圆盘（参考 Hubble 的 NGC 1300 棒旋星系，NASA/ESA/Hubble Heritage Team）。

  图片 work/astrophoto/ngc1300.jpg（3840×2191，Hubble ACS）→ 去底/色阶 → 按亮度加权采样
  → 每粒：颜色=照片像素色、位置=盘面 (X,Z)+厚度 y（核球厚、旋臂薄）
  → 60,000,000 粒 → shots/galaxy_photo/ngc1300.bin
  渲染：相机略倾斜 + 自转（差速很小，保持照片结构）+ 粒子闪烁；"照片写实"路线。

用法：python prep/gen_galaxy_photo.py [--particles 60000000] [--gain 1.0]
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
PHOTO = ROOT / "work" / "astrophoto" / "ngc1300.jpg"
OUT = ROOT / "shots" / "galaxy_photo"
HDR = b"PTC1"
R_HALF = 0.72       # 世界半宽（x 方向）→ 直径 1.44 world，占画面 ~65%

BG_LEVEL = 0.050    # 照片黑位（sRGB 0..1，L 平均）
BG_RGB = 0.045
LEVELS = 0.85


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=60_000_000)
    ap.add_argument("--gain", type=float, default=1.0)
    ap.add_argument("--out", default=str(OUT / "ngc1300.bin"))
    ap.add_argument("--seed", type=int, default=20261220)
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    N = a.particles
    t0 = time.time()
    im = Image.open(PHOTO).convert("RGB")
    W, H = im.size
    A = np.asarray(im).astype(np.float32) / 255.0
    L = (0.2126 * A[..., 0] + 0.7152 * A[..., 1] + 0.0722 * A[..., 2]).astype(np.float32)
    Lv = np.clip((L - BG_LEVEL) / LEVELS, 0, 1)
    C = np.clip((A - BG_RGB) / LEVELS, 0, 1)
    C = np.clip(C ** 0.95, 0, 1)
    # 椭圆软窗：只取星系主体（照片里旋臂几乎到边，硬边会被看见）→ 边缘渐隐，自然收边
    CX, CY, EA, EB = 1900.0, 1050.0, 1900.0, 1120.0
    YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
    RHO = np.sqrt(((XX - CX) / EA) ** 2 + ((YY - CY) / EB) ** 2)
    WIN = np.clip((1.0 - RHO) / 0.14, 0, 1)
    WIN = WIN * WIN * (3 - 2 * WIN)
    mask = (Lv > 0.030) & (WIN > 0.01)
    ys, xs = np.where(mask)
    w = ((0.25 + Lv[ys, xs] ** 1.2) * WIN[ys, xs]).astype(np.float32)
    w = w / w.sum()
    print("  window: cx=%.0f cy=%.0f a=%.0f b=%.0f" % (CX, CY, EA, EB))
    print("  photo %dx%d  mask %.1f%%  mean w %.3f" % (W, H, mask.mean() * 100, float(w.mean())))
    # 采样像素
    sel = rng.choice(len(xs), size=N, p=w)
    px = xs[sel].astype(np.float32) + rng.uniform(-0.55, 0.55, N).astype(np.float32)
    py = ys[sel].astype(np.float32) + rng.uniform(-0.55, 0.55, N).astype(np.float32)
    np.clip(px, 0, W - 1.001, out=px); np.clip(py, 0, H - 1.001, out=py)
    x0 = np.floor(px).astype(np.int32); y0 = np.floor(py).astype(np.int32)
    fx = (px - x0)[:, None]; fy = (py - y0)[:, None]
    x1 = np.minimum(x0 + 1, W - 1); y1 = np.minimum(y0 + 1, H - 1)
    col = ((C[y0, x0] * (1 - fx) + C[y0, x1] * fx) * (1 - fy) + (C[y1, x0] * (1 - fx) + C[y1, x1] * fx) * fy)
    wpx = np.clip((1.0 - np.sqrt(((px - CX) / EA) ** 2 + ((py - CY) / EB) ** 2)) / 0.14, 0, 1)
    wpx = (wpx * wpx * (3 - 2 * wpx)).astype(np.float32)
    col = col * wpx[:, None]
    # 世界坐标：盘面 XZ；x 向右，z 向画面下（保持照片正向）
    xw = (px - CX) / EA * R_HALF
    zw = (py - CY) / EA * R_HALF
    r = np.sqrt(xw * xw + zw * zw)
    sig_y = (0.0025 + 0.013 * np.exp(-r / 0.28)).astype(np.float32)
    yw = rng.normal(0, 1, N).astype(np.float32) * sig_y
    # 颜色增强 + 沿照片亮度轻微提亮（粒子亮度=颜色）
    col = np.clip(col * a.gain, 0, 1)
    g = col.mean(axis=1, keepdims=True)
    col = np.clip(g + (col - g) * 1.12, 0, 1)
    size = rng.uniform(0.62, 1.25, N).astype(np.float32)
    sp = rng.random(N) < 0.012
    size[sp] = rng.uniform(1.7, 2.4, int(sp.sum())).astype(np.float32)
    col = np.clip(col * (1.0 + 0.10 * sp[:, None]), 0, 1)
    pos = np.stack([xw, yw, zw], axis=1).astype(np.float32)
    cols = (col * 255.0).astype(np.uint8)
    OUT.mkdir(parents=True, exist_ok=True)
    outp = Path(a.out)
    with open(outp, "wb") as f:
        f.write(HDR); f.write(np.array([1, N, 0, 0, 0], np.uint32).tobytes())
        pos.tofile(f); cols.tofile(f); size.tofile(f)
    meta = {"shot": "galaxy_photo", "source": "NGC 1300 — Hubble Space Telescope ACS (2005)",
            "credit": "NASA, ESA, and The Hubble Heritage Team (STScI/AURA)",
            "particles": int(N), "R_HALF": R_HALF, "thumbnail": "work/astrophoto/ngc1300.jpg",
            "seed": a.seed, "gain": a.gain}
    (outp.parent / "ngc1300.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  → %s  %.1f MB  (%.1fs)" % (outp.name, outp.stat().st_size / 1048576, time.time() - t0))


if __name__ == "__main__":
    main()
