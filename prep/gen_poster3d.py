# -*- coding: utf-8 -*-
"""海报 → 3D 粒子立牌（2.5D 深度视差）：
    MiDaS 深度图 → 每像素 z；海报做成 562×1000 羽化卷轴叠在深色雾底；
    1 粒/像素（step=1）+ 闪点 → 相机 ±16° 环绕时人物会从背景/文字里「浮」出来。

输入：work/poster.jpg（1080×1920）、work/poster_depth.npy（MiDaS 输出 1920×1080）
输出：shots/poster3d/poster3d.bin
"""
import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.stdout.reconfigure(encoding="utf-8")
HDR_MAGIC = b"PTC1"
W, H = 1920, 1080
DIST, FOV = 3.6, 24.0
F = (H * 0.5) / np.tan(np.deg2rad(FOV * 0.5))
K = DIST / F
ROOT = Path(r"D:\deepseek文件区\粒子涌现")


def write_ptc1(path, pos, col, size, meta):
    n = pos.shape[0]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(HDR_MAGIC)
        f.write(np.array([1, n, 0, 0, 0], dtype=np.uint32).tobytes())
        pos.astype(np.float32, copy=False).tofile(f)
        col.astype(np.uint8, copy=False).tofile(f)
        size.astype(np.float32, copy=False).tofile(f)
    meta = dict(meta)
    meta.update({"magic": "PTC1", "version": 1, "n": int(n), "file_bytes": path.stat().st_size})
    (path.parent / (path.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  写出 %s：%.1f MB" % (path, path.stat().st_size / 1048576))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default=str(ROOT / "work" / "poster.jpg"))
    ap.add_argument("--depth", default=str(ROOT / "work" / "poster_depth.npy"))
    ap.add_argument("--out", default=str(ROOT / "shots" / "poster3d" / "poster3d.bin"))
    ap.add_argument("--exposure", type=float, default=2.0)
    ap.add_argument("--depth-amp", type=float, default=0.42)
    ap.add_argument("--seed", type=int, default=20261229)
    ap.add_argument("--save-comp", default=str(ROOT / "work" / "poster3d_comp.png"))
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    t0 = time.time()

    src = Image.open(a.image).convert("RGB")
    W0, H0 = src.size
    dep = np.load(a.depth)                                  # (1920,1080) float
    dep = (dep - dep.min()) / (dep.max() - dep.min() + 1e-6)
    dep_img = Image.fromarray((dep * 255).astype(np.uint8)).resize((W0, H0), Image.BILINEAR)

    # ---- 背景：cover 模糊 + 压暗冷调 ----
    sc = max(W / W0, H / H0)
    bw, bh = int(round(W0 * sc)), int(round(H0 * sc))
    bg = src.resize((bw, bh), Image.LANCZOS)
    bx = (bw - W) // 2
    by = int((bh - H) * 0.45)
    bg = bg.crop((bx, by, bx + W, by + H)).filter(ImageFilter.GaussianBlur(46))
    bga = np.asarray(bg).astype(np.float32) / 255.0 * 0.10
    bga *= np.array([0.62, 0.60, 0.95], dtype=np.float32)

    # ---- 前景卷轴：海报缩到 562×1000，居中 ----
    fg_h = 1000
    fg_w = int(round(W0 * fg_h / H0))
    fg = src.resize((fg_w, fg_h), Image.LANCZOS)
    fgdep = np.asarray(dep_img.resize((fg_w, fg_h), Image.BILINEAR)).astype(np.float32) / 255.0
    fx = (W - fg_w) // 2
    fy = (H - fg_h) // 2
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([fx + 8, fy + 8, fx + fg_w - 8, fy + fg_h - 8], radius=26, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(14))
    m = np.asarray(mask).astype(np.float32) / 255.0

    fga = np.asarray(fg).astype(np.float32) / 255.0
    comp = bga.copy()
    comp[fy:fy + fg_h, fx:fx + fg_w] = fga * m[fy:fy + fg_h, fx:fx + fg_w, None] + \
        comp[fy:fy + fg_h, fx:fx + fg_w] * (1 - m[fy:fy + fg_h, fx:fx + fg_w, None])

    # ---- 深度 → z（世界）：海报内按 MiDaS；背景在最后 ----
    zfg = ((fgdep - 0.5) * a.depth_amp + 0.05).astype(np.float32)
    zfull = np.full((H, W), -0.22, dtype=np.float32)
    zfull[fy:fy + fg_h, fx:fx + fg_w] = zfg
    # 羽化边：从背景 z 过渡到前景 z
    mm = m[fy:fy + fg_h, fx:fx + fg_w]
    zfull[fy:fy + fg_h, fx:fx + fg_w] = zfg * mm + zfull[fy:fy + fg_h, fx:fx + fg_w] * (1 - mm)

    Image.fromarray(np.clip(comp * 255, 0, 255).astype(np.uint8)).save(a.save_comp)

    # ---- 逐像素 1 粒（step=1）----
    gx = np.arange(0.5, W, 1.0, dtype=np.float32)
    gy = np.arange(0.5, H, 1.0, dtype=np.float32)
    GX, GY = np.meshgrid(gx, gy)
    GX = GX.ravel(); GY = GY.ravel()
    ix = GX.astype(np.int32); iy = GY.astype(np.int32)
    rgb = comp[iy, ix]
    z = zfull[iy, ix] + rng.normal(0, 0.004, GX.shape[0]).astype(np.float32)

    T = np.clip(np.power(np.clip(rgb, 0, 1), 2.2), 0, 0.995)
    b = -np.log(1 - T) / a.exposure
    colv = np.clip(b, 0, 1) * 255.0
    wx = ((GX - W * 0.5) * K).astype(np.float32)
    wy = ((H * 0.5 - GY) * K).astype(np.float32)
    pos = np.stack([wx, wy, z], axis=1).astype(np.float32)
    size = np.ones(len(pos), dtype=np.float32)
    print("  网格 %d 粒" % len(pos))

    # ---- 闪点：亮处抽 2500 点 ×3 粒 ----
    lum = rgb.mean(axis=1)
    pw = np.power(np.clip(lum, 0, 1), 4.0).astype(np.float64); pw /= pw.sum()
    ns = 320
    sel = rng.choice(len(pos), size=ns, replace=False, p=pw)
    per = 2
    sp_pos = np.repeat(pos[sel], per, axis=0).copy()
    sp_pos[:, 2] += 0.012
    sp_col = np.tile(np.array([[240, 228, 205]], dtype=np.float32), (ns * per, 1))
    sp_sz = np.repeat(rng.uniform(1.15, 1.7, ns).astype(np.float32), per)

    # ---- 金粉/尘埃 ----（少量，别脏画面）
    nd = 3000
    dp = np.stack([rng.uniform(-1.5, 1.5, nd), rng.uniform(-0.9, 0.9, nd), rng.uniform(-0.8, 0.1, nd)], axis=1).astype(np.float32)
    db = rng.uniform(0.0015, 0.008, nd).astype(np.float32)
    dc = np.stack([db * 1.0, db * 0.82, db * 0.62], axis=1) * 255.0
    ds = rng.uniform(0.65, 1.5, nd).astype(np.float32)
    nb = 40
    bp = np.stack([rng.uniform(-1.3, 1.3, nb), rng.uniform(-0.8, 0.8, nb), rng.uniform(-0.7, -0.2, nb)], axis=1).astype(np.float32)
    bb = rng.uniform(0.002, 0.006, nb).astype(np.float32)
    bc = np.stack([bb * 1.0, bb * 0.78, bb * 0.78], axis=1) * 255.0
    bs = rng.uniform(6.0, 16.0, nb).astype(np.float32)

    pos = np.concatenate([pos, sp_pos, dp, bp]).astype(np.float32)
    col = np.concatenate([colv, sp_col, dc, bc]).astype(np.float32)
    size = np.concatenate([size, sp_sz, ds, bs]).astype(np.float32)
    N = len(pos)
    print("  合计 %d 粒（+闪点 %d +尘 %d +bokeh %d）" % (N, ns * per, nd, nb))
    meta = {"shot": "poster3d", "particles": int(N), "seed": a.seed, "mode": "2.5d-depth-poster",
            "source": "Honkai Star Rail 2nd anniv poster (user-supplied)",
            "hint": {"dist": 3.95, "fov_y_deg": 24, "exposure": a.exposure, "bloom": 0.02}}
    write_ptc1(a.out, pos, col, size, meta)
    print("  总耗时 %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
