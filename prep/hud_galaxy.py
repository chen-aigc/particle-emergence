# -*- coding: utf-8 -*-
"""给 1 亿星海成片叠 HUD（科幻扫描界面）：SECTOR_07 // SPIRAL GALAXY M-100。

读 out/galaxy100m.mp4 → 逐帧 PIL 画 → out/galaxy100m_hud.mp4 + gif + 静帧
"""
import math
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
OUT = ROOT / "out"
SRC = OUT / "galaxy100m.mp4"
DST = OUT / "galaxy100m_hud.mp4"
FR = OUT / "galaxy_hud_frames"

CY = (150, 232, 236)
CY_DIM = (96, 170, 184)
AMB = (255, 208, 130)

try:
    F_CN = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
    F_MONO = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 15)
    F_MONO_S = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 13)
    F_HEAD = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 22)
except Exception:
    F_CN = F_MONO = F_MONO_S = F_HEAD = ImageFont.load_default()

# (名称, 基准x, 基准y, 准星屏幕坐标)
LABELS = [
    ("核心 CORE", 0.00, 0.00, (960, 500)),
    ("旋臂 ARM-1", 2.31, -1.20, (1452, 330)),
    ("旋臂 ARM-2", -2.33, -1.38, (430, 690)),
    ("外缘 HALO", 3.90, -2.10, (1730, 770)),
]


def draw_frame(im, i, n):
    t = i / max(1, n - 1)
    d = ImageDraw.Draw(im, "RGBA")
    W, H = im.size
    m = 34
    for (ax, ay, sx, sy) in [(m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)]:
        d.line([(ax, ay), (ax + 26 * sx, ay)], fill=CY + (150,), width=2)
        d.line([(ax, ay), (ax, ay + 26 * sy)], fill=CY + (150,), width=2)

    d.text((66, 44), "SECTOR_07  //  SPIRAL GALAXY M-100", font=F_HEAD, fill=CY + (230,))
    d.text((66, 76), "100,000,000 PARTICLES  ·  3D VOLUME  ·  SPIN 2.2 rad  ·  ZOOM 2.90 → 2.40", font=F_MONO_S, fill=CY_DIM + (210,))
    d.line([(66, 100), (630, 100)], fill=CY + (110,), width=1)

    pct = int(round(min(1.0, t / 0.84) * 100))
    locked = pct >= 100
    d.text((W - 66 - 150, 48), "SCAN", font=F_MONO_S, fill=CY_DIM + (220,))
    d.text((W - 66 - 88, 38), "%3d%%" % pct, font=F_HEAD, fill=CY + (240,))
    bx0, bx1, by = W - 66 - 230, W - 66, 88
    d.line([(bx0, by), (bx1, by)], fill=CY_DIM + (120,), width=2)
    d.line([(bx0, by), (bx0 + int((bx1 - bx0) * pct / 100), by)], fill=CY + (230,), width=3)
    d.text((W - 66 - 190, 96), "LOCKED" if locked else "SCANNING...", font=F_MONO_S,
           fill=(AMB if locked else CY_DIM) + (230 if locked else 190,))

    # 扫描线
    if not locked:
        ys = 120 + int(820 * min(1.0, t / 0.84))
        for xx in range(120, 1800, 26):
            d.line([(xx, ys), (xx + 13, ys)], fill=CY + (42,), width=1)
        d.text((118, ys - 20), "SCAN LINE  y=%+.2f" % (0.83 - 1.66 * min(1.0, t / 0.84)), font=F_MONO_S, fill=CY_DIM + (150,))
    # 闪烁 REC
    if i % 20 < 12:
        d.ellipse([W // 2 - 165, 46, W // 2 - 153, 58], fill=(255, 90, 90, 220))
    d.text((W // 2 - 144, 43), "REC", font=F_MONO, fill=(255, 150, 140, 220))

    # 右侧标签 + 引线 + 准星
    ly = 150
    for idx, (name, bx, by_, (cx, cy)) in enumerate(LABELS):
        if locked:
            xv, yv = bx, by_
        else:
            xv = bx + 0.26 * math.sin(i * 0.61 + idx * 1.9) + 0.09 * math.sin(i * 1.73 + idx * 0.7)
            yv = by_ + 0.26 * math.cos(i * 0.47 + idx * 1.3) + 0.08 * math.sin(i * 1.21 + idx * 2.1)
        hc = (AMB if locked else CY)
        d.text((W - 66 - 190, ly), name, font=F_CN, fill=hc + (230,))
        d.text((W - 66 - 186, ly + 22), "x=%+.2f  y=%+.2f" % (xv, yv), font=F_MONO_S, fill=(hc if locked else CY_DIM) + (220,))
        tx = W - 66 - 198
        ty = ly + 16
        d.line([(cx, cy), (cx + 26, cy - 10), (tx - 18, ty), (tx, ty)], fill=CY + (110,), width=1)
        d.line([(cx - 9, cy), (cx + 9, cy)], fill=CY + (190,), width=1)
        d.line([(cx, cy - 9), (cx, cy + 9)], fill=CY + (190,), width=1)
        d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], outline=CY + (180,), width=1)
        ly += 74

    # 右竖线 + 刻度；左竖线
    d.line([(W - 40, 130), (W - 40, 900)], fill=CY_DIM + (90,), width=1)
    for k in range(13):
        yy = 150 + k * 60
        d.line([(W - 40, yy), (W - 28, yy)], fill=CY_DIM + (110,), width=1)
    d.line([(54, 160), (54, 900)], fill=CY_DIM + (70,), width=1)
    for k in range(6):
        d.text((64, 870 - k * 22), "%03d" % (k * 37), font=F_MONO_S, fill=CY_DIM + (110,))

    # 左下状态
    d.text((66, 1010), "MODE: SPIN + ZOOM  ·  SPIN 2.2 rad  ·  DIFF 0.50  ·  TWINKLE 0.30", font=F_MONO_S, fill=CY_DIM + (190,))
    d.text((66, 1032), "PARTICLE FIELD  " + ("█" * int(pct / 5)).ljust(20, "░"), font=F_MONO_S, fill=CY + (160,))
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
                    str(OUT / "galaxy100m_hud_preview.gif")], capture_output=True)
    for frac, nm in [(0.12, "f1"), (0.5, "f2"), (0.95, "f3")]:
        idx = min(i - 1, int(round(frac * (i - 1))))
        Image.open(FR / ("f_%05d.png" % idx)).save(OUT / ("galaxy100m_hud_%s.png" % nm))
    shutil.rmtree(FR, ignore_errors=True)
    print("  gif + 静帧 ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
