# -*- coding: utf-8 -*-
"""写实后期：解析式尘埃带（反投影 → 银盘坐标 → 旋臂相位）+ 调色（levels / 饱和度 / 对比 / 冷暖平衡）。
读 out/milkyway_mini_raw.mp4 → 逐帧 → out/milkyway_mini.mp4 + gif + f1/f2/f3。

尘埃带几何（与 gen_milkyway_mini.py 一致）：
  θ_arm(rn) = off + 1.55·ln(rn/0.20) + spin·tA·ff(rn)   （自转后的臂位）
  dust = exp(−(wrap(θ − (θ_arm+0.048))/0.070)²) · env(rn) · settle(t)
反投影（相机 yaw/pitch/dist 线性）：
  u=(sx−960)/f, v=(sy−540)/f, f=540/tan12°
  A = distE − y0·sp − y0·cp²/sp ; depth = A/(1+v·cp/sp)
  z1=(y0·cp+v·depth)/sp ; x1=u·depth → 反 yaw → (x,z)

用法：python prep/post_milkyway.py
"""
import math
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
OUT = ROOT / "out"
SRC = OUT / "milkyway_mini_raw.mp4"
DST = OUT / "milkyway_mini.mp4"
FR = OUT / "_mw_post_frames"

W, H = 1920, 1080
F = (H * 0.5) / math.tan(math.radians(12.0))
# 与 render_milkyway.py 同步
DIST0, DIST1 = 2.80, 2.66
YAW0, YAW1 = -10.0, 8.0
PIT0, PIT1 = -35.0, -31.0
TY = 0.02
R_W = 0.68
ARM_K, R0 = 1.55, 0.20
OFFS = [0.0, math.pi / 2, math.pi, 3 * math.pi / 2]
SPIN, SPINDIFF = 1.7, 0.35
CHARGE, GATHER, DELAY_MAX = 0.10, 0.32, 0.28

ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
U = (xs - W / 2) / F
V = (ys - H / 2) / F


def grade(a, contrast=1.30, sat=1.55):
    x = np.clip((a - 0.012) / 0.88, 0, 1)
    x = np.clip(x, 0, 1) ** 0.92
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    x = np.clip(lum + (x - lum) * sat, 0, 1)
    x = np.clip((x - 0.5) * contrast + 0.5, 0, 1)
    x[..., 2] += 0.035 * (1 - lum[..., 0])
    x[..., 0] += 0.030 * lum[..., 0]
    return np.clip(x, 0, 1)


def dust_maps(t):
    tA = min(1.0, max(0.0, (t - CHARGE) / (1 - CHARGE)))
    yaw = math.radians(YAW0 + (YAW1 - YAW0) * t)
    pit = math.radians(PIT0 + (PIT1 - PIT0) * t)
    dist = DIST0 + (DIST1 - DIST0) * t
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pit), math.sin(pit)
    y0 = -TY
    A = dist - y0 * sp - y0 * cp * cp / sp
    depth = A / (1.0 + V * cp / sp)
    z1 = (y0 * cp + V * depth) / sp
    x1 = U * depth
    x = x1 * cy - z1 * sy
    z = x1 * sy + z1 * cy
    rn = np.sqrt(x * x + z * z) / R_W
    th = np.arctan2(z, x)
    rf = rn * R_W
    ff = np.maximum(1.0 + SPINDIFF * (1.0 - rf / 1.15), 0.25)
    rns = np.maximum(rn, 1e-3)
    lane = np.zeros_like(rn)
    for off in OFFS:
        th_arm = off + ARM_K * np.log(rns / R0) + SPIN * tA * ff
        d = (th - (th_arm + 0.048) + math.pi) % (2 * math.pi) - math.pi
        lane = np.maximum(lane, np.exp(-(d / 0.070) ** 2))
    env = np.clip((rn - 0.30) / 0.16, 0, 1) * np.clip((1.0 - rn) / 0.10, 0, 1)
    settle = np.clip((tA - 0.42) / 0.18, 0, 1)
    lane *= env * settle
    # 臂间淡淡的尘
    inter = 0.5 - 0.5 * np.cos(4 * (th - ARM_K * np.log(rns / R0) - SPIN * tA * ff) + 0.0)
    inter = np.clip(inter - 0.3, 0, 1) * env * settle * np.clip((rn - 0.2) / 0.2, 0, 1)
    return lane, inter


def main():
    if FR.exists():
        shutil.rmtree(FR)
    FR.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(SRC))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print("  src %d 帧" % n)
    i = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        t = i / max(1, n - 1)
        a = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        lane, inter = dust_maps(t)
        dark = 1.0 - 0.42 * lane - 0.10 * inter
        x2 = a * dark[..., None]
        x2 = x2 * (1 - 0.28 * lane[..., None]) + lane[..., None] * np.array([0.42, 0.26, 0.16], np.float32) * 0.16
        x2 = np.clip(x2, 0, 1)
        g = grade(x2, 1.30, 1.55)
        Image.fromarray((g * 255).astype(np.uint8)).save(FR / ("f_%05d.png" % i))
        if i % 20 == 0:
            print("  frame %d/%d" % (i, n), flush=True)
        i += 1
    cap.release()
    ff = shutil.which("ffmpeg") or "ffmpeg"
    r = subprocess.run([ff, "-y", "-framerate", str(fps), "-i", str(FR / "f_%05d.png"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(DST)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-400:]); return 1
    print("  → %s  %.1f MB" % (DST.name, DST.stat().st_size / 1048576))
    subprocess.run([ff, "-y", "-i", str(DST), "-vf",
                    "fps=12,scale=420:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
                    str(OUT / "milkyway_mini_preview.gif")], capture_output=True)
    for frac, nm in [(0.30, "f1"), (0.55, "f2"), (0.95, "f3")]:
        idx = min(i - 1, int(round(frac * (i - 1))))
        Image.open(FR / ("f_%05d.png" % idx)).save(OUT / ("milkyway_mini_%s.png" % nm))
    shutil.rmtree(FR, ignore_errors=True)
    print("  gif + stills ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
