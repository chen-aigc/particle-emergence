# -*- coding: utf-8 -*-
"""龙 · 盘旋飞（200M 粒子 + 4M 尾迹星尘）
   orbit: 点云中心在半径 R=0.7 的圆上；renderer --spin 2π 绕 Y 轴公转；相机 pitch −20°、dist 4.0
   曝光逐帧补偿：sc(t)=F/(4.0+0.7·sinθ)，ex(t)=0.0012·(sc/1058.6)²·0.95（让远近亮度一致）
   180 帧 / 6.0s / 30fps / 1920×1080 → out/dragon_flight.mp4 + gif + f1/f2/f3
用法：python prep/render_dragon_flight.py
"""
import argparse, math, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
EXE = ROOT / "render" / "particle_render.exe"
F = (1080 / 2) / math.tan(math.radians(12.0))
SK = F / 2.4          # static reference scale (dist 2.4)
DIST, R, PITCH = 3.8, 0.7, -20.0
SPIN = 2 * math.pi


def grade(a, lo=0.018, div=0.80, gam=0.92, sat=1.55, con=1.18):
    x = np.clip((a - lo) / div, 0, 1) ** gam
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    x = np.clip(lum + (x - lum) * sat, 0, 1)
    x = np.clip((x - 0.5) * con + 0.5, 0, 1)
    return np.clip(x, 0, 1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "shots" / "dragon" / "dragon_orbit_204m.bin"))
    ap.add_argument("--frames", type=int, default=180)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / "out" / "dragon_flight"))
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--sfile", default=str(ROOT / "shots" / "dragon" / "dragon_orbit_204m_s.u8"))
    ap.add_argument("--swim-amp", default="0.16")
    ap.add_argument("--swim-k", default="1.15")
    ap.add_argument("--swim-cycles", default="2.0")
    ap.add_argument("--swim-whip", default="1.2")
    ap.add_argument("--swim-zf", default="0.7")
    ap.add_argument("--bob-amp", default="0.05")
    ap.add_argument("--bob-cycles", default="1.0")
    a = ap.parse_args(argv)
    out = Path(a.out)
    raw = out.parent / "_dragon_raw"; png = out.parent / "_dragon_png"
    for d in (raw, png):
        if d.exists(): shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for i in range(a.frames):
        t = i / float(max(1, a.frames - 1))
        theta = SPIN * t
        depth = DIST + R * math.sin(theta)       # z_center = -R sinθ → depth = DIST - z_center
        sc = F / depth
        ex = 0.0012 * (sc / SK) ** 2 * 0.95
        ppm = raw / ("r_%05d.ppm" % i)
        cmd = [str(EXE), "--input", a.input, "--out", str(ppm),
               "--width", "1920", "--height", "1080", "--dist", "%.3f" % DIST, "--fov", "24",
               "--yaw", "0", "--pitch", "%.1f" % PITCH, "--target-y", "0",
               "--anim", "0", "--t", "%.6f" % t, "--spin", "%.6f" % SPIN, "--spin-diff", "0",
               "--sfile", a.sfile,
               "--swim-amp", a.swim_amp, "--swim-k", a.swim_k, "--swim-cycles", a.swim_cycles,
               "--swim-whip", a.swim_whip, "--swim-zf", a.swim_zf,
               "--bob-amp", a.bob_amp, "--bob-cycles", a.bob_cycles,
               "--exposure", "%.6f" % ex, "--bloom", "0.10", "--bloom-thresh", "0.45",
               "--ambient", "0.001,0.001,0.002", "--threads", str(a.threads), "--mmap", "1", "--quiet"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("frame %d fail: %s" % (i, r.stderr[:300])); return 1
        im = Image.open(ppm).convert("RGB")
        arr = np.asarray(im).astype(np.float32) / 255.0
        Image.fromarray((grade(arr) * 255).astype(np.uint8)).save(png / ("f_%05d.png" % i))
        ppm.unlink()
        if i % 15 == 0:
            print("  frame %3d/%d  (%.1fs)  ex=%.5f" % (i, a.frames, time.time() - t0, ex), flush=True)
    print("  渲染+调色 %d 帧 %.1fs" % (a.frames, time.time() - t0))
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
    for idx, nm in [(int(round(0.25 * (a.frames - 1))), "f1"), (int(round(0.55 * (a.frames - 1))), "f2"), (int(round(0.76 * (a.frames - 1))), "f3")]:
        Image.open(png / ("f_%05d.png" % idx)).save(out.parent / ("%s_%s.png" % (out.name, nm)))
    shutil.rmtree(png, ignore_errors=True)
    print("  gif + stills ok (总 %.1fs)" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
