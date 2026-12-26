# -*- coding: utf-8 -*-
"""3D 粒子文字：把「粒子涌现 / PARTICLE EMERGENCE」做成有厚度的 3D 字块 → 相机左右环绕。

结构（每块字 = 前表面 + 后表面 + 侧壁）：
    · 前表面：mask 逐像素 1 粒（z = +T/2），暖白→金渐变
    · 后表面：逐像素 1 粒（z = -T/2，暗一点）
    · 侧壁：mask 边界像素沿 z 铺 26 层（T=0.13 world ≈ 84px），按法线打光（左上来光）
    · 副标题/细线：同样的结构但薄一点（T=0.06）
    · 加：闪点、暖光晕、尘、bokeh
亮度反推：b = -ln(1-c^2.2)/exposure（1 粒/像素 → exposure 2.0）

用法：
    python prep/gen_text3d.py --out shots/text3d/text3d.bin
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

sys.stdout.reconfigure(encoding="utf-8")
HDR_MAGIC = b"PTC1"
W, H = 1920, 1080
DIST, FOV = 3.6, 24.0
F = (H * 0.5) / np.tan(np.deg2rad(FOV * 0.5))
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


def draw_masks():
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    f1 = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 330)
    f2 = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 52)
    line1 = "粒子涌现"
    bb = d.textbbox((0, 0), line1, font=f1)
    x1 = (W - (bb[2] - bb[0])) // 2 - bb[0]
    y1 = 300 - bb[1]
    d.text((x1, y1), line1, font=f1, fill=255)
    m_main = np.asarray(img).astype(np.float32) / 255.0

    img2 = Image.new("L", (W, H), 0)
    d2 = ImageDraw.Draw(img2)
    line2 = "PARTICLE  EMERGENCE"
    bb2 = d2.textbbox((0, 0), line2, font=f2)
    x2 = (W - (bb2[2] - bb2[0])) // 2 - bb2[0]
    d2.text((x2, 760), line2, font=f2, fill=235)
    m_sub = np.asarray(img2).astype(np.float32) / 255.0

    img3 = Image.new("L", (W, H), 0)
    d3 = ImageDraw.Draw(img3)
    d3.line([(W // 2 - 240, 735), (W // 2 + 240, 735)], fill=220, width=4)
    m_line = np.asarray(img3).astype(np.float32) / 255.0
    return m_main, m_sub, m_line


def part_block(mask, thick, kind, rng, X, Y):
    """一块字：front + back + 侧壁 → (pos, rgb, size)。"""
    m = mask.astype(np.float32)
    binm = m > 0.45
    ys, xs = np.nonzero(binm)
    n = len(xs)
    px = xs.astype(np.float32) + 0.5
    py = ys.astype(np.float32) + 0.5
    wx = ((px - W * 0.5) * K).astype(np.float32)
    wy = ((H * 0.5 - py) * K).astype(np.float32)
    zf = thick * 0.5

    # 颜色：上暖白 → 下金（与 2D 文字镜头一致）
    ty = np.clip((py - 330.0) / 480.0, 0, 1).astype(np.float32)
    cr = np.ones(n, dtype=np.float32)
    cg = 0.96 - 0.14 * ty
    cb = 0.86 - 0.36 * ty
    if kind != "main":
        cr[:] = 1.0; cg[:] = 0.93; cb[:] = 0.80
    front_rgb = np.stack([cr, cg, cb], axis=1)

    # ---- 侧壁（边界像素 × z 层）----
    er = ndimage.binary_erosion(binm, iterations=2)
    bd = binm & ~er
    bys, bxs = np.nonzero(bd)
    bpx = bxs.astype(np.float32) + 0.5
    bpy = bys.astype(np.float32) + 0.5
    # 法线：mask 模糊后梯度（指向内部是正? 取反得到朝外）
    sm = ndimage.gaussian_filter(m, 2.0)
    gy, gx = np.gradient(sm)
    nx = -gx[bys, bxs]
    ny = -gy[bys, bxs]
    nn = np.sqrt(nx * nx + ny * ny) + 1e-6
    nx /= nn; ny /= nn
    # 光从左上打来（图像坐标 y 向下 → 光向量 (x=-0.35, y=-0.75)）
    ndl = np.clip(nx * (-0.35) + ny * (-0.75), 0, 1)
    shade_n = (0.42 + 0.58 * ndl).astype(np.float32)

    n_layers = max(6, int(round(thick / (3.2 * K))))     # 沿 z 每 ~3px 一层
    zs = np.linspace(-zf, zf, n_layers).astype(np.float32)
    nb = len(bxs)
    bp = np.repeat(np.stack([((bpx - W * 0.5) * K), ((H * 0.5 - bpy) * K)], axis=1), n_layers, axis=0)
    bz = np.tile(zs, nb)
    brgb = np.repeat(np.stack([0.96 * shade_n, 0.70 * shade_n, 0.36 * shade_n], axis=1), n_layers, axis=0)
    # 沿深度：前面亮、后面暗
    dsh = (0.55 + 0.45 * ((bz + zf) / thick)).astype(np.float32)
    brgb = brgb * dsh[:, None]
    bpos = np.stack([bp[:, 0], bp[:, 1], bz], axis=1).astype(np.float32)

    # ---- 前表面 / 后表面 ----
    fpos = np.stack([wx, wy, np.full(n, zf, dtype=np.float32)], axis=1)
    bpos_back = np.stack([wx, wy, np.full(n, -zf, dtype=np.float32)], axis=1)
    back_rgb = front_rgb * np.array([0.55, 0.50, 0.42], dtype=np.float32)

    pos = np.concatenate([fpos, bpos, bpos_back]).astype(np.float32)
    rgb = np.concatenate([front_rgb, brgb, back_rgb]).astype(np.float32)
    sz = np.concatenate([np.ones(n, dtype=np.float32) * 1.0,
                         np.ones(nb * n_layers, dtype=np.float32) * 1.0,
                         np.ones(n, dtype=np.float32) * 0.9]).astype(np.float32)
    return pos, rgb, sz, (wx, wy, zf), front_rgb


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=r"D:\deepseek文件区\粒子涌现\shots\text3d\text3d.bin")
    ap.add_argument("--exposure", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--save-comp", default="")
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    t0 = time.time()

    m_main, m_sub, m_line = draw_masks()
    blocks = []
    for mask, thick, kind in [(m_main, 0.13, "main"), (m_sub, 0.06, "sub"), (m_line, 0.05, "line")]:
        pos, rgb, sz, info, frgb = part_block(mask, thick, kind, rng, None, None)
        blocks.append((pos, rgb, sz, info, frgb, mask, thick))
        print("  %s: %d 粒（前/后/侧= %d/%d/%d）" % ((kind,) + (len(pos),) + (len(pos) // 1, 0, 0)))
        blocks[-1] = (pos, rgb, sz, info, frgb, mask, thick)

    pos = np.concatenate([b[0] for b in blocks]).astype(np.float32)
    rgb = np.concatenate([b[1] for b in blocks]).astype(np.float32)
    size = np.concatenate([b[2] for b in blocks]).astype(np.float32)
    print("  字块粒子合计 %d" % len(pos))

    # ---- 亮度反推（1 粒/像素，exposure 2.0）----
    T = np.clip(np.power(np.clip(rgb, 0, 1), 2.2), 0, 0.995)
    b = -np.log(1 - T) / a.exposure
    colv = np.clip(b, 0, 1) * 255.0

    # ---- 闪点：从前表面亮格里抽 ----
    info_main = blocks[0][3]
    wx, wy, zf = info_main
    lum = rgb[:len(wx)].mean(axis=1) if False else blocks[0][4].mean(axis=1)
    ns = 1400
    pw = np.power(np.clip(lum, 0, 1), 3.0).astype(np.float64); pw /= pw.sum()
    sel = rng.choice(len(wx), size=ns, replace=False, p=pw)
    per = 3
    sp_pos = np.repeat(np.stack([wx[sel], wy[sel], np.full(ns, zf + 0.002, dtype=np.float32)], axis=1), per, axis=0)
    sp_rgb = np.clip(np.stack([np.ones(ns), 0.95 * np.ones(ns), 0.82 * np.ones(ns)], axis=1), 0, 1)
    sp_col = np.repeat(sp_rgb * 255.0, per, axis=0)
    sp_sz = np.repeat(rng.uniform(1.5, 2.2, ns).astype(np.float32), per)

    # ---- 暖光晕（字后面）----
    ng = 3500
    yy, xx = np.nonzero(m_main > 0.1)
    idx = rng.choice(len(xx), size=ng, replace=True)
    gpx = xx[idx].astype(np.float32) + rng.normal(0, 26, ng).astype(np.float32)
    gpy = yy[idx].astype(np.float32) + rng.normal(0, 26, ng).astype(np.float32)
    gp = np.stack([(gpx - W * 0.5) * K, (H * 0.5 - gpy) * K, np.full(ng, -0.09, dtype=np.float32)], axis=1).astype(np.float32)
    gb = rng.uniform(0.005, 0.02, ng).astype(np.float32)
    gc = np.stack([gb * 1.0, gb * 0.82, gb * 0.55], axis=1) * 255.0
    gs = rng.uniform(3.0, 9.0, ng).astype(np.float32)

    # ---- 尘 / bokeh ----
    nd = 6000
    dp = np.stack([rng.uniform(-1.5, 1.5, nd), rng.uniform(-0.9, 0.9, nd), rng.uniform(-0.8, 0.1, nd)], axis=1).astype(np.float32)
    db = rng.uniform(0.0015, 0.008, nd).astype(np.float32)
    dc = np.stack([db * 1.0, db * 0.85, db * 0.62], axis=1) * 255.0
    ds = rng.uniform(0.65, 1.5, nd).astype(np.float32)
    nb = 50
    bp = np.stack([rng.uniform(-1.3, 1.3, nb), rng.uniform(-0.8, 0.8, nb), rng.uniform(-0.7, -0.2, nb)], axis=1).astype(np.float32)
    bb = rng.uniform(0.002, 0.007, nb).astype(np.float32)
    bc = np.stack([bb * 1.0, bb * 0.82, bb * 0.5], axis=1) * 255.0
    bs = rng.uniform(6.0, 16.0, nb).astype(np.float32)

    pos = np.concatenate([pos, sp_pos, gp, dp, bp]).astype(np.float32)
    col = np.concatenate([colv, sp_col, gc, dc, bc]).astype(np.float32)
    size = np.concatenate([size, sp_sz, gs, ds, bs]).astype(np.float32)
    N = int(len(pos))
    meta = {"shot": "text3d", "particles": N, "seed": a.seed, "mode": "3d-text",
            "thickness": {"main": 0.13, "sub": 0.06, "line": 0.05},
            "hint": {"dist": 3.9, "fov_y_deg": 24, "exposure": a.exposure, "bloom": 0.02}}
    write_ptc1(a.out, pos, col, size, meta)
    print("  合计 %d 粒（字块 %d + 闪点 %d + 光晕 %d + 尘 %d + bokeh %d） %.1fs"
          % (N, N - len(sp_pos) - ng - nd - nb, len(sp_pos), ng, nd, nb, time.time() - t0))


if __name__ == "__main__":
    main()
