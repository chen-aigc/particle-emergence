# -*- coding: utf-8 -*-
"""NGC 1300 · 2 亿粒子「复刻」动画 —— 更粒子版（v3 sparkle）
   3 worker × 5 线程并行渲染 120 帧（--mmap 1）→ 调色 → unsharp → 星芒 glint（可闪烁）→ mp4/gif/stills
   亮度分布：底光暗 + 亮星 5% / 1.5% / 0.3% 三级；twinkle 0.42；spin 1.15/diff .20；exposure 0.0022
"""
import argparse
import concurrent.futures
import hashlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
EXE = ROOT / "render" / "particle_render.exe"


def grade(a, lo=0.014, div=0.82, gam=0.93, sat=1.50, con=1.20):
    x = np.clip((a - lo) / div, 0, 1) ** gam
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    x = np.clip(lum + (x - lum) * sat, 0, 1)
    x = np.clip((x - 0.5) * con + 0.5, 0, 1)
    x[..., 2] += 0.02 * (1 - lum[..., 0])
    x[..., 0] += 0.02 * lum[..., 0]
    return np.clip(x, 0, 1)


def sparkle(g, t):
    """在亮星位置叠 4 芒星芒（衍射十字）；位置随画面亮度极大值（跟着星走），
    振幅/长度由像素坐标 hash 决定，相位随 t 抖动 → 闪烁。"""
    H, W = g.shape[:2]
    blur = cv2.GaussianBlur(g, (0, 0), 1.4)
    g2 = np.clip(g + 0.22 * (g - blur), 0, 1)
    lum = 0.2126 * g2[..., 0] + 0.7152 * g2[..., 1] + 0.0722 * g2[..., 2]
    mx = cv2.dilate(lum, np.ones((9, 9), np.uint8))
    cand = np.argwhere((lum == mx) & (lum > 0.42) & (lum < 0.97))
    if len(cand) == 0:
        return g2
    cand = cand[np.argsort(-lum[cand[:, 0], cand[:, 1]])][:8000]
    sites = []
    for y, x in cand:
        ok = True
        for sx, sy in sites:
            if (x - sx) ** 2 + (y - sy) ** 2 < 20 * 20:
                ok = False
                break
        if ok:
            sites.append((int(x), int(y)))
        if len(sites) >= 800:
            break
    out = g2.copy()
    for (x, y) in sites:
        h = (x * 12.9898 + y * 78.233) % 1.0
        h2 = (x * 39.346 + y * 11.135) % 1.0
        tw = 0.58 + 0.42 * np.sin(2 * np.pi * (h + 1.8 * t))
        amp = (0.26 + 0.38 * h) * tw
        L = 4.5 + 8.5 * h2
        R = int(L * 1.5) + 4
        x0, x1 = max(0, x - R), min(W, x + R + 1)
        y0, y1 = max(0, y - R), min(H, y + R + 1)
        dx = (np.arange(x0, x1) - x).astype(np.float32)[None, :]
        dy = (np.arange(y0, y1) - y).astype(np.float32)[:, None]
        k1 = np.exp(-np.abs(dx) / (L * 0.30)) * np.exp(-(dy / 0.85) ** 2)
        k2 = np.exp(-np.abs(dy) / (L * 0.30)) * np.exp(-(dx / 0.85) ** 2)
        core = np.exp(-(dx * dx + dy * dy) / (2 * 1.8 ** 2))
        add = (k1 + k2) * 0.8 + core * 1.1
        out[y0:y1, x0:x1] += add[..., None] * amp * np.array([1.0, 0.96, 0.86], np.float32)
    return np.clip(out, 0, 1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "shots" / "galaxy_photo" / "ngc1300_200m.bin"))
    ap.add_argument("--frames", type=int, default=180)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / "out" / "ngc1300_200m"))
    ap.add_argument("--t0", type=float, default=0.60, help="起始渲染时刻（跳过 gather：>=0.60 时已完全成形）")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--threads", type=int, default=16)
    a = ap.parse_args(argv)
    out = Path(a.out)
    raw = out.parent / "_ngc200_raw"
    png = out.parent / "_ngc200_png"
    for d in (raw, png):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    def render_one(i):
        t = i / float(max(1, a.frames - 1))
        tr = a.t0 + (1.0 - a.t0) * t          # 跳过 gather 开头：t 从 0.60 → 1.0
        ppm = raw / ("r_%05d.ppm" % i)
        cmd = [str(EXE), "--input", a.input, "--out", str(ppm),
               "--width", "1920", "--height", "1080",
               "--dist", "2.45", "--fov", "24", "--yaw", "-2", "--pitch", "-66",
               "--yaw1", "2", "--pitch1", "-64", "--dist1", "2.44",
               "--anim", "1", "--cam-linear", "1", "--t", "%.5f" % tr,
               "--scatter", "0.90", "--twinkle", "0.42",
               "--gather", "0.30", "--delay-y", "0.06", "--delay-rand", "0.18",
               "--spin", "0.82", "--spin-diff", "0.06",
               "--exposure", "0.0027", "--bloom", "0.05", "--bloom-thresh", "0.55",
               "--ambient", "0.002,0.003,0.008", "--threads", str(a.threads), "--mmap", "1", "--quiet"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("frame %d fail: %s" % (i, r.stderr[:300]))
        return i

    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(render_one, i) for i in range(a.frames)]
        done = 0
        for f in concurrent.futures.as_completed(futs):
            f.result(); done += 1
            if done % 15 == 0:
                print("  render %3d / %d  (%.1fs)" % (done, a.frames, time.time() - t0), flush=True)
    print("  渲染 %.1fs" % (time.time() - t0))

    for i in range(a.frames):
        t = i / float(max(1, a.frames - 1))
        im = Image.open(raw / ("r_%05d.ppm" % i)).convert("RGB")
        arr = np.asarray(im).astype(np.float32) / 255.0
        g = sparkle(grade(arr), t)
        Image.fromarray((g * 255).astype(np.uint8)).save(png / ("f_%05d.png" % i))
        if i % 20 == 0:
            print("  post %d/%d  (%.1fs)" % (i, a.frames, time.time() - t0), flush=True)
    shutil.rmtree(raw, ignore_errors=True)
    print("  调色+星芒 %.1fs" % (time.time() - t0))

    ff = shutil.which("ffmpeg") or "ffmpeg"
    mp4 = out.with_suffix(".mp4")
    r = subprocess.run([ff, "-y", "-framerate", str(a.fps), "-i", str(png / "f_%05d.png"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(mp4)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-300:]); return 1
    print("  → %s  %.1f MB" % (mp4.name, mp4.stat().st_size / 1048576))
    subprocess.run([ff, "-y", "-i", str(mp4), "-vf",
                    "fps=12,scale=420:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
                    str(out) + "_preview.gif"], capture_output=True)
    for frac, nm in [(0.30, "f1"), (0.55, "f2"), (0.95, "f3")]:
        idx = min(a.frames - 1, int(round(frac * (a.frames - 1))))
        Image.open(png / ("f_%05d.png" % idx)).save(out.parent / ("%s_%s.png" % (out.name, nm)))
    shutil.rmtree(png, ignore_errors=True)
    print("  gif + stills ok  (总 %.1fs)" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
