# -*- coding: utf-8 -*-
"""给蝴蝶 3D 成片叠一层科幻扫描 HUD（参考图那种：SCAN % + 部位坐标标签 + 十字准星）。

读 out/butterfly.mp4 → 逐帧 PIL 画 HUD → ffmpeg → out/butterfly3d.mp4 + gif + 静帧
"""
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
OUT = ROOT / "out"
SRC = OUT / "butterfly.mp4"
DST = OUT / "butterfly3d.mp4"
FR = OUT / "butterfly_hud_frames"

CY = (150, 232, 236)       # HUD 青
CY_DIM = (96, 170, 184)
AMB = (236, 196, 120)      # 少量琥珀色

try:
    F_CN = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
    F_CN_S = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 13)
    F_MONO = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 15)
    F_MONO_S = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 13)
    F_HEAD = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 22)
except Exception:
    F_CN = F_CN_S = F_MONO = F_MONO_S = F_HEAD = ImageFont.load_default()

# 参考图式标签：(名称, x, y, 准星位置)
# (名称, 基准 x, 基准 y, 准星位置) —— 扫描时坐标叠加跳动；LOCKED 后回到基准值
LABELS = [
    ("P2  前翅 R", 4.99, -0.84, (1545, 232)),
    ("P3  后翅 R", 4.99, -2.84, (1425, 742)),
    ("P6  后翅 L", -4.99, -2.84, (505, 742)),
    ("P5  头部", 0.00, 0.72, (930, 300)),
]
import math


def draw_frame(im, i, n):
    t = i / max(1, n - 1)
    d = ImageDraw.Draw(im, "RGBA")
    # 四角取景括号
    m = 34
    for (ax, ay, sx, sy) in [(m, m, 1, 1), (1920 - m, m, -1, 1), (m, 1080 - m, 1, -1), (1920 - m, 1080 - m, -1, -1)]:
        d.line([(ax, ay), (ax + 26 * sx, ay)], fill=CY + (150,), width=2)
        d.line([(ax, ay), (ax, ay + 26 * sy)], fill=CY + (150,), width=2)

    # 左上标题
    d.text((66, 48), "SPECIMEN_07  //  LEPIDOPTERA", font=F_HEAD, fill=CY + (230,))
    d.text((66, 80), "3D PARTICLE RECONSTRUCTION  ·  DEPTH FIELD  5.88M PTS", font=F_MONO_S, fill=CY_DIM + (210,))
    d.line([(66, 104), (430, 104)], fill=CY + (110,), width=1)

    # 右上 SCAN（0→100%，末尾停顿在 100）
    pct = int(round(min(1.0, t / 0.86) * 100))
    d.text((1920 - 66 - 150, 48), "SCAN", font=F_MONO_S, fill=CY_DIM + (220,))
    d.text((1920 - 66 - 88, 38), "%3d%%" % pct, font=F_HEAD, fill=CY + (240,))
    # 进度条
    bx0, bx1, by = 1920 - 66 - 230, 1920 - 66, 88
    d.line([(bx0, by), (bx1, by)], fill=CY_DIM + (120,), width=2)
    d.line([(bx0, by), (bx0 + int((bx1 - bx0) * pct / 100), by)], fill=CY + (230,), width=3)

    locked = pct >= 100
    # 扫描线（随进度从上往下，虚线 + 两端标签）
    if not locked:
        ys = 120 + int(830 * min(1.0, t / 0.86))
        for xx in range(120, 1800, 26):
            d.line([(xx, ys), (xx + 13, ys)], fill=CY + (46,), width=1)
        d.text((118, ys - 20), "SCAN LINE  y=%+.2f" % (0.83 - 1.66 * min(1.0, t / 0.86)), font=F_MONO_S, fill=CY_DIM + (150,))
    # SCANNING / LOCKED
    st = "LOCKED" if locked else "SCANNING..."
    stc = AMB if locked else CY_DIM
    d.text((1920 - 66 - 190, 94), st, font=F_MONO_S, fill=stc + (230 if locked else 190,))

    # 右侧标签列表 + 引线 + 准星（坐标随扫描跳动）
    ly = 140
    for idx, (name, bx, by, (cx, cy)) in enumerate(LABELS):
        if locked:
            xv, yv = bx, by
        else:
            xv = bx + 0.26 * math.sin(i * 0.61 + idx * 1.9) + 0.09 * math.sin(i * 1.73 + idx * 0.7)
            yv = by + 0.26 * math.cos(i * 0.47 + idx * 1.3) + 0.08 * math.sin(i * 1.21 + idx * 2.1)
        hc = (AMB if locked else CY)
        d.text((1920 - 66 - 190, ly), name, font=F_CN, fill=hc + (230,))
        d.text((1920 - 66 - 186, ly + 22), "x=%+.2f  y=%+.2f" % (xv, yv), font=F_MONO_S, fill=(hc if locked else CY_DIM) + (220,))
        # 引线：标签 ← 准星
        tx = 1920 - 66 - 198
        ty = ly + 16
        d.line([(cx, cy), (cx + 26, cy - 10), (tx - 18, ty), (tx, ty)], fill=CY + (120,), width=1)
        # 准星
        d.line([(cx - 9, cy), (cx + 9, cy)], fill=CY + (210,), width=1)
        d.line([(cx, cy - 9), (cx, cy + 9)], fill=CY + (210,), width=1)
        d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], outline=CY + (200,), width=1)
        ly += 74

    # 右侧竖线 + 刻度
    d.line([(1920 - 40, 130), (1920 - 40, 900)], fill=CY_DIM + (90,), width=1)
    for k in range(0, 13):
        yy = 150 + k * 60
        d.line([(1920 - 40, yy), (1920 - 28, yy)], fill=CY_DIM + (110,), width=1)
    # 左侧竖线 + 小字
    d.line([(54, 160), (54, 900)], fill=CY_DIM + (70,), width=1)
    for k in range(6):
        d.text((64, 870 - k * 22), "%03d" % (k * 37), font=F_MONO_S, fill=CY_DIM + (110,))

    # 左下状态
    d.text((66, 1010), "MODE: ORBIT + FLAP  ·  FLAP ±29° 2.2Hz  ·  TWINKLE 0.28", font=F_MONO_S, fill=CY_DIM + (190,))
    d.text((66, 1032), "PARTICLE FIELD  " + ("█" * (int(pct / 5))).ljust(20, "░"), font=F_MONO_S, fill=CY + (160,))
    # 底部中间刻度条
    for k in range(21):
        xx = 760 + k * 20
        hh = 6 if k % 5 else 11
        d.line([(xx, 1046), (xx, 1046 - hh)], fill=CY_DIM + (120,), width=1)
    return im


def main():
    if FR.exists():
        shutil.rmtree(FR)
    FR.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(SRC))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print("  源 %d 帧 %.1f fps" % (n, fps))
    i = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        im = Image.fromarray(rgb).convert("RGB")
        im = draw_frame(im, i, n)
        im.save(FR / ("f_%05d.png" % i))
        i += 1
    cap.release()
    print("  HUD 画了 %d 帧" % i)

    ff = shutil.which("ffmpeg")
    r = subprocess.run([ff, "-y", "-framerate", str(fps), "-i", str(FR / "f_%05d.png"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(DST)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-400:]); return 1
    print("  成片 %s (%.1f MB)" % (DST, DST.stat().st_size / 1048576))
    subprocess.run([ff, "-y", "-i", str(DST), "-vf",
                    "fps=12,scale=420:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
                    str(OUT / "butterfly3d_preview.gif")], capture_output=True)
    for frac, nm in [(0.12, "f1"), (0.5, "f2"), (0.95, "f3")]:
        idx = min(i - 1, int(round(frac * (i - 1))))
        Image.open(FR / ("f_%05d.png" % idx)).save(OUT / ("butterfly3d_%s.png" % nm))
    shutil.rmtree(FR, ignore_errors=True)
    print("  gif + 静帧 ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
