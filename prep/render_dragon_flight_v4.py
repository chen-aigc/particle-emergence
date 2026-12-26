# -*- coding: utf-8 -*-
"""龙 · 飞行 v4（500万粒）：位移（左→右前飞）+ 沿脊椎行波 + 切线俯仰/偏航 + 星空背景
   - 点云：dragon_5m_flight.bin（头朝 +x；4M 尾迹沿 −x）；--sfile 给行波
   - 路径：x 从 −0.6→+0.6 world（pathX 1.2）；y 正弦 wave（amp .17, .95 次）；z −.55→+.35（pathZ0 −.1, amp .45, cyc .5, phase −.25 近大远小）
   - 姿态：路径切线 → pitch/ yaw（att .85）→ 抬头/俯冲
   - 行波：--swim-amp .13 --swim-k 1.35 --swim-cycles 2.2 --swim-whip 1.15 --swim-zf .75
   - 相机：front, fov 24, dist 3.4, pitch −2
   - 后期：grade → 叠加静态星空（1600 颗，屏幕混合）→ 180 帧 / 6.0s → out/dragon_flight_v3.mp4
用法：python prep/render_dragon_flight_v3.py
"""
import argparse, math, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
EXE = ROOT / "render" / "particle_render_path.exe"
F = (1080 / 2) / math.tan(math.radians(12.0))
SK = F / 2.4
DIST = 3.4
PX, PY0, PYA, PYC, PYP = 1.2, -0.02, 0.17, 0.95, 0.0
PZ0, PZA, PZC, PZP = -0.10, 0.45, 0.5, -0.25
SWIM = ["--swim-amp", "0.13", "--swim-k", "1.35", "--swim-cycles", "2.2", "--swim-whip", "1.15", "--swim-zf", "0.75"]


def grade(a, lo=0.018, div=0.80, gam=0.92, sat=1.55, con=1.18):
    x = np.clip((a - lo) / div, 0, 1) ** gam
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    x = np.clip(lum + (x - lum) * sat, 0, 1)
    x = np.clip((x - 0.5) * con + 0.5, 0, 1)
    return np.clip(x, 0, 1)


def make_stars(W=1920, H=1080, seed=7):
    rng = np.random.default_rng(seed)
    img = np.zeros((H, W, 3), np.float32)
    n = 1600
    xs = rng.uniform(0, W, n); ys = rng.uniform(0, H, n)
    b = 0.04 + 0.55 * rng.random(n) ** 5.0
    b[:40] = rng.uniform(0.45, 0.9, 40)              # 少数亮星
    cols = np.where(rng.random(n)[:, None] < 0.72, np.array([0.82, 0.90, 1.0], np.float32),
                    np.where(rng.random(n)[:, None] < 0.85, np.array([1.0, 0.93, 0.82], np.float32), np.array([1.0, 0.82, 0.90], np.float32)))
    cols = cols.astype(np.float32)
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


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "shots" / "dragon" / "dragon_5m_flight.bin"))
    ap.add_argument("--sfile", default=str(ROOT / "shots" / "dragon" / "dragon_5m_flight_s.u8"))
    ap.add_argument("--frames", type=int, default=180)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / "out" / "dragon_flight_v4"))
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--stars", type=int, default=1)
    a = ap.parse_args(argv)
    out = Path(a.out)
    raw = out.parent / "_df4_raw"; png = out.parent / "_df4_png"
    for d in (raw, png):
        if d.exists(): shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    stars = make_stars() if a.stars else None
    t0 = time.time()
    for i in range(a.frames):
        t = i / float(max(1, a.frames - 1))
        zoff = PZ0 + PZA * math.sin(2 * math.pi * (PZC * t + PZP))
        depth = DIST - zoff
        sc = F / depth
        ex = 0.0012 * 40 * (sc / SK) ** 2 * 0.95   # 200M -> 5M: x40
        ppm = raw / ("r_%05d.ppm" % i)
        cmd = [str(EXE), "--input", a.input, "--out", str(ppm),
               "--width", "1920", "--height", "1080", "--dist", "%.2f" % DIST, "--fov", "24",
               "--yaw", "0", "--pitch", "-2", "--target-y", "0",
               "--anim", "0", "--t", "%.6f" % t, "--sfile", a.sfile,
               "--path", "1", "--path-x", str(PX), "--path-y0", str(PY0), "--path-yamp", str(PYA),
               "--path-ycyc", str(PYC), "--path-yphase", str(PYP),
               "--path-z0", str(PZ0), "--path-zamp", str(PZA), "--path-zcyc", str(PZC), "--path-zphase", str(PZP),
               "--path-att", "0.85",
               "--exposure", "%.6f" % ex, "--bloom", "0.10", "--bloom-thresh", "0.45",
               "--ambient", "0.001,0.001,0.002", "--threads", str(a.threads), "--mmap", "1", "--quiet"] + SWIM
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("frame %d fail: %s" % (i, r.stderr[:300])); return 1
        arr = np.asarray(Image.open(ppm).convert("RGB")).astype(np.float32) / 255.0
        g = grade(arr)
        if stars is not None:
            g = 1.0 - (1.0 - g) * (1.0 - stars)
        Image.fromarray((np.clip(g, 0, 1) * 255).astype(np.uint8)).save(png / ("f_%05d.png" % i))
        ppm.unlink()
        if i % 15 == 0:
            print("  frame %3d/%d  (%.1fs)  ex=%.5f" % (i, a.frames, time.time() - t0, ex), flush=True)
    print("  渲染+调色+星空 %d 帧 %.1fs" % (a.frames, time.time() - t0))
    ff = shutil.which("ffmpeg") or "ffmpeg"
    mp4 = out.with_suffix(".mp4")
    r = subprocess.run([ff, "-y", "-framerate", str(a.fps), "-i", str(png / "f_%05d.png"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(mp4)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-300:]); return 1
    print("  → %s  %.1f MB" % (mp4.name, mp4.stat().st_size / 1048576))
    subprocess.run([ff, "-y", "-i", str(mp4), "-vf",
                    "fps=15,scale=480:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
                    str(out) + "_preview.gif"], capture_output=True)
    for frac, nm in [(0.22, "f1"), (0.55, "f2"), (0.80, "f3")]:
        idx = int(round(frac * (a.frames - 1)))
        Image.open(png / ("f_%05d.png" % idx)).save(out.parent / ("%s_%s.png" % (out.name, nm)))
    shutil.rmtree(png, ignore_errors=True)
    print("  gif + stills ok (总 %.1fs)" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
