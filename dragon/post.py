# -*- coding: utf-8 -*-
"""post —— 后期：grade（色阶/饱和/对比）+ 星空背景（可选）"""
import math

import numpy as np

GRADE = dict(lo=0.018, div=0.80, gam=0.92, sat=1.55, con=1.18)


def grade(a, lo=GRADE["lo"], div=GRADE["div"], gam=GRADE["gam"], sat=GRADE["sat"], con=GRADE["con"]):
    x = np.clip((a - lo) / div, 0, 1) ** gam
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    x = np.clip(lum + (x - lum) * sat, 0, 1)
    x = np.clip((x - 0.5) * con + 0.5, 0, 1)
    return np.clip(x, 0, 1)


def make_stars(W=1920, H=1080, seed=7, n=1600):
    """静态星空（蓝白/暖白/粉高斯星点）→ 屏幕混合用"""
    rng = np.random.default_rng(seed)
    img = np.zeros((H, W, 3), np.float32)
    xs = rng.uniform(0, W, n); ys = rng.uniform(0, H, n)
    b = 0.04 + 0.55 * rng.random(n) ** 5.0
    b[:40] = rng.uniform(0.45, 0.9, 40)
    cols = np.where(rng.random(n)[:, None] < 0.72, np.array([0.82, 0.90, 1.0], np.float32),
                    np.where(rng.random(n)[:, None] < 0.85, np.array([1.0, 0.93, 0.82], np.float32), np.array([1.0, 0.82, 0.90], np.float32))).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for i in range(n):
        sig = 0.55 + 1.2 * b[i] + (0.6 if b[i] > 0.45 else 0)
        rad = int(math.ceil(3.2 * sig)) + 1
        x0, x1 = max(0, int(xs[i]) - rad), min(W, int(xs[i]) + rad + 1)
        y0, y1 = max(0, int(ys[i]) - rad), min(H, int(ys[i]) + rad + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        g = np.exp(-(((xx[y0:y1, x0:x1] - xs[i]) ** 2 + (yy[y0:y1, x0:x1] - ys[i]) ** 2) / (2 * sig * sig))).astype(np.float32)
        img[y0:y1, x0:x1] += g[..., None] * (cols[i] * b[i] * 1.4)
    return np.clip(img, 0, 1)


def apply_post(arr, stars=None, do_grade=True):
    """arr: HxWx3 float 0..1（线性渲染输出）→ 调色 + 星空混合"""
    g = grade(arr) if do_grade else arr
    if stars is not None:
        g = 1.0 - (1.0 - g) * (1.0 - stars)
    return np.clip(g, 0, 1)
