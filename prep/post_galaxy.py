# -*- coding: utf-8 -*-
"""1 亿星海 · 大爆炸成片后期：② 色散 + 镜头光斑  ③ 加密 HUD（雷达 / 数据流 / 波形 / 时间码）。

读 out/galaxy100m.mp4（大爆炸序列裸片）→ 逐帧：
   1) 色散：R 通道放大 0.15%、B 通道缩小 0.15%（中心 (960,525)，越靠边彩边越明显）
   2) 镜头光斑：核心径向光晕 + 横向拉丝（anamorphic）+ 2 条斜向星芒 + 6 个对称 ghost 光斑
   3) HUD：原有 SCAN/标签/准星/扫描线 + 右下雷达（旋转扫描 + blip）+ 左侧数据流 + 底部波形 + 时间码 + 刻度
→ out/galaxy100m_final.mp4 + gif + 静帧
"""
import math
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
SRC = OUT / "galaxy100m.mp4"
DST = OUT / "galaxy100m_final.mp4"
FR = OUT / "galaxy_post_frames"

CY = (150, 232, 236)
CY_DIM = (96, 170, 184)
AMB = (255, 208, 130)

try:
    F_CN = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
    F_CN_S = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 13)
    F_MONO = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 14)
    F_MONO_S = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 12)
    F_HEAD = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 22)
except Exception:
    F_CN = F_CN_S = F_MONO = F_MONO_S = F_HEAD = ImageFont.load_default()

LABELS = [
    ("核心 CORE", 0.00, 0.00, (960, 500)),
    ("旋臂 ARM-1", 2.31, -1.20, (1452, 330)),
    ("旋臂 ARM-2", -2.33, -1.38, (430, 690)),
    ("外缘 HALO", 3.90, -2.10, (1730, 770)),
]
BLIPS = [(0.6, 0.50), (1.9, 0.78), (3.3, 0.32), (4.5, 0.66), (5.4, 0.42), (2.7, 0.9)]
PARTICLE_LABEL = "100,000,000"
TARGET_LABEL = "M-100"


def post_light(img, t):
    """img float32 HxWx3 0..1 → 色散 + 光斑。"""
    h, w, _ = img.shape
    cx, cy = 960.0, 525.0
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    # ---- 色散 ----
    e = 0.0016
    out = np.empty_like(img)
    for ch, sc in ((0, 1 + e), (1, 1.0), (2, 1 - e)):
        if sc == 1.0:
            out[..., ch] = img[..., ch]
        else:
            mx = (xs - cx) / sc + cx
            my = (ys - cy) / sc + cy
            out[..., ch] = cv2.remap(img[..., ch], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    img = out
    # ---- 光斑 ----
    dx = xs - cx
    dy = ys - cy
    r2 = dx * dx + dy * dy
    amp = 1.0 + 2.4 * math.exp(-t * 8.0)
    fl = np.zeros((h, w, 3), dtype=np.float32)
    g = (np.exp(-r2 / (2 * 80 ** 2)) * 0.11 + np.exp(-r2 / (2 * 260 ** 2)) * 0.05) * amp
    fl += g[..., None] * np.array([1.0, 0.82, 0.62], dtype=np.float32)
    st = np.exp(-(dy / 2.4) ** 2) * np.exp(-(np.abs(dx) / 340.0) ** 1.7) * 0.30 * amp
    fl += st[..., None] * np.array([0.62, 0.80, 1.0], dtype=np.float32)
    for ang, ln, a in [(math.radians(22), 310, 0.16), (math.radians(108), 190, 0.11)]:
        ca, sa = math.cos(ang), math.sin(ang)
        along = dx * ca + dy * sa
        perp = -dx * sa + dy * ca
        ray = np.exp(-(perp / 1.8) ** 2) * np.exp(-(np.abs(along) / ln) ** 1.5) * a * amp
        fl += ray[..., None] * np.array([1.0, 0.94, 0.84], dtype=np.float32)
    ga = math.radians(-22)
    gc, gs = math.cos(ga), math.sin(ga)
    ghosts = [(170, 16, (1.0, 0.72, 0.42), 0.10), (320, 26, (0.5, 0.85, 1.0), 0.075),
              (480, 14, (1.0, 0.55, 0.75), 0.07), (-140, 30, (0.55, 1.0, 0.85), 0.06),
              (-280, 46, (0.85, 0.65, 1.0), 0.055), (-420, 74, (0.55, 0.8, 1.0), 0.045)]
    for off, R, col, al in ghosts:
        gx = cx + gc * off
        gy = cy + gs * off
        rr = np.sqrt((xs - gx) ** 2 + (ys - gy) ** 2) / R
        ring = np.clip(1.0 - rr, 0, 1)
        ring = (ring * ring * (3 - 2 * ring)) ** 2
        fl += (ring * al * amp)[..., None] * np.array(col, dtype=np.float32)
    # ③ LOCKED 瞬间全屏闪白（t≈0.90）
    wf = 0.80 * math.exp(-((t - 0.90) / 0.013) ** 2)
    if wf > 0.005:
        fl = fl + wf
    return np.clip(img + fl, 0, 1)


def draw_hud(im, i, n):
    t = i / max(1, n - 1)
    W, H = im.size
    d = ImageDraw.Draw(im, "RGBA")
    m = 30
    for (ax, ay, sx, sy) in [(m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)]:
        d.line([(ax, ay), (ax + 26 * sx, ay)], fill=CY + (150,), width=2)
        d.line([(ax, ay), (ax, ay + 26 * sy)], fill=CY + (150,), width=2)

    d.text((62, 40), "SECTOR_07  //  SPIRAL GALAXY " + TARGET_LABEL, font=F_HEAD, fill=CY + (235,))
    d.text((62, 72), PARTICLE_LABEL + " PARTICLES · 3D VOLUME · CHARGE 0.4s · BANG 0.32 · SPIN 2.2 rad · ZOOM 3.40→2.40", font=F_MONO_S, fill=CY_DIM + (210,))
    d.line([(62, 96), (640, 96)], fill=CY + (110,), width=1)

    pct = int(round(min(1.0, t / 0.90) * 100))
    locked = pct >= 100
    d.text((W - 62 - 150, 44), "SCAN", font=F_MONO_S, fill=CY_DIM + (220,))
    d.text((W - 62 - 88, 34), "%3d%%" % pct, font=F_HEAD, fill=CY + (240,))
    bx0, bx1, by = W - 62 - 230, W - 62, 84
    d.line([(bx0, by), (bx1, by)], fill=CY_DIM + (120,), width=2)
    d.line([(bx0, by), (bx0 + int((bx1 - bx0) * pct / 100), by)], fill=CY + (230,), width=3)
    d.text((W - 62 - 190, 92), "LOCKED" if locked else "SCANNING...", font=F_MONO_S,
           fill=(AMB if locked else CY_DIM) + (230 if locked else 190,))

    # 扫描线
    if not locked:
        ys = 116 + int(830 * min(1.0, t / 0.90))
        for xx in range(110, 1810, 26):
            d.line([(xx, ys), (xx + 13, ys)], fill=CY + (40,), width=1)
        d.text((110, ys - 18), "SCAN LINE  y=%+.2f" % (0.83 - 1.66 * min(1.0, t / 0.90)), font=F_MONO_S, fill=CY_DIM + (150,))

    # 时间码 + REC
    tc = "T+%04.1fs" % (t * 4.0)
    d.text((W // 2 - 128, 42), tc, font=F_MONO, fill=CY + (220,))
    if i % 20 < 12:
        d.ellipse([W // 2 + 20, 46, W // 2 + 32, 58], fill=(255, 90, 90, 220))
    d.text((W // 2 + 40, 42), "REC", font=F_MONO, fill=(255, 150, 140, 220))

    # 左侧数据流（滚动十六进制）
    rs = np.random.RandomState(7)
    base = rs.randint(0, 1 << 24, 26)
    y0 = 138
    for k in range(14):
        v = int(base[k])
        v = (v * 1103515245 + i * 12345 + k * 97) & 0xFFFFFF
        fr = 0.35 + 0.65 * abs(math.sin(i * 0.07 + k * 1.3))
        d.text((62, y0 + k * 21), "%02d  %06X  %5.2f  %s" % (k, v, 0.2 + 0.8 * ((v % 997) / 997.0),
                                                             "■" * int(1 + 6 * fr)), font=F_MONO_S, fill=CY_DIM + (150,))
    d.text((62, y0 - 22), "DATA STREAM // 6.4 MB/s", font=F_MONO_S, fill=CY + (170,))

    # 右侧标签 + 引线 + 准星
    ly = 140
    for idx, (name, bx, by_, (cx, cy)) in enumerate(LABELS):
        if locked:
            xv, yv = bx, by_
        else:
            xv = bx + 0.26 * math.sin(i * 0.61 + idx * 1.9) + 0.09 * math.sin(i * 1.73 + idx * 0.7)
            yv = by_ + 0.26 * math.cos(i * 0.47 + idx * 1.3) + 0.08 * math.sin(i * 1.21 + idx * 2.1)
        hc = (AMB if locked else CY)
        d.text((W - 62 - 190, ly), name, font=F_CN, fill=hc + (235,))
        d.text((W - 62 - 186, ly + 21), "x=%+.2f  y=%+.2f" % (xv, yv), font=F_MONO_S, fill=(hc if locked else CY_DIM) + (220,))
        tx = W - 62 - 198
        ty = ly + 16
        d.line([(cx, cy), (cx + 26, cy - 10), (tx - 18, ty), (tx, ty)], fill=CY + (110,), width=1)
        d.line([(cx - 9, cy), (cx + 9, cy)], fill=CY + (190,), width=1)
        d.line([(cx, cy - 9), (cx, cy + 9)], fill=CY + (190,), width=1)
        d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], outline=CY + (180,), width=1)
        ly += 70

    # 右竖线 / 刻度
    d.line([(W - 38, 128), (W - 38, 880)], fill=CY_DIM + (90,), width=1)
    for k in range(13):
        yy = 150 + k * 60
        d.line([(W - 38, yy), (W - 26, yy)], fill=CY_DIM + (110,), width=1)

    # ---- 右下雷达 ----
    rx, ry, RR = 1772, 890, 62
    d.ellipse([rx - RR, ry - RR, rx + RR, ry + RR], outline=CY + (140,), width=1)
    d.ellipse([rx - RR * 2 // 3, ry - RR * 2 // 3, rx + RR * 2 // 3, ry + RR * 2 // 3], outline=CY_DIM + (110,), width=1)
    d.ellipse([rx - RR // 3, ry - RR // 3, rx + RR // 3, ry + RR // 3], outline=CY_DIM + (110,), width=1)
    d.line([(rx - RR, ry), (rx + RR, ry)], fill=CY_DIM + (90,), width=1)
    d.line([(rx, ry - RR), (rx, ry + RR)], fill=CY_DIM + (90,), width=1)
    ang = (t * 3.2 + 0.4) * 2 * math.pi
    for k in range(22):
        aa = ang - k * 0.045
        al = int(150 * (1 - k / 22.0))
        d.line([(rx, ry), (rx + math.cos(aa) * RR, ry + math.sin(aa) * RR)], fill=CY + (max(6, al // 4),), width=1)
    d.line([(rx, ry), (rx + math.cos(ang) * RR, ry + math.sin(ang) * RR)], fill=CY + (220,), width=2)
    for ba, br_ in BLIPS:
        # blip 相对扫描线角度做呼吸
        da = (ang - ba) % (2 * math.pi)
        al = 0.25 + 0.75 * max(0.0, 1 - da / 1.4)
        bxp = rx + math.cos(ba) * RR * br_
        byp = ry + math.sin(ba) * RR * br_
        d.ellipse([bxp - 3, byp - 3, bxp + 3, byp + 3], fill=AMB + (int(200 * al),))
    d.text((rx - RR, ry + RR + 8), "RADAR 360°  SWEEP", font=F_MONO_S, fill=CY_DIM + (190,))
    d.text((rx - RR, ry + RR + 23), "TGT LOCK: %s" % ("YES" if locked else "NO"), font=F_MONO_S,
           fill=(AMB if locked else CY_DIM) + (210,))

    # ---- 底部波形 ----
    wx0, wx1, wy0 = 760, 1150, 1040
    pts = []
    for k in range(0, 66):
        x = wx0 + (wx1 - wx0) * k / 65.0
        yy = wy0 + 8 * math.sin(k * 0.55 + i * 0.22) * math.exp(-abs(k - 33) / 26.0) + 2.5 * math.sin(k * 1.9 + i * 0.7)
        pts.append((x, yy))
    d.line(pts, fill=CY + (170,), width=1)
    d.text((wx0, wy0 - 22), "SIGNAL // 60Hz", font=F_MONO_S, fill=CY_DIM + (180,))
    d.line([(wx0, wy0 + 16), (wx1, wy0 + 16)], fill=CY_DIM + (110,), width=1)
    for k in range(21):
        xx = 760 + k * 20
        hh = 5 if k % 5 else 10
        d.line([(xx, 1060), (xx, 1060 - hh)], fill=CY_DIM + (110,), width=1)

    # 左下状态
    d.text((62, 1006), "MODE: CHARGE → BANG → SPIN + ZOOM · RING×3 · FLASH 2.5 · TWINKLE 0.30", font=F_MONO_S, fill=CY_DIM + (190,))
    d.text((62, 1030), "PARTICLE FIELD  " + ("█" * int(pct / 5)).ljust(20, "░"), font=F_MONO_S, fill=CY + (160,))
    if t >= 0.90:
        aa = min(1.0, (t - 0.90) / 0.02)
        d.text((W // 2 - 178, 146), "LOCK ACQUIRED // TARGET " + TARGET_LABEL, font=F_HEAD, fill=AMB + (int(245 * aa),))
        d.line([(W // 2 - 178, 178), (W // 2 + 178, 178)], fill=AMB + (int(180 * aa),), width=1)
        d.text((W // 2 - 100, 186), "SCAN COMPLETE · 100%", font=F_MONO_S, fill=CY + (int(210 * aa),))
    return im


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else SRC
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else DST
    prefix = sys.argv[3] if len(sys.argv) > 3 else "galaxy100m_final"
    global PARTICLE_LABEL, TARGET_LABEL
    if len(sys.argv) > 4: PARTICLE_LABEL = sys.argv[4]
    if len(sys.argv) > 5: TARGET_LABEL = sys.argv[5]
    fr = OUT / (prefix + "_frames")
    if fr.exists():
        shutil.rmtree(fr)
    fr.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print("  源 %d 帧 %.1f fps" % (n, fps))
    i = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        t = i / max(1, n - 1)
        img = post_light(rgb, t)
        im = Image.fromarray((img * 255).astype(np.uint8))
        im = draw_hud(im, i, n)
        im.save(fr / ("f_%05d.png" % i))
        if i % 20 == 0:
            print("  frame %d/%d" % (i, n), flush=True)
        i += 1
    cap.release()
    print("  后期 %d 帧" % i)
    ff = shutil.which("ffmpeg")
    r = subprocess.run([ff, "-y", "-framerate", str(fps), "-i", str(fr / "f_%05d.png"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(dst)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-300:]); return 1
    print("  成片 %s (%.1f MB)" % (dst, dst.stat().st_size / 1048576))
    subprocess.run([ff, "-y", "-i", str(dst), "-vf",
                    "fps=12,scale=420:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
                    str(OUT / (prefix + "_preview.gif"))], capture_output=True)
    for frac, nm in [(0.05, "f0"), (0.3, "f1"), (0.55, "f2"), (0.96, "f3")]:
        idx = min(i - 1, int(round(frac * (i - 1))))
        Image.open(fr / ("f_%05d.png" % idx)).save(OUT / ("%s_%s.png" % (prefix, nm)))
    shutil.rmtree(fr, ignore_errors=True)
    print("  gif + 静帧 ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
