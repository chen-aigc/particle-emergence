# -*- coding: utf-8 -*-
"""图 → 粒子点云（人物 / 风景 两个镜头）：把视频里选的帧变成可渲染的 PTC1。

要点：
  · 底图 = 视频抽帧（裁掉上下黑边 + 底部字幕），**保留原片中央的「愛してる」**——
    去字试过 cv2.inpaint，抹痕太重；保留它，粒子化后就是画面的一部分（也贴合「爱」的主题）
  · 颜色按 sRGB→线性 反推：让「曝光+色调映射+gamma」后大致还原原图（曝光 0.05、约 5 粒/像素）
  · 亮度→深度：亮的云/天空放远一点，暗的剪影/人物放近一点 → 相机微转有视差
  · 2% 亮闪点（叠 6 粒）+ 背景尘埃 + 少量光晕点

用法：
    python prep/gen_from_image.py --image work/people_raw.png --particles 8000000 --out shots/people/people_8m.bin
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
DIST = 3.6
FOV = 24.0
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
    ap.add_argument("--image", required=True)
    ap.add_argument("--particles", type=int, default=8_000_000)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exposure", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=20261223)
    ap.add_argument("--tag", default="image")
    args = ap.parse_args(argv)
    rng = np.random.default_rng(args.seed)
    N = args.particles
    t0 = time.time()

    im = Image.open(args.image).convert("RGB")
    W, H = im.size
    a = np.asarray(im).astype(np.float32) / 255.0            # sRGB 0..1
    y_off = (OUT_H - H) // 2
    print("  底图 %dx%d → 贴在 1080p 的 y=%d" % (W, H, y_off))

    # 该区域亮度的分布（用于密度加权：暗处稀一点 → 有「粒子感」而不是纯照片）
    lum = 0.2126 * a[:, :, 0] + 0.7152 * a[:, :, 1] + 0.0722 * a[:, :, 2]
    # 采样概率：亮处多，暗处少（暗部只留少量点 → 剪影更“粒子”）
    prob = np.clip(lum, 0, 1) ** 0.65 + 0.08
    prob = (prob / prob.sum()).ravel()
    n_body = int(N * 0.90)
    n_spark = (int(N * 0.0015) // 6) * 6          # 闪点每 6 粒一簇，向下取整对齐
    n_dust = int(N * 0.04)
    n_bokeh = 220
    n_glow = N - n_body - n_spark - n_dust - n_bokeh

    pos = np.empty((N, 3), dtype=np.float32)
    col = np.empty((N, 3), dtype=np.uint8)
    size = np.empty(N, dtype=np.float32)
    i0 = 0

    def put(i_start, p, c, sz):
        n = p.shape[0]
        pos[i_start:i_start + n] = p
        col[i_start:i_start + n] = np.clip(c, 0, 255).astype(np.uint8)
        size[i_start:i_start + n] = sz

    def world_from_pixels(sx, sy):
        px = sx
        py = sy + y_off
        x = (px - OUT_W * 0.5) * K
        y = (OUT_H * 0.5 - py) * K
        return x.astype(np.float32), y.astype(np.float32)

    # ---------- ① 主体粒子：按亮度加权采样 ----------
    idx = rng.choice(W * H, size=n_body, replace=True, p=prob)
    sy = (idx // W).astype(np.float32) + rng.uniform(-0.5, 0.5, n_body).astype(np.float32)
    sx = (idx % W).astype(np.float32) + rng.uniform(-0.5, 0.5, n_body).astype(np.float32)
    ix = np.clip(sx.astype(np.int32), 0, W - 1)
    iy = np.clip(sy.astype(np.int32), 0, H - 1)
    rgb = a[iy, ix]                                        # 0..1 sRGB
    x, y = world_from_pixels(sx, sy)
    l = rgb.mean(axis=1)
    # 深度：亮=远，暗=近（+ 抖动）
    z = (0.5 - l) * 0.16 + rng.normal(0, 0.018, n_body).astype(np.float32)
    p = np.stack([x, y, z], axis=1).astype(np.float32)
    # 反推亮度：想让「曝光+tonemap+gamma」后的结果 ≈ 原图 sRGB
    #   目标线性显示 T = c^2.2；需要 sum*ex = -ln(1-T)；每粒亮度 b = -ln(1-T)/(count*ex)
    T = np.clip(np.power(rgb, 2.2), 0.0, 0.995)
    cnt = (n_body * prob[idx]).astype(np.float32)          # 这个像素平均分到几粒
    cnt = np.maximum(cnt, 0.35)
    bch = -np.log(1.0 - T) / (cnt[:, None] * args.exposure)
    c = np.clip(bch, 0.0, 1.0)
    # 轻微提高饱和度
    c = c + (c - c.mean(axis=1, keepdims=True)) * 0.15
    c = np.clip(c, 0, 1) * 255.0
    sz = 0.62 + 0.55 * l
    put(i0, p, c, sz.astype(np.float32))
    i0 += n_body
    print("    主体 %.1fs" % (time.time() - t0))

    # ---------- ② 亮闪点：从亮处挑，叠 6 粒 ----------
    t0 = time.time()
    per = 6
    ns = n_spark // per
    psp = (np.clip(lum, 0, 1) ** 3.0).ravel().astype(np.float64)
    psp /= psp.sum()
    idx2 = rng.choice(W * H, size=ns, replace=True, p=psp)
    sy2 = (idx2 // W).astype(np.float32) + rng.uniform(-0.5, 0.5, ns).astype(np.float32)
    sx2 = (idx2 % W).astype(np.float32) + rng.uniform(-0.5, 0.5, ns).astype(np.float32)
    ix2 = np.clip(sx2.astype(np.int32), 0, W - 1); iy2 = np.clip(sy2.astype(np.int32), 0, H - 1)
    rgb2 = a[iy2, ix2]
    l2 = np.power(rgb2, 2.2).mean(axis=1) ** (1 / 2.2)
    x2, y2 = world_from_pixels(sx2, sy2)
    z2 = (0.5 - l2) * 0.16
    p2 = np.stack([x2, y2, z2], axis=1).astype(np.float32)
    p2 = np.repeat(p2, per, axis=0)
    cc = np.clip(rgb2 * 1.15 + 0.25, 0, 1) * 255.0
    cc = np.repeat(cc, per, axis=0)
    sz2 = np.repeat(rng.uniform(1.8, 3.6, ns).astype(np.float32), per)
    put(i0, p2, cc, sz2)
    i0 += ns * per
    print("    闪点 %.1fs" % (time.time() - t0))

    # ---------- ③ 光晕（亮区外扩的柔光点） ----------
    t0 = time.time()
    ph = (np.clip(lum, 0, 1) ** 2.0).ravel().astype(np.float64); ph /= ph.sum()
    idx3 = rng.choice(W * H, size=n_glow, replace=True, p=ph)
    sy3 = (idx3 // W).astype(np.float32) + rng.normal(0, 14, n_glow).astype(np.float32)
    sx3 = (idx3 % W).astype(np.float32) + rng.normal(0, 14, n_glow).astype(np.float32)
    sx3 = np.clip(sx3, 0, W - 1); sy3 = np.clip(sy3, 0, H - 1)
    x3, y3 = world_from_pixels(sx3, sy3)
    p3 = np.stack([x3, y3, np.zeros(n_glow, dtype=np.float32)], axis=1).astype(np.float32)
    # 暖白光晕
    b3 = rng.uniform(0.015, 0.04, n_glow).astype(np.float32)
    c3 = np.stack([b3 * 1.0, b3 * 0.92, b3 * 0.78], axis=1) * 255.0
    put(i0, p3, c3, rng.uniform(2.5, 6.0, n_glow).astype(np.float32))
    i0 += n_glow
    print("    光晕 %.1fs" % (time.time() - t0))

    # ---------- ④ 背景尘埃 ----------
    t0 = time.time()
    p4 = np.stack([rng.uniform(-1.5, 1.5, n_dust), rng.uniform(-0.9, 0.9, n_dust),
                   rng.uniform(-0.9, -0.1, n_dust)], axis=1).astype(np.float32)
    b4 = rng.uniform(0.04, 0.18, n_dust).astype(np.float32)
    pick = rng.random(n_dust)
    c4 = np.stack([b4 * np.where(pick < 0.6, 0.8, 1.0), b4 * np.where(pick < 0.6, 0.88, 0.88),
                   b4 * np.where(pick < 0.6, 1.0, 0.7)], axis=1) * 255.0
    put(i0, p4, c4, rng.uniform(0.6, 1.5, n_dust).astype(np.float32))
    i0 += n_dust
    print("    尘埃 %.1fs" % (time.time() - t0))

    # ---------- ⑤ 大 bokeh ----------
    t0 = time.time()
    p5 = np.stack([rng.uniform(-1.3, 1.3, n_bokeh), rng.uniform(-0.8, 0.8, n_bokeh),
                   rng.uniform(-0.6, -0.15, n_bokeh)], axis=1).astype(np.float32)
    b5 = rng.uniform(0.04, 0.12, n_bokeh).astype(np.float32)
    c5 = np.stack([b5 * 0.62, b5 * 0.78, b5 * 1.0], axis=1) * 255.0
    put(i0, p5, c5, rng.uniform(6.0, 16.0, n_bokeh).astype(np.float32))
    i0 += n_bokeh
    print("    背景 %.1fs" % (time.time() - t0))

    assert i0 == N, (i0, N)
    meta = {"shot": args.tag, "particles": N, "seed": args.seed, "image": str(args.image),
            "groups": {"body": n_body, "sparkle": ns, "glow": n_glow, "dust": n_dust, "bokeh": n_bokeh},
            "hint": {"dist": 3.6, "fov_y_deg": 24, "exposure": args.exposure, "bloom": 0.12}}
    write_ptc1(args.out, pos, col, size, meta)
    print("  总耗时 %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
