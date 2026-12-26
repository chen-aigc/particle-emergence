# -*- coding: utf-8 -*-
"""把底图变成「粒子像素格」：每个像素(或每隔 step 像素)放 1 颗粒子 → 粒子即像素。

和现在随机采样版的区别：
    · 随机采样：每像素平均 8~10 粒、位置抖动 → 糊/闪粉感
    · 粒子像素：规则网格、1 粒/像素点 → 图清晰、有「点阵」质感（可 step=2 做 1px 点阵）

用法：
    python prep/gen_pixels.py --image "...shot_09.png" --step 2 --out shots/people/people_px.bin --tag people
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.stdout.reconfigure(encoding="utf-8")
HDR_MAGIC = b"PTC1"
OUT_W, OUT_H = 1920, 1080
DIST, FOV = 3.6, 24.0
F = (OUT_H * 0.5) / np.tan(np.deg2rad(FOV * 0.5))
K = DIST / F


def build_comp(src_path, fg_h=1000, fg_y=40):
    """同 gen_scroll 的构图：模糊压暗的墨雾背景 + 居中羽化卷轴。"""
    src = Image.open(src_path).convert("RGB")
    W0, H0 = src.size
    sc = max(OUT_W / W0, OUT_H / H0)
    bw, bh = int(round(W0 * sc)), int(round(H0 * sc))
    bg = src.resize((bw, bh), Image.LANCZOS)
    bx = (bw - OUT_W) // 2
    by = int((bh - OUT_H) * 0.42)
    bg = bg.crop((bx, by, bx + OUT_W, by + OUT_H)).filter(ImageFilter.GaussianBlur(48))
    bga = np.asarray(bg).astype(np.float32) / 255.0 * 0.05
    bga *= np.array([0.66, 0.76, 0.95], dtype=np.float32)

    fw = int(round(W0 * fg_h / H0))
    fg = src.resize((fw, fg_h), Image.LANCZOS)
    fx = (OUT_W - fw) // 2
    fy = fg_y
    mask = Image.new("L", (OUT_W, OUT_H), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([fx + 8, fy + 8, fx + fw - 8, fy + fg_h - 8], radius=28, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(16))
    m = np.asarray(mask).astype(np.float32) / 255.0
    comp = np.zeros((OUT_H, OUT_W, 3), dtype=np.float32)
    comp[:] = bga
    fga = np.asarray(fg).astype(np.float32) / 255.0
    comp[fy:fy + fg_h, fx:fx + fw] = fga * m[fy:fy + fg_h, fx:fx + fw, None] + \
        comp[fy:fy + fg_h, fx:fx + fw] * (1 - m[fy:fy + fg_h, fx:fx + fw, None])
    return comp, (fx, fy, fw, fg_h)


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
    (path.parent / (path.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  写出 %s：%.1f MB（%.1f s）" % (path, path.stat().st_size / 1048576, time.time() - t0))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="pixels")
    ap.add_argument("--step", type=float, default=2.0, help="网格间距（像素）：1=1920x1080 逐像素；2=960x540 点阵")
    ap.add_argument("--exposure", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=20261225)
    ap.add_argument("--sparkle", type=float, default=0.0008, help="亮闪点占格子的比例")
    ap.add_argument("--glow", type=int, default=-1, help="光晕粒子数（-1=格子数/20）")
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    t0 = time.time()
    comp, fg = build_comp(a.image)
    lum = 0.2126 * comp[:, :, 0] + 0.7152 * comp[:, :, 1] + 0.0722 * comp[:, :, 2]

    # ---- 网格 ----
    xs = np.arange(a.step * 0.5, OUT_W, a.step, dtype=np.float32)
    ys = np.arange(a.step * 0.5, OUT_H, a.step, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)
    gx = gx.ravel(); gy = gy.ravel()
    ix = np.clip(gx.astype(np.int32), 0, OUT_W - 1)
    iy = np.clip(gy.astype(np.int32), 0, OUT_H - 1)
    rgb = comp[iy, ix]
    n_grid = gx.shape[0]
    print("  网格 %.1fpx → %d 粒（%dx%d）" % (a.step, n_grid, len(xs), len(ys)))

    T = np.clip(np.power(rgb, 2.2), 0.0, 0.995)
    b = -np.log(1.0 - T) / a.exposure          # 1 粒/像素：sum*ex = b*ex = -ln(1-T)
    colr = np.clip(b, 0.0, 1.0) * 255.0
    wx = ((gx - OUT_W * 0.5) * K).astype(np.float32)
    wy = ((OUT_H * 0.5 - gy) * K).astype(np.float32)
    wz = ((0.5 - rgb.mean(axis=1)) * 0.12).astype(np.float32)

    # ---- 闪点：从亮格里抽少量，每处叠 4 粒、亮一点、大一点 ----
    ns = int(n_grid * a.sparkle)
    pw = np.power(np.clip(lum[iy, ix], 0, 1), 5.0).astype(np.float64)
    pw /= pw.sum()
    pick = rng.choice(n_grid, size=ns, replace=False, p=pw) if ns < n_grid else np.arange(n_grid)
    per = 4
    sp_pos = np.stack([wx[pick], wy[pick], wz[pick]], axis=1)
    sp_pos = np.repeat(sp_pos, per, axis=0)
    sp_col = np.clip(rgb[pick] * 1.15 + 0.35, 0, 1) * 255.0
    sp_col = np.repeat(sp_col, per, axis=0)
    sp_sz = np.repeat(rng.uniform(1.55, 2.3, ns).astype(np.float32), per)

    # ---- 光晕：亮格周围的大柔光（亮度要按 exposure 2.0 缩小） ----
    ng = (max(4000, n_grid // 20) if a.glow < 0 else a.glow)
    pg = np.power(np.clip(lum[iy, ix], 0, 1), 2.2).astype(np.float64); pg /= pg.sum()
    gsel = rng.choice(n_grid, size=ng, replace=True, p=pg)
    gp = np.stack([wx[gsel] + rng.normal(0, 0.018, ng), wy[gsel] + rng.normal(0, 0.018, ng),
                   np.full(ng, -0.04)], axis=1).astype(np.float32)
    gb = rng.uniform(0.004, 0.02, ng).astype(np.float32)
    gc = np.stack([gb * 1.0, gb * 0.88, gb * 0.66], axis=1) * 255.0
    gs = rng.uniform(2.0, 6.0, ng).astype(np.float32)

    # ---- 墨尘 ----
    nd = max(3000, n_grid // 30)
    dp = np.stack([rng.uniform(-1.5, 1.5, nd), rng.uniform(-0.9, 0.9, nd), rng.uniform(-0.8, 0.1, nd)], axis=1).astype(np.float32)
    db = rng.uniform(0.0015, 0.012, nd).astype(np.float32)
    dc = np.stack([db * 1.0, db * 0.85, db * 0.6], axis=1) * 255.0
    ds = rng.uniform(0.65, 1.5, nd).astype(np.float32)

    # ---- bokeh ----
    nb = 90
    bp = np.stack([rng.uniform(-1.3, 1.3, nb), rng.uniform(-0.8, 0.8, nb), rng.uniform(-0.7, -0.2, nb)], axis=1).astype(np.float32)
    bb = rng.uniform(0.002, 0.008, nb).astype(np.float32)
    bc = np.stack([bb * 1.0, bb * 0.82, bb * 0.5], axis=1) * 255.0
    bs = rng.uniform(6.0, 16.0, nb).astype(np.float32)

    pos = np.concatenate([np.stack([wx, wy, wz], axis=1), sp_pos, gp, dp, bp]).astype(np.float32)
    col = np.concatenate([colr, sp_col, gc, dc, bc]).astype(np.float32)
    size = np.concatenate([np.ones(n_grid, dtype=np.float32) * 1.0, sp_sz, gs, ds, bs]).astype(np.float32)
    N = pos.shape[0]
    meta = {"shot": a.tag, "particles": int(N), "seed": a.seed, "image": str(a.image),
            "mode": "pixel-grid", "step": a.step, "fg": list(fg),
            "hint": {"dist": 3.6, "fov_y_deg": 24, "exposure": a.exposure, "bloom": 0.03}}
    write_ptc1(a.out, pos, col, size, meta)
    print("  总数 %d（格 %d + 闪点 %d + 光晕 %d + 尘 %d + bokeh %d）总耗时 %.1fs"
          % (N, n_grid, ns * per, ng, nd, nb, time.time() - t0))


if __name__ == "__main__":
    main()
