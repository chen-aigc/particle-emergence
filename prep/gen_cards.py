# -*- coding: utf-8 -*-
"""片头 / 片尾卡（模块化片头片尾，可与其他镜头一起被 assemble_film.py 拼接）。

生成：
    out/card_title.mp4   2.0s  1920x1080 30fps  「粒子涌现 / PARTICLE EMERGENCE」
    out/card_end.mp4     2.5s  1920x1080 30fps  「完 / END OF TRANSMISSION」+ 数据

用法：python prep/gen_cards.py
"""
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
TMP = OUT / "_cards_tmp"

CY = (150, 232, 236)
AMB = (255, 208, 130)
WHITE = (236, 244, 248)


def font(name, size):
    for p in (rf"C:\Windows\Fonts\{name}", r"C:\Windows\Fonts\msyh.ttc"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


F_CN_BIG = font("msyhbd.ttc", 168)
F_CN_MID = font("msyhbd.ttc", 96)
F_CN = font("msyh.ttc", 26)
F_MONO = font("consola.ttf", 38)
F_MONO_M = font("consola.ttf", 22)
F_MONO_S = font("consola.ttf", 16)


def spaced(d, x, y, text, fnt, fill, gap=8, anchor="la"):
    """逐字画（字间距），返回总宽。anchor: la=左对齐, ma=居中。"""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + gap * max(0, len(text) - 1)
    if anchor == "ma":
        x -= total / 2
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w + gap
    return total


def make_bg(W, H, seed=7):
    """黑底 + 中央冷光 + 星点。"""
    rg = np.random.RandomState(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt((xx - W / 2) ** 2 + (yy - H / 2) ** 2)
    base = np.zeros((H, W, 3), dtype=np.float32)
    base[..., 0] = 3 + 16 * np.exp(-r / 330)
    base[..., 1] = 5 + 20 * np.exp(-r / 330)
    base[..., 2] = 10 + 30 * np.exp(-r / 330)
    stars = []
    for _ in range(520):
        sx = rg.uniform(0, W)
        sy = rg.uniform(0, H)
        b = rg.uniform(0.15, 1.0) ** 2.2
        col = rg.choice([0, 1, 2, 3], p=[0.5, 0.2, 0.2, 0.1])
        tint = [(0.85, 0.93, 1.0), (1.0, 0.95, 0.86), (0.68, 0.9, 1.0), (1.0, 0.78, 0.86)][col]
        ph = rg.uniform(0, 6.28)
        sp = rg.uniform(0.6, 2.2)
        stars.append((sx, sy, b, tint, ph, sp))
    return base, stars


def draw_stars(base, stars, t):
    H, W, _ = base.shape
    img = base.copy()
    for sx, sy, b, tint, ph, sp in stars:
        tw = 0.55 + 0.45 * math.sin(2 * math.pi * (sp * t) + ph)
        x = int(sx - t * 10) % W
        y = int(sy - t * 4) % H
        v = b * (0.35 + 0.65 * tw)
        for dy, dx, w in [(0, 0, 1.0), (1, 0, 0.35), (0, 1, 0.35), (-1, 0, 0.3), (0, -1, 0.3)]:
            xx = x + dx
            yy = y + dy
            if 0 <= xx < W and 0 <= yy < H:
                img[yy, xx] += np.array(tint, dtype=np.float32) * v * 150 * w
    return img


def brackets(d, W, H, a=150, m=34):
    for ax, ay, sx, sy in [(m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)]:
        d.line([(ax, ay), (ax + 26 * sx, ay)], fill=CY + (a,), width=2)
        d.line([(ax, ay), (ax, ay + 26 * sy)], fill=CY + (a,), width=2)


def glow_text(base, text, fnt, xy, fill, blur=18, gain=0.85):
    """把文字 + 辉光叠到 float RGB 图上。"""
    H, W, _ = base.shape
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text(xy, text, font=fnt, fill=fill + (255,))
    g = layer.filter(ImageFilter.GaussianBlur(blur))
    ga = np.asarray(g, dtype=np.float32) / 255.0
    base += ga[..., :3] * ga[..., 3:4] * 255.0 * gain
    la = np.asarray(layer, dtype=np.float32) / 255.0
    base = base * (1 - la[..., 3:4]) + la[..., :3] * 255.0 * la[..., 3:4]
    return base


def write_frames(name, frames, fps=30):
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True, exist_ok=True)
    for i, im in enumerate(frames):
        im.save(TMP / ("f_%04d.png" % i))
    ff = shutil.which("ffmpeg")
    outp = OUT / (name + ".mp4")
    r = subprocess.run([ff, "-y", "-framerate", str(fps), "-i", str(TMP / "f_%04d.png"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(outp)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-400:])
        return None
    shutil.rmtree(TMP, ignore_errors=True)
    print("  → %s  (%.2f MB)" % (outp.name, outp.stat().st_size / 1048576))
    return outp


def build_title(n=60):
    W, H = 1920, 1080
    base, stars = make_bg(W, H, seed=11)
    frames = []
    for i in range(n):
        t = i / (n - 1)
        img = draw_stars(base, stars, t * 2.0)
        img = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        brackets(d, W, H, 130)
        d.text((66, 44), "SECTOR_07  //  PARTICLE EMERGENCE", font=F_MONO_S, fill=CY + (190,))
        d.text((W - 66 - 150, 44), "2026.12", font=F_MONO_S, fill=CY + (150,))
        d.line([(66, 78), (W - 66, 78)], fill=CY + (60,), width=1)
        # 淡入
        a = min(1.0, i / 12.0)
        glow = 0.9 * a
        # 标题（逐字间距，居中）
        ttl = "粒子涌现"
        widths = [d.textlength(ch, font=F_CN_BIG) for ch in ttl]
        gap = 24
        total = sum(widths) + gap * (len(ttl) - 1)
        x0 = (W - total) / 2
        y0 = 385 - 30 * (1 - min(1.0, i / 18.0))
        # 用图层做辉光
        tl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        td = ImageDraw.Draw(tl)
        xx = x0
        for ch, w in zip(ttl, widths):
            td.text((xx, y0), ch, font=F_CN_BIG, fill=WHITE + (int(255 * a),))
            xx += w + gap
        bl = tl.filter(ImageFilter.GaussianBlur(22))
        img = Image.alpha_composite(img.convert("RGBA"), Image.eval(bl, lambda v: int(v * 0.55))).convert("RGB")
        img = Image.alpha_composite(img.convert("RGBA"), tl).convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        # 副标题
        spaced(d, W / 2, 612, "PARTICLE EMERGENCE", F_MONO, CY + (int(230 * a),), gap=14, anchor="ma")
        d.line([(W / 2 - 220, 678), (W / 2 + 220, 678)], fill=CY + (int(120 * a),), width=1)
        spaced(d, W / 2, 694, "1080P  ·  30FPS  ·  100M—500M PARTICLES  ·  MODULAR CUT", F_MONO_S, (150, 190, 200, int(200 * a)), gap=2, anchor="ma")
        # 底部
        d.text((66, H - 70), "粒 子 涌 现", font=F_CN, fill=CY + (int(170 * a),))
        d.text((W - 66 - 230, H - 64), "A PARTICLE STUDY  /  v3D", font=F_MONO_S, fill=CY + (int(150 * a),))
        frames.append(img)
    # 尾部 0.2s 淡出
    nf = int(0.2 * 30)
    for k in range(nf):
        f = frames[-1].point(lambda v: int(v * (1 - (k + 1) / nf)))
        frames.append(f)
    return frames


def build_end(n=75):
    W, H = 1920, 1080
    base, stars = make_bg(W, H, seed=23)
    frames = []
    for i in range(n):
        t = i / (n - 1)
        img = draw_stars(base, stars, t * 2.2)
        img = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        brackets(d, W, H, 130)
        d.text((66, 44), "SECTOR_07  //  END OF TRANSMISSION", font=F_MONO_S, fill=CY + (190,))
        d.text((W - 66 - 120, 44), "M-500", font=F_MONO_S, fill=CY + (150,))
        d.line([(66, 78), (W - 66, 78)], fill=CY + (60,), width=1)
        a = min(1.0, i / 12.0)
        b = min(1.0, max(0.0, (i - 8) / 18.0))
        # 大字「完」
        tl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        td = ImageDraw.Draw(tl)
        wd = d.textlength("完", font=F_CN_BIG)
        td.text(((W - wd) / 2, 300), "完", font=F_CN_BIG, fill=WHITE + (int(255 * a),))
        bl = tl.filter(ImageFilter.GaussianBlur(24))
        img = Image.alpha_composite(img.convert("RGBA"), Image.eval(bl, lambda v: int(v * 0.55))).convert("RGB")
        img = Image.alpha_composite(img.convert("RGBA"), tl).convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        spaced(d, W / 2, 540, "END OF TRANSMISSION", F_MONO, CY + (int(230 * b),), gap=14, anchor="ma")
        d.line([(W / 2 - 260, 606), (W / 2 + 260, 606)], fill=CY + (int(120 * b),), width=1)
        lines = [
            "100,000,000 — 500,000,000 PARTICLES",
            "8 MODULES  ·  4.0s—5.0s  ·  1920×1080  ·  30FPS",
            "人物 · 星海 · 文字 · 蝴蝶 · 海报 · 光树",
            "粒子，仍在聚合。",
        ]
        for k, ln in enumerate(lines):
            aa = int(220 * min(1.0, max(0.0, (i - 14 - k * 4) / 14.0)))
            if k < 3:
                spaced(d, W / 2, 630 + k * 42, ln, F_MONO_M if k < 2 else F_CN, (200, 224, 230, aa), gap=2 if k < 2 else 5, anchor="ma")
            else:
                spaced(d, W / 2, 630 + k * 42 + 22, ln, F_CN, CY + (min(230, aa),), gap=5, anchor="ma")
        d.text((66, H - 70), "SECTOR_07  /  PARTICLE EMERGENCE", font=F_MONO_S, fill=CY + (150,))
        d.text((W - 66 - 310, H - 70), "THANKS FOR WATCHING  ·  2026.12.19", font=F_MONO_S, fill=CY + (130,))
        frames.append(img)
    # 淡出 0.5s
    nf = int(0.5 * 30)
    last = frames[-1]
    for k in range(nf):
        frames.append(last.point(lambda v: int(v * (1 - (k + 1) / nf))))
    return frames


def main():
    print("片头卡…")
    write_frames("card_title", build_title(60))
    print("片尾卡…")
    write_frames("card_end", build_end(75))


if __name__ == "__main__":
    main()
