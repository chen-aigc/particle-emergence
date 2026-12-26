# -*- coding: utf-8 -*-
"""天文照片粒子化 —— NGC 1300 旋转星盘动画
   render 120 帧 (60M, 相机 pitch −68→−62 / yaw −6→+7 / dist 2.80→2.66, spin 0.9, gather 0.30)
   → 逐帧调色（levels / γ / 饱和 / 对比 / 冷暖）→ out/ngc1300_particles.mp4 + gif + f1/f2/f3

输入 shots/galaxy_photo/ngc1300.bin（prep/gen_galaxy_photo.py；源照片 Hubble NGC 1300）
用法：python prep/render_galaxy_photo.py
"""
import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
EXE = ROOT / "render" / "particle_render.exe"


def grade(a):
    x = np.clip((a - 0.015) / 0.85, 0, 1) ** 0.95
    lum = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
    x = np.clip(lum + (x - lum) * 1.45, 0, 1)
    x = np.clip((x - 0.5) * 1.18 + 0.5, 0, 1)
    x[..., 2] += 0.02 * (1 - lum[..., 0])
    x[..., 0] += 0.02 * lum[..., 0]
    return np.clip(x, 0, 1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "shots" / "galaxy_photo" / "ngc1300.bin"))
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / "out" / "ngc1300_particles"))
    ap.add_argument("--threads", type=int, default=16)
    a = ap.parse_args(argv)
    out = Path(a.out)
    fr = out.parent / "_ngc_frames"
    if fr.exists():
        shutil.rmtree(fr)
    fr.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for i in range(a.frames):
        t = i / float(max(1, a.frames - 1))
        ppm = fr / ("r_%05d.ppm" % i)
        cmd = [str(EXE), "--input", a.input, "--out", str(ppm),
               "--width", "1920", "--height", "1080",
               "--dist", "2.80", "--fov", "24", "--yaw", "-6", "--pitch", "-68",
               "--yaw1", "7", "--pitch1", "-62", "--dist1", "2.66",
               "--anim", "1", "--cam-linear", "1", "--t", "%.5f" % t,
               "--scatter", "0.90", "--twinkle", "0.16",
               "--gather", "0.30", "--delay-y", "0.06", "--delay-rand", "0.18",
               "--spin", "0.9", "--spin-diff", "0.12",
               "--exposure", "0.0048", "--bloom", "0.06", "--bloom-thresh", "0.55",
               "--ambient", "0.002,0.003,0.008", "--threads", str(a.threads), "--quiet"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("frame %d fail: %s" % (i, r.stderr[:300])); return 1
        if i % 15 == 0:
            print("  render %3d / %d  (%.1fs)" % (i, a.frames, time.time() - t0), flush=True)
        # 调色 → 存 png
        im = Image.open(ppm).convert("RGB")
        arr = np.asarray(im).astype(np.float32) / 255.0
        g = grade(arr)
        Image.fromarray((g * 255).astype(np.uint8)).save(fr / ("f_%05d.png" % i))
        ppm.unlink()
    print("  渲染+调色 %d 帧 %.1fs" % (a.frames, time.time() - t0))
    ff = shutil.which("ffmpeg") or "ffmpeg"
    mp4 = out.with_suffix(".mp4")
    r = subprocess.run([ff, "-y", "-framerate", str(a.fps), "-i", str(fr / "f_%05d.png"),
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
        Image.open(fr / ("f_%05d.png" % idx)).save(out.parent / ("%s_%s.png" % (out.name, nm)))
    shutil.rmtree(fr, ignore_errors=True)
    print("  gif + stills ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
