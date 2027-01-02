# -*- coding: utf-8 -*-
"""配色方案（palette）注册表 —— 采样模块按名字取用。

每个 palette = 基色 base / 高曲率+背侧点缀 accent / 尾段 tail / 眼睛 eye + 权重阈值
新增配色：在 PALETTES 里加一项即可（`python -m dragon sample --palette <name>`）。
"""
import numpy as np

PALETTES = {
    # 用户确认的「赤金鳞甲 / 朱红尾 / 青蓝须鳍 / 青白发光眼」
    "gold": dict(
        title="赤金 · 朱红尾 · 青蓝须鳍（默认）",
        base=(1.00, 0.60, 0.16), accent=(0.10, 0.72, 1.00), tail=(1.00, 0.18, 0.07), eye=(0.72, 0.97, 1.00),
        wr=(0.751, 0.214), wc=(0.022, 0.070), wc_up=(0.014, 0.060),
    ),
    # 参考图「青绿龙 + 电光青」的配色（身体青绿、须鳍电光青、尾深青蓝、眼青白）
    "teal": dict(
        title="青绿龙 · 电光青（参考图配色）",
        base=(0.16, 0.62, 0.52), accent=(0.32, 0.90, 1.00), tail=(0.06, 0.46, 0.66), eye=(0.80, 1.00, 1.00),
        wr=(0.751, 0.214), wc=(0.022, 0.070), wc_up=(0.014, 0.060),
    ),
    # 白蓝 · 冰龙：白蓝身 / 电光蓝须鳍 / 浅蓝尾 / 亮白眼（用户：「颜色不要金色，用白蓝色」）
    "whiteblue": dict(
        title="白蓝 · 冰龙（白蓝身 / 电光蓝 / 亮白眼）",
        base=(0.52, 0.73, 1.00), accent=(0.13, 0.40, 1.00), tail=(0.28, 0.52, 1.00), eye=(0.92, 0.99, 1.00),
        wr=(0.751, 0.214), wc=(0.022, 0.070), wc_up=(0.014, 0.060),
    ),
}


def get_palette(name="gold"):
    if name not in PALETTES:
        raise KeyError("unknown palette %r (have: %s)" % (name, ", ".join(PALETTES)))
    p = dict(PALETTES[name])
    for k in ("base", "accent", "tail", "eye"):
        p[k] = np.array(p[k], np.float32)
    return p
