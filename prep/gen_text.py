# -*- coding: utf-8 -*-
"""文字镜头（第 3 段）：把「粒子涌现 / PARTICLE EMERGENCE」渲染成粒子点云。

做法：PIL 把字画成灰度 mask → 按亮度采样粒子位置 → 像素坐标转世界坐标（与相机 dist=3.6 对齐）
      → 主体暖白/金渐变 + 光晕 + 闪点 + 背景星尘。
用法：
    python prep/gen_text.py --particles 15000000 --out shots/text/text_15m.bin
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
HDR_MAGIC = b"PTC1"
W, H = 1920, 1080
DIST = 3.6
FOV = 24.0
F = (H * 0.5) / np.tan(np.deg2rad(FOV * 0.5))     # 与渲染器一致
K = DIST / F                                       # 1 px 对应的世界长度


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
    (path.parent / "text_target.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  写出 %s：%.1f MB（%.1f s）" % (path, path.stat().st_size / 1048576, time.time() - t0))


def draw_mask():
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    f1 = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 330)
    f2 = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 52)
    line1 = "粒子涌现"
    bb = d.textbbox((0, 0), line1, font=f1)
    w1, h1 = bb[2] - bb[0], bb[3] - bb[1]
    x1 = (W - w1) // 2 - bb[0]
    y1 = 300 - bb[1]
    d.text((x1, y1), line1, font=f1, fill=255)
    line2 = "PARTICLE  EMERGENCE"
    bb2 = d.textbbox((0, 0), line2, font=f2)
    w2 = bb2[2] - bb2[0]
    x2 = (W - w2) // 2 - bb2[0]
    y2 = 760
    d.text((x2, y2), line2, font=f2, fill=210)
    # 一条细线
    d.line([(W // 2 - 240, 735), (W // 2 + 240, 735)], fill=150, width=3)
    m = np.asarray(img).astype(np.float32) / 255.0
    return m


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=15_000_000)
    ap.add_argument("--out", default=r"D:\deepseek文件区\粒子涌现\shots\text\text_15m.bin")
    ap.add_argument("--seed", type=int, default=20261222)
    args = ap.parse_args(argv)
    rng = np.random.default_rng(args.seed)
    N = args.particles
    t0 = time.time()
    mask = draw_mask()
    img = Image.fromarray((mask * 255).astype(np.uint8))
    halo = np.asarray(img.filter(ImageFilter.GaussianBlur(22))).astype(np.float32) / 255.0
    print("  mask 像素: 主体 %d, 光晕 %d" % (int((mask > 0.35).sum()), int((halo > 0.01).sum())))

    n_body = int(N * 0.84)
    n_halo = int(N * 0.10)
    n_sparkle = int(N * 0.025)
    n_bg = N - n_body - n_halo - n_sparkle

    pos = np.empty((N, 3), dtype=np.float32)
    col = np.empty((N, 3), dtype=np.uint8)
    size = np.empty(N, dtype=np.float32)
    i0 = 0

    def put(i_start, p, c, sz):
        n = p.shape[0]
        pos[i_start:i_start + n] = p
        col[i_start:i_start + n] = np.clip(c, 0, 255).astype(np.uint8)
        size[i_start:i_start + n] = sz

    def px_to_world(xs, ys, zjit=0.0):
        x = (xs - W * 0.5) * K
        y = (H * 0.5 - ys) * K
        z = zjit
        return np.stack([x, y, z], axis=1).astype(np.float32)

    # 从 mask 采样像素
    yy, xx = np.nonzero(mask > 0.30)
    prob = mask[yy, xx].astype(np.float64)
    prob /= prob.sum()
    idx = rng.choice(len(xx), size=n_body, replace=True, p=prob)
    xs = xx[idx].astype(np.float32) + rng.uniform(-0.5, 0.5, n_body).astype(np.float32)
    ys = yy[idx].astype(np.float32) + rng.uniform(-0.5, 0.5, n_body).astype(np.float32)
    zj = rng.normal(0, 0.012, n_body).astype(np.float32)
    p = px_to_world(xs, ys, zj)

    # 颜色：上暖白金 → 下偏金橙；随机加一点冷白
    ty = np.clip((ys - 330) / (800 - 330), 0, 1).astype(np.float32)
    pick = rng.random(n_body)
    cr = 1.0 + 0.0 * ty
    cg = 0.91 - 0.12 * ty
    cb = 0.74 - 0.28 * ty
    cool = pick < 0.12
    cr = np.where(cool, 0.78, cr); cg = np.where(cool, 0.90, cg); cb = np.where(cool, 1.0, cb)
    b = rng.uniform(0.06, 0.20, n_body).astype(np.float32)
    # 字形边缘稍暗（mask 值小的位置）
    b *= (0.6 + 0.4 * np.minimum(1.0, mask[yy[idx], xx[idx]] / 0.8))
    b *= np.where(ys > 700, 1.7, 1.0).astype(np.float32)   # 副标题更小 → 补亮一点\n    b *= np.where(ys > 700, 1.7, 1.0).astype(np.float32)   # 副标题更小 → 补亮一点
    sp = rng.random(n_body) < 0.004
    b = np.where(sp, rng.uniform(0.7, 1.0, n_body).astype(np.float32), b)
    c = np.stack([b * cr, b * cg, b * cb], axis=1) * 255.0
    sz = rng.uniform(0.55, 1.2, n_body).astype(np.float32)
    sz = np.where(sp, sz * 2.1, sz)
    put(i0, p, c, sz)
    i0 += n_body
    print("    主体 %.1fs" % (time.time() - t0))

    # 光晕：按 blur mask 采样，暗一点、大一点
    t0 = time.time()
    yy2, xx2 = np.nonzero(halo > 0.005)
    pr2 = halo[yy2, xx2].astype(np.float64)
    pr2 /= pr2.sum()
    idx2 = rng.choice(len(xx2), size=n_halo, replace=True, p=pr2)
    xs2 = xx2[idx2].astype(np.float32) + rng.uniform(-1, 1, n_halo).astype(np.float32)
    ys2 = yy2[idx2].astype(np.float32) + rng.uniform(-1, 1, n_halo).astype(np.float32)
    p = px_to_world(xs2, ys2, rng.normal(0, 0.03, n_halo).astype(np.float32))
    b = rng.uniform(0.015, 0.05, n_halo).astype(np.float32)
    c = np.stack([b * 1.0, b * 0.85, b * 0.6], axis=1) * 255.0
    put(i0, p, c, rng.uniform(1.6, 4.0, n_halo).astype(np.float32))
    i0 += n_halo
    print("    光晕 %.1fs" % (time.time() - t0))

    # 闪点：在字上随机点亮，叠 8 粒 → 亮星点
    t0 = time.time()
    per = 8
    nsp = n_sparkle // per
    idxs = rng.choice(len(xx), size=nsp, replace=True, p=prob)
    xs3 = xx[idxs].astype(np.float32) + rng.uniform(-0.5, 0.5, nsp).astype(np.float32)
    ys3 = yy[idxs].astype(np.float32) + rng.uniform(-0.5, 0.5, nsp).astype(np.float32)
    p3 = px_to_world(xs3, ys3, rng.normal(0, 0.01, nsp).astype(np.float32))
    p3 = np.repeat(p3, per, axis=0)
    c3 = np.tile(np.array([[255, 248, 230]], dtype=np.float32), (nsp * per, 1))
    sz3 = np.repeat(rng.uniform(1.8, 3.6, nsp).astype(np.float32), per)
    put(i0, p3, c3, sz3)
    i0 += nsp * per
    print("    闪点 %.1fs" % (time.time() - t0))

    # 背景星尘 + 大 bokeh
    t0 = time.time()
    nb = 160
    p = np.stack([rng.uniform(-1.35, 1.35, n_bg - nb), rng.uniform(-0.8, 0.8, n_bg - nb),
                  rng.uniform(-0.5, 0.5, n_bg - nb)], axis=1).astype(np.float32)
    b = rng.uniform(0.08, 0.45, n_bg - nb).astype(np.float32)
    pick = rng.random(n_bg - nb)
    c = np.stack([b * np.where(pick < 0.7, 0.76, 1.0), b * np.where(pick < 0.7, 0.86, 0.86),
                  b * np.where(pick < 0.7, 1.0, 0.62)], axis=1) * 255.0
    put(i0, p, c, rng.uniform(0.6, 1.4, n_bg - nb).astype(np.float32))
    i0 += n_bg - nb
    p = np.stack([rng.uniform(-1.3, 1.3, nb), rng.uniform(-0.8, 0.8, nb), rng.uniform(-0.6, -0.1, nb)], axis=1).astype(np.float32)
    bb = rng.uniform(0.1, 0.32, nb).astype(np.float32)
    c = np.stack([bb * 0.55, bb * 0.72, bb * 1.0], axis=1) * 255.0
    put(i0, p, c, rng.uniform(6.0, 16.0, nb).astype(np.float32))
    i0 += nb
    print("    背景 %.1fs" % (time.time() - t0))

    if i0 < N:
        put(i0, np.zeros((N - i0, 3), dtype=np.float32), np.zeros((N - i0, 3)), np.zeros(N - i0, dtype=np.float32))
    meta = {"shot": "text", "particles": N, "seed": args.seed, "text": "粒子涌现 / PARTICLE EMERGENCE",
            "groups": {"body": n_body, "halo": n_halo, "sparkle": nsp, "bg": n_bg},
            "hint": {"dist": 3.6, "fov_y_deg": 24, "exposure": 0.05, "bloom": 0.16,
                     "ambient": "0.004,0.008,0.016"}}
    write_ptc1(args.out, pos, col, size, meta)
    print("  总耗时 %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
