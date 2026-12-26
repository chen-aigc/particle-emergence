# -*- coding: utf-8 -*-
"""管线素材 → 粒子镜头（人物 / 风景）：把「断剑月白」水墨分镜做成 16:9「墨色卷轴」粒子画。

构图：
    · 源图是 1080×1920 竖幅分镜（初始素材《断剑月白》第 01 集）
    · 背景：源图 cover 放大 → 高斯模糊 → 压暗 → 铺满 1920×1080（墨色雾）
    · 前景：源图缩放成 562×1000 的「卷轴」，居中（y=40），四边羽化，叠在雾上
    → 得到一张 1920×1080 的合成底图，再从它采 16M 粒子（颜色反推同 gen_from_image）

用法：
    python prep/gen_scroll.py --image "...shot_09.png" --particles 16000000 --out shots/people/people_scroll.bin --tag people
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


def alpha_at_xy(a_alpha, x, y):
    ix = np.clip(x.astype(np.int32), 0, OUT_W - 1)
    iy = np.clip(y.astype(np.int32), 0, OUT_H - 1)
    return a_alpha[iy, ix].astype(np.float32)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--particles", type=int, default=16_000_000)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exposure", type=float, default=0.25)
    ap.add_argument("--seed", type=int, default=20261224)
    ap.add_argument("--tag", default="scroll")
    ap.add_argument("--fg-h", type=int, default=1000)
    ap.add_argument("--fg-y", type=int, default=40)
    ap.add_argument("--save-comp", default="")
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    N = a.particles
    t0 = time.time()

    src = Image.open(a.image).convert("RGB")
    W0, H0 = src.size
    # ---- 背景：cover 放大 + 模糊 + 压暗 ----
    sc = max(OUT_W / W0, OUT_H / H0)
    bw, bh = int(round(W0 * sc)), int(round(H0 * sc))
    bg = src.resize((bw, bh), Image.LANCZOS)
    bx = (bw - OUT_W) // 2
    by = int((bh - OUT_H) * 0.42)                     # 偏上一点（保留天空/檐角）
    bg = bg.crop((bx, by, bx + OUT_W, by + OUT_H)).filter(ImageFilter.GaussianBlur(48))
    bga = np.asarray(bg).astype(np.float32) / 255.0 * 0.05
    bga *= np.array([0.66, 0.76, 0.95], dtype=np.float32)   # 偏冷墨蓝，压暗

    # ---- 前景：竖幅卷轴（缩放 + 羽化边 + 圆角）----
    fh = a.fg_h
    fw = int(round(W0 * fh / H0))
    fg = src.resize((fw, fh), Image.LANCZOS)
    fx = (OUT_W - fw) // 2
    fy = a.fg_y
    # alpha：矩形内 1，离边 26px 渐隐（圆角）
    mask = Image.new("L", (OUT_W, OUT_H), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([fx + 8, fy + 8, fx + fw - 8, fy + fh - 8], radius=28, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(16))
    m = np.asarray(mask).astype(np.float32) / 255.0

    comp = np.zeros((OUT_H, OUT_W, 3), dtype=np.float32)
    comp[:] = bga
    fga = np.asarray(fg).astype(np.float32) / 255.0
    comp[fy:fy + fh, fx:fx + fw] = fga * m[fy:fy + fh, fx:fx + fw, None] + \
        comp[fy:fy + fh, fx:fx + fw] * (1 - m[fy:fy + fh, fx:fx + fw, None])
    if a.save_comp:
        Image.fromarray(np.clip(comp * 255, 0, 255).astype(np.uint8)).save(a.save_comp)
        print("  合成底图 →", a.save_comp)
    print("  前景卷轴 %dx%d @ (%d,%d)  背景 %.0f%% 亮度" % (fw, fh, fx, fy, 40))

    lum = 0.2126 * comp[:, :, 0] + 0.7152 * comp[:, :, 1] + 0.0722 * comp[:, :, 2]
    base_prob = np.clip(lum, 0, 1) ** 0.62 + 0.06
    base_prob = base_prob / base_prob.sum()
    prob = base_prob.ravel()

    n_spark = (int(N * 0.0004) // 6) * 6
    n_dust = int(N * 0.035)
    n_bokeh = 200
    n_glow = int(N * 0.010)
    n_body = N - n_spark - n_dust - n_bokeh - n_glow

    pos = np.empty((N, 3), dtype=np.float32)
    col = np.empty((N, 3), dtype=np.uint8)
    size = np.empty(N, dtype=np.float32)
    i0 = 0

    def put(i_start, p, c, sz):
        n = p.shape[0]
        pos[i_start:i_start + n] = p
        col[i_start:i_start + n] = np.clip(c, 0, 255).astype(np.uint8)
        size[i_start:i_start + n] = sz

    def world(sx, sy):
        return ((sx - OUT_W * 0.5) * K).astype(np.float32), ((OUT_H * 0.5 - sy) * K).astype(np.float32)

    # ---------- ① 主体 ----------
    idx = rng.choice(OUT_W * OUT_H, size=n_body, replace=True, p=prob)
    sy = (idx // OUT_W).astype(np.float32) + rng.uniform(-0.5, 0.5, n_body).astype(np.float32)
    sx = (idx % OUT_W).astype(np.float32) + rng.uniform(-0.5, 0.5, n_body).astype(np.float32)
    ix = np.clip(sx.astype(np.int32), 0, OUT_W - 1)
    iy = np.clip(sy.astype(np.int32), 0, OUT_H - 1)
    rgb = comp[iy, ix]
    x, y = world(sx, sy)
    l = rgb.mean(axis=1)
    al = alpha_at_xy(m, sx, sy)
    z = (0.5 - l) * 0.14 - (1.0 - al) * 0.07 + rng.normal(0, 0.016, n_body).astype(np.float32)
    p = np.stack([x, y, z], axis=1).astype(np.float32)
    T = np.clip(np.power(rgb, 2.2), 0.0, 0.995)
    cnt = np.maximum((n_body * prob[idx]).astype(np.float32), 0.35)
    bch = -np.log(1.0 - T) / (cnt[:, None] * a.exposure)
    c = np.clip(bch, 0.0, 1.0)
    c = c + (c - c.mean(axis=1, keepdims=True)) * 0.12
    c = np.clip(c, 0, 1) * 255.0
    sz = 0.62 + 0.55 * l
    put(i0, p, c, sz.astype(np.float32))
    i0 += n_body
    print("    主体 %.1fs" % (time.time() - t0))

    # ---------- ② 闪点 ----------
    t0 = time.time()
    per = 6
    ns = n_spark // per
    psp = (np.clip(lum, 0, 1) ** 3.2).ravel().astype(np.float64)
    psp /= psp.sum()
    idx2 = rng.choice(OUT_W * OUT_H, size=ns, replace=True, p=psp)
    sy2 = (idx2 // OUT_W).astype(np.float32) + rng.uniform(-0.5, 0.5, ns).astype(np.float32)
    sx2 = (idx2 % OUT_W).astype(np.float32) + rng.uniform(-0.5, 0.5, ns).astype(np.float32)
    ix2 = np.clip(sx2.astype(np.int32), 0, OUT_W - 1); iy2 = np.clip(sy2.astype(np.int32), 0, OUT_H - 1)
    rgb2 = comp[iy2, ix2]
    l2 = np.power(rgb2, 2.2).mean(axis=1) ** (1 / 2.2)
    x2, y2 = world(sx2, sy2)
    p2 = np.stack([x2, y2, (0.5 - l2) * 0.14], axis=1).astype(np.float32)
    p2 = np.repeat(p2, per, axis=0)
    cc = np.clip(rgb2 * 1.1 + 0.3, 0, 1) * 255.0
    cc = np.repeat(cc, per, axis=0)
    sz2 = np.repeat(rng.uniform(1.7, 3.2, ns).astype(np.float32), per)
    put(i0, p2, cc, sz2)
    i0 += ns * per
    print("    闪点 %.1fs" % (time.time() - t0))

    # ---------- ③ 光晕（暖金，围着卷轴） ----------
    t0 = time.time()
    # 66% 落在卷轴四周，34% 从亮处散出
    n_g1 = int(n_glow * 0.66)
    n_g2 = n_glow - n_g1
    gx = rng.uniform(fx - 260, fx + fw + 260, n_g1).astype(np.float32)
    gy = rng.uniform(fy - 180, fy + fh + 120, n_g1).astype(np.float32)
    gx2 = fx + fw * 0.5 + rng.normal(0, fw * 0.32, n_g2).astype(np.float32)
    gy2 = fy + fh * 0.5 + rng.normal(0, fh * 0.36, n_g2).astype(np.float32)
    sx3 = np.clip(np.concatenate([gx, gx2]), 0, OUT_W - 1)
    sy3 = np.clip(np.concatenate([gy, gy2]), 0, OUT_H - 1)
    x3, y3 = world(sx3, sy3)
    p3 = np.stack([x3, y3, np.full(n_glow, -0.05, dtype=np.float32)], axis=1).astype(np.float32)
    b3 = rng.uniform(0.015, 0.05, n_glow).astype(np.float32)
    c3 = np.stack([b3 * 1.0, b3 * 0.86, b3 * 0.62], axis=1) * 255.0
    put(i0, p3, c3, rng.uniform(2.5, 7.0, n_glow).astype(np.float32))
    i0 += n_glow
    print("    光晕 %.1fs" % (time.time() - t0))

    # ---------- ④ 墨尘 / 星尘 ----------
    t0 = time.time()
    p4 = np.stack([rng.uniform(-1.5, 1.5, n_dust), rng.uniform(-0.9, 0.9, n_dust),
                   rng.uniform(-0.8, 0.1, n_dust)], axis=1).astype(np.float32)
    b4 = rng.uniform(0.05, 0.30, n_dust).astype(np.float32)
    pick = rng.random(n_dust)
    c4 = np.stack([b4 * np.where(pick < 0.55, 1.0, 0.8), b4 * np.where(pick < 0.55, 0.82, 0.88),
                   b4 * np.where(pick < 0.55, 0.55, 1.0)], axis=1) * 255.0
    put(i0, p4, c4, rng.uniform(0.65, 1.6, n_dust).astype(np.float32))
    i0 += n_dust
    print("    尘埃 %.1fs" % (time.time() - t0))

    # ---------- ⑤ 大 bokeh ----------
    t0 = time.time()
    p5 = np.stack([rng.uniform(-1.3, 1.3, n_bokeh), rng.uniform(-0.8, 0.8, n_bokeh),
                   rng.uniform(-0.7, -0.15, n_bokeh)], axis=1).astype(np.float32)
    b5 = rng.uniform(0.04, 0.12, n_bokeh).astype(np.float32)
    c5 = np.stack([b5 * 1.0, b5 * 0.82, b5 * 0.5], axis=1) * 255.0
    put(i0, p5, c5, rng.uniform(6.0, 18.0, n_bokeh).astype(np.float32))
    i0 += n_bokeh
    print("    背景 %.1fs" % (time.time() - t0))

    assert i0 == N, (i0, N)
    meta = {"shot": a.tag, "particles": N, "seed": a.seed, "image": str(a.image),
            "layout": "scroll-16x9", "fg": [fx, fy, fw, fh],
            "hint": {"dist": 3.6, "fov_y_deg": 24, "exposure": a.exposure, "bloom": 0.06}}
    write_ptc1(a.out, pos, col, size, meta)
    print("  总耗时 %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
