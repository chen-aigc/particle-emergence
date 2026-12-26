# -*- coding: utf-8 -*-
"""AI 鲸鱼首帧 → 整幅粒子点云（鲸鱼 + 金色粒子带 + 星空都粒子化）。

和 gen_from_image.py（只按亮度采样、暗部几乎丢掉、后加尘埃）的区别：
  · 全画面采样：权重 = 0.22 + lum^0.7 —— 星云 / 星点 / 金色粒子带都保留，画面不缺角
  · 亮度反推同款：b = -ln(1 - rgb^2.2) / (cnt × exposure)，渲染 exposure 与 --exposure 一致即可大致还原原图
  · 高光：亮闪点（每簇 5 粒）+ 柔光晕；少量冷色星尘 + 暖金星尘呼应画面
具名：
    python prep/gen_whale_particles.py --image out/ai_ai1226165128ead_first.png \
        --particles 16000000 --out shots/whale_particle/whale_16m.bin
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
    ap.add_argument("--particles", type=int, default=16_000_000)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exposure", type=float, default=0.25, help="写进颜色的曝光基准；渲染时 --exposure 用同一个值")
    ap.add_argument("--seed", type=int, default=20261226)
    ap.add_argument("--tag", default="whale_particle")
    ap.add_argument("--saturation", type=float, default=1.0, help="1.0 = 完全按原图颜色，不额外提饱和")
    ap.add_argument("--sparkle", type=float, default=0.0015, help="亮闪点占比（每簇 5 粒）——多了会把鲸鱼打白")
    ap.add_argument("--glow", type=float, default=0.005, help="柔光晕占比（颜色取原图像素色，不加白）")
    ap.add_argument("--dust", type=float, default=0.004)
    args = ap.parse_args(argv)
    rng = np.random.default_rng(args.seed)
    N = args.particles
    t0 = time.time()

    im = Image.open(args.image).convert("RGB")
    if im.size != (OUT_W, OUT_H):
        im = im.resize((OUT_W, OUT_H), Image.LANCZOS)
    W, H = im.size
    a = np.asarray(im).astype(np.float32) / 255.0
    lum = 0.2126 * a[:, :, 0] + 0.7152 * a[:, :, 1] + 0.0722 * a[:, :, 2]

    # 全画面采样：暗部也有粒子（星云 / 星点 / 金色粒子带），亮部适度加权
    w = 0.22 + np.clip(lum, 0, 1) ** 0.7
    prob = (w / w.sum()).ravel()
    prob_img = prob.reshape(H, W)

    n_spark = (int(N * args.sparkle) // 5) * 5
    n_glow = int(N * args.glow)
    n_dust = int(N * args.dust)
    n_bokeh = 140
    n_body = N - n_spark - n_glow - n_dust - n_bokeh
    print("  粒子分配：主体 %d · 闪点 %d（%d 簇）· 光晕 %d · 星尘 %d · bokeh %d" % (
        n_body, n_spark, n_spark // 5, n_glow, n_dust, n_bokeh))

    pos = np.empty((N, 3), dtype=np.float32)
    col = np.empty((N, 3), dtype=np.uint8)
    size = np.empty(N, dtype=np.float32)
    i0 = 0

    def put(p, c, sz):
        nonlocal i0
        n = p.shape[0]
        pos[i0:i0 + n] = p
        col[i0:i0 + n] = np.clip(c, 0, 255).astype(np.uint8)
        size[i0:i0 + n] = sz
        i0 += n

    def to_world(sx, sy):
        return ((sx - OUT_W * 0.5) * K).astype(np.float32), ((OUT_H * 0.5 - sy) * K).astype(np.float32)

    # ---------- ① 主体：整幅画面按 (0.22 + lum^0.7) 采样 ----------
    t1 = time.time()
    idx = rng.choice(W * H, size=n_body, replace=True, p=prob)
    sy = (idx // W).astype(np.float32) + rng.uniform(-0.5, 0.5, n_body).astype(np.float32)
    sx = (idx % W).astype(np.float32) + rng.uniform(-0.5, 0.5, n_body).astype(np.float32)
    ix = np.clip(sx.astype(np.int32), 0, W - 1)
    iy = np.clip(sy.astype(np.int32), 0, H - 1)
    rgb = a[iy, ix]
    x, y = to_world(sx, sy)
    l = rgb.mean(axis=1)
    # 深度：亮=远、暗=近（相机微转有视差）
    z = (0.5 - l) * 0.16 + rng.normal(0, 0.015, n_body).astype(np.float32)
    # 亮度反推：显示目标 T = rgb^2.2 → 每粒亮度 b = -ln(1-T)/(cnt*exposure)
    T = np.clip(np.power(rgb, 2.2), 0.0, 0.995)
    cnt = np.maximum((n_body * prob[idx]).astype(np.float32), 0.4)
    b = -np.log(1.0 - T) / (cnt[:, None] * args.exposure)
    c = np.clip(b, 0.0, 1.0)
    c = c + (c - c.mean(axis=1, keepdims=True)) * (args.saturation - 1.0)   # 轻微提饱和
    c = np.clip(c, 0, 1) * 255.0
    put(np.stack([x, y, z], axis=1).astype(np.float32), c, (0.62 + 0.55 * l).astype(np.float32))
    print("    主体 %.1fs" % (time.time() - t1))

    # ---------- ② 亮闪点：高光 / 星点（每簇 5 粒叠亮） ----------
    t1 = time.time()
    per = 5
    ns = n_spark // per
    psp = np.clip(lum, 0, 1) ** 3.0
    psp = psp.ravel().astype(np.float64)
    psp /= psp.sum()
    idx2 = rng.choice(W * H, size=ns, replace=True, p=psp)
    sy2 = (idx2 // W).astype(np.float32) + rng.uniform(-0.5, 0.5, ns).astype(np.float32)
    sx2 = (idx2 % W).astype(np.float32) + rng.uniform(-0.5, 0.5, ns).astype(np.float32)
    ix2 = np.clip(sx2.astype(np.int32), 0, W - 1)
    iy2 = np.clip(sy2.astype(np.int32), 0, H - 1)
    rgb2 = a[iy2, ix2]
    l2 = np.power(rgb2, 2.2).mean(axis=1) ** (1 / 2.2)
    x2, y2 = to_world(sx2, sy2)
    z2 = (0.5 - l2) * 0.16
    p2 = np.repeat(np.stack([x2, y2, z2], axis=1).astype(np.float32), per, axis=0)
    # 颜色直接取原图像素色（只略微提亮，绝不加白/加暖 → 不会把鲸鱼打白）
    cc = np.clip(rgb2 * 1.05, 0, 1) * 255.0
    cc = np.repeat(cc, per, axis=0)
    sz2 = np.repeat(rng.uniform(1.4, 2.8, ns).astype(np.float32), per)
    put(p2, cc, sz2)
    print("    闪点 %.1fs" % (time.time() - t1))

    # ---------- ③ 光晕：亮区外扩的柔光（顺着画面色相，略偏冷/金） ----------
    t1 = time.time()
    ph = (np.clip(lum, 0, 1) ** 2.2).ravel().astype(np.float64)
    ph /= ph.sum()
    idx3 = rng.choice(W * H, size=n_glow, replace=True, p=ph)
    sy3 = (idx3 // W).astype(np.float32) + rng.normal(0, 12, n_glow).astype(np.float32)
    sx3 = (idx3 % W).astype(np.float32) + rng.normal(0, 12, n_glow).astype(np.float32)
    sx3 = np.clip(sx3, 0, W - 1)
    sy3 = np.clip(sy3, 0, H - 1)
    ix3 = np.clip(sx3.astype(np.int32), 0, W - 1)
    iy3 = np.clip(sy3.astype(np.int32), 0, H - 1)
    rgb3 = a[iy3, ix3]
    x3, y3 = to_world(sx3, sy3)
    p3 = np.stack([x3, y3, np.full(n_glow, -0.02, dtype=np.float32)], axis=1)
    gb = rng.uniform(0.025, 0.065, n_glow).astype(np.float32)
    # 光晕颜色也取原图色相（不加白），亮度低 → 只是一层很淡的柔光
    gc = np.clip(rgb3, 0, 1) * gb[:, None] * 255.0
    put(p3, gc, rng.uniform(2.2, 5.2, n_glow).astype(np.float32))
    print("    光晕 %.1fs" % (time.time() - t1))

    # ---------- ④ 星尘：冷蓝为主 + 少量暖金（呼应金色粒子带） ----------
    t1 = time.time()
    xd = rng.uniform(-1.55, 1.55, n_dust).astype(np.float32)
    yd = rng.uniform(-0.9, 0.9, n_dust).astype(np.float32)
    zd = rng.uniform(-0.9, -0.15, n_dust).astype(np.float32)
    bd = rng.uniform(0.02, 0.06, n_dust).astype(np.float32)
    warm = rng.random(n_dust) < 0.30
    cd = np.stack([bd * np.where(warm, 1.0, 0.70), bd * np.where(warm, 0.80, 0.82),
                   bd * np.where(warm, 0.45, 1.0)], axis=1) * 255.0
    put(np.stack([xd, yd, zd], axis=1).astype(np.float32), cd, rng.uniform(0.6, 1.4, n_dust).astype(np.float32))
    print("    星尘 %.1fs" % (time.time() - t1))

    # ---------- ⑤ 冷/暖 bokeh ----------
    xb = rng.uniform(-1.3, 1.3, n_bokeh).astype(np.float32)
    yb = rng.uniform(-0.8, 0.8, n_bokeh).astype(np.float32)
    zb = rng.uniform(-0.6, -0.2, n_bokeh).astype(np.float32)
    bb = rng.uniform(0.02, 0.05, n_bokeh).astype(np.float32)
    warmb = rng.random(n_bokeh) < 0.35
    cb = np.stack([bb * np.where(warmb, 1.0, 0.55), bb * np.where(warmb, 0.78, 0.72),
                   bb * np.where(warmb, 0.42, 1.0)], axis=1) * 255.0
    put(np.stack([xb, yb, zb], axis=1).astype(np.float32), cb, rng.uniform(6.0, 16.0, n_bokeh).astype(np.float32))

    assert i0 == N, (i0, N)
    meta = {"shot": args.tag, "particles": N, "seed": args.seed, "image": str(args.image),
            "groups": {"body": n_body, "sparkle": n_spark, "glow": n_glow, "dust": n_dust, "bokeh": n_bokeh},
            "hint": {"dist": DIST, "fov_y_deg": FOV, "exposure": args.exposure, "bloom": 0.08, "bloom_thresh": 0.7}}
    write_ptc1(args.out, pos, col, size, meta)
    print("  总耗时 %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
