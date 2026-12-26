# -*- coding: utf-8 -*-
"""Q 版角色图 → 粒子像素点阵静帧（只出图，不生成视频）。

输入：C:\\Users\\ASUS\\Desktop\\sample_1_12.webp（1080×2376，灰底 Q 版喝奶茶少年）
处理：去灰底（按与角部底色的距离做 alpha）→ 裁到角色 bbox → 缩到 880px 高 → 放 1920×1080 中央
      → 每隔 2px 的网格放 1 颗粒子（1 粒 = 1 像素格）→ 再叠暖光晕/闪点/尘/bokeh
渲染：exposure 2.0（1 粒/像素要高的曝光）、bloom 0.02 → PNG

用法：
    python prep/gen_chibi.py --image C:\\Users\\ASUS\\Desktop\\sample_1_12.webp --out shots/chibi/chibi_px.bin
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
HDR_MAGIC = b"PTC1"
OUT_W, OUT_H = 1920, 1080
DIST, FOV = 3.6, 24.0
F = (OUT_H * 0.5) / np.tan(np.deg2rad(FOV * 0.5))
K = DIST / F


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
    ap.add_argument("--image", default=r"C:\Users\ASUS\Desktop\sample_1_12.webp")
    ap.add_argument("--out", default=r"D:\deepseek文件区\粒子涌现\shots\chibi\chibi_px.bin")
    ap.add_argument("--tag", default="chibi")
    ap.add_argument("--step", type=float, default=2.0)
    ap.add_argument("--char-h", type=int, default=880)
    ap.add_argument("--exposure", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=20261226)
    ap.add_argument("--glow", type=int, default=2500)
    ap.add_argument("--dust", type=int, default=2500)
    ap.add_argument("--bokeh", type=int, default=40)
    ap.add_argument("--sat", type=float, default=0.18)
    ap.add_argument("--save-comp", default=r"D:\deepseek文件区\粒子涌现\work\chibi_comp.png")
    ap.add_argument("--save-alpha", default="")
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    t0 = time.time()

    im = Image.open(a.image).convert("RGB")
    W0, H0 = im.size
    arr = np.asarray(im).astype(np.float32)
    bg = np.median(np.concatenate([arr[:40].reshape(-1, 3), arr[-40:].reshape(-1, 3)]), axis=0)
    d = np.abs(arr - bg).max(axis=2)
    alpha = np.clip((d - 10.0) / 22.0, 0.0, 1.0)          # 软抠图
    ys, xs = np.nonzero(alpha > 0.2)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    pad = 6
    x0 = max(0, x0 - pad); x1 = min(W0, x1 + pad); y0 = max(0, y0 - pad); y1 = min(H0, y1 + pad)
    print("  角色 bbox %dx%d @ (%d,%d)  底色 %s" % (x1 - x0, y1 - y0, x0, y0, bg.astype(int)))

    # 裁 + 缩放到目标高度
    sc = a.char_h / float(y1 - y0)
    cw, ch = int(round((x1 - x0) * sc)), a.char_h
    crop = im.crop((x0, y0, x1, y1)).resize((cw, ch), Image.LANCZOS)
    acrop = Image.fromarray((alpha[y0:y1, x0:x1] * 255).astype(np.uint8)).resize((cw, ch), Image.LANCZOS)
    ca = np.asarray(acrop).astype(np.float32) / 255.0
    cc = np.asarray(crop).astype(np.float32) / 255.0
    cx0 = (OUT_W - cw) // 2
    cy0 = (OUT_H - ch) // 2

    comp = np.zeros((OUT_H, OUT_W, 3), dtype=np.float32)
    alpha_full = np.zeros((OUT_H, OUT_W), dtype=np.float32)
    sub = cc * ca[:, :, None]                            # premultiplied over black
    comp[cy0:cy0 + ch, cx0:cx0 + cw] = sub
    alpha_full[cy0:cy0 + ch, cx0:cx0 + cw] = ca
    if a.save_comp:
        Image.fromarray(np.clip(comp * 255, 0, 255).astype(np.uint8)).save(a.save_comp)
        print("  合成底图 →", a.save_comp)

    # 网格：只取画面中 alpha>0.1 的格子（范围 = 角色 bbox 内）
    gxs = np.arange(a.step * 0.5, OUT_W, a.step, dtype=np.float32)
    gys = np.arange(a.step * 0.5, OUT_H, a.step, dtype=np.float32)
    gx, gy = np.meshgrid(gxs, gys)
    gx = gx.ravel(); gy = gy.ravel()
    ix = np.clip(gx.astype(np.int32), 0, OUT_W - 1); iy = np.clip(gy.astype(np.int32), 0, OUT_H - 1)
    keep = alpha_full[iy, ix] > 0.10
    gx, gy = gx[keep], gy[keep]
    ix, iy = ix[keep], iy[keep]
    rgb = comp[iy, ix]
    rgb = np.clip(rgb + (rgb - rgb.mean(axis=1, keepdims=True)) * a.sat, 0, 1)   # 淡彩略提饱和
    n_grid = gx.shape[0]
    print("  角色网格 %d 格（%.1fpx 间距，%.0f%% 覆盖）" % (n_grid, a.step, 100.0 * n_grid / ((cw // a.step) * (ch // a.step))))

    T = np.clip(np.power(np.clip(rgb, 0, 1), 2.2), 0.0, 0.995)
    b = -np.log(1.0 - T) / a.exposure
    colr = np.clip(b, 0, 1) * 255.0
    wx = ((gx - OUT_W * 0.5) * K).astype(np.float32)
    wy = ((OUT_H * 0.5 - gy) * K).astype(np.float32)
    wz = ((0.5 - rgb.mean(axis=1)) * 0.10).astype(np.float32)

    lum = 0.2126 * rgb[:, 0] + 0.7152 * rgb[:, 1] + 0.0722 * rgb[:, 2]

    # 闪点：亮格里抽 0.15%，叠 3 粒
    ns = max(300, int(n_grid * 0.0008))
    pw = np.power(np.clip(lum, 0, 1), 3.0).astype(np.float64); pw /= pw.sum()
    pick = rng.choice(n_grid, size=min(ns, n_grid), replace=False, p=pw)
    per = 3
    sp_pos = np.repeat(np.stack([wx[pick], wy[pick], wz[pick]], axis=1), per, axis=0)
    sp_col = np.repeat(np.clip(rgb[pick] * 1.1 + 0.35, 0, 1) * 255.0, per, axis=0)
    sp_sz = np.repeat(rng.uniform(1.5, 2.1, len(pick)).astype(np.float32), per)

    # 暖光晕：角色身后 / 四周（按 exposure 2.0 调暗）
    ng = a.glow
    gpx = cx0 + cw * 0.5 + rng.normal(0, cw * 0.46, ng * 2)
    gpy = cy0 + ch * 0.5 + rng.normal(0, ch * 0.46, ng * 2)
    okg = (gpx >= 0) & (gpx < OUT_W) & (gpy >= 0) & (gpy < OUT_H)     # 防裁剪堆到边 → 底边亮线
    gpx = gpx[okg][:ng]; gpy = gpy[okg][:ng]
    ng = len(gpx)
    gwx = ((gpx - OUT_W * 0.5) * K).astype(np.float32)
    gwy = ((OUT_H * 0.5 - gpy) * K).astype(np.float32)
    gp = np.stack([gwx, gwy, np.full(ng, -0.06, dtype=np.float32)], axis=1).astype(np.float32)
    gb = rng.uniform(0.005, 0.02, ng).astype(np.float32)
    gc = np.stack([gb * 1.0, gb * 0.82, gb * 0.62], axis=1) * 255.0
    gs = rng.uniform(3.0, 10.0, ng).astype(np.float32)

    # 尘 + bokeh
    nd = a.dust
    dp = np.stack([rng.uniform(-1.5, 1.5, nd), rng.uniform(-0.9, 0.9, nd), rng.uniform(-0.8, 0.1, nd)], axis=1).astype(np.float32)
    db = rng.uniform(0.001, 0.005, nd).astype(np.float32)
    dc = np.stack([db * 1.0, db * 0.86, db * 0.62], axis=1) * 255.0
    ds = rng.uniform(0.65, 1.5, nd).astype(np.float32)
    nb = a.bokeh
    bp = np.stack([rng.uniform(-1.3, 1.3, nb), rng.uniform(-0.8, 0.8, nb), rng.uniform(-0.7, -0.2, nb)], axis=1).astype(np.float32)
    bb = rng.uniform(0.002, 0.008, nb).astype(np.float32)
    bc = np.stack([bb * 1.0, bb * 0.82, bb * 0.5], axis=1) * 255.0
    bs = rng.uniform(6.0, 16.0, nb).astype(np.float32)

    pos = np.concatenate([np.stack([wx, wy, wz], axis=1), sp_pos, gp, dp, bp]).astype(np.float32)
    col = np.concatenate([colr, sp_col, gc, dc, bc]).astype(np.float32)
    size = np.concatenate([np.ones(n_grid, dtype=np.float32), sp_sz, gs, ds, bs]).astype(np.float32)
    N = int(pos.shape[0])
    meta = {"shot": a.tag, "particles": N, "seed": a.seed, "image": a.image, "mode": "pixel-grid",
            "step": a.step, "char": [cx0, cy0, cw, ch],
            "hint": {"dist": 3.6, "fov_y_deg": 24, "exposure": a.exposure, "bloom": 0.02}}
    write_ptc1(a.out, pos, col, size, meta)
    print("  总数 %d（格 %d + 闪点 %d + 光晕 %d + 尘 %d + bokeh %d）总耗时 %.1fs" % (N, n_grid, len(pick) * per, ng, nd, nb, time.time() - t0))


if __name__ == "__main__":
    main()
