# -*- coding: utf-8 -*-
"""3D 文字演示：粒子 3D 字块从尘云聚成 → 相机左右 ±30° 环绕（看厚度与侧壁）。

    python prep/render_text3d.py --frames 120 --fps 30 --out out/text3d_orbit
"""
import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
EXE = ROOT / "render" / "particle_render.exe"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "shots" / "text3d" / "text3d.bin"))
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / "out" / "text3d_orbit"))
    ap.add_argument("--threads", type=int, default=16)
    a = ap.parse_args(argv)
    out = Path(a.out)
    fr = out / "frames"
    if fr.exists():
        shutil.rmtree(fr)
    fr.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for i in range(a.frames):
        t = i / float(max(1, a.frames - 1))
        ppm = fr / ("f_%05d.ppm" % i)
        cmd = [str(EXE), "--input", a.input, "--out", str(ppm),
               "--width", "1920", "--height", "1080",
               "--dist", "3.9", "--fov", "24", "--yaw", "-30", "--yaw1", "30",
               "--pitch", "-4", "--pitch1", "-4", "--dist1", "3.9",
               "--anim", "1", "--cam-linear", "1", "--t", "%.5f" % t,
               "--scatter", "1.15", "--twinkle", "0.28",
               "--gather", "0.25", "--delay-y", "0", "--delay-rand", "0.18",
               "--exposure", "2.0", "--bloom", "0.02", "--bloom-thresh", "1.0",
               "--ambient", "0.004,0.008,0.016", "--threads", str(a.threads), "--quiet"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("frame %d fail: %s" % (i, r.stderr[:200]))
            return 1
        if i % 15 == 0:
            print("  frame %3d / %d  (%.1fs)" % (i, a.frames, time.time() - t0), flush=True)
    print("  渲染 %d 帧 %.1fs" % (a.frames, time.time() - t0))
    ff = shutil.which("ffmpeg")
    mp4 = out.with_suffix(".mp4")
    r = subprocess.run([ff, "-y", "-framerate", str(a.fps), "-i", str(fr / "f_%05d.ppm"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(mp4)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-300:]); return 1
    print("  成片 %s (%.1f MB)" % (mp4, mp4.stat().st_size / 1048576))
    gif = out.with_name(out.name + "_preview.gif")
    subprocess.run([ff, "-y", "-i", str(mp4), "-vf",
                    "fps=12,scale=420:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=96[p];[s1][p]paletteuse=dither=bayer",
                    str(gif)], capture_output=True)
    from PIL import Image
    for frac, name in [(0.0, "ym30"), (0.5, "y000"), (1.0, "yp30")]:
        idx = min(a.frames - 1, int(round(frac * (a.frames - 1))))
        Image.open(fr / ("f_%05d.ppm" % idx)).save(out.with_name(out.name + "_%s.png" % name))
    shutil.rmtree(fr, ignore_errors=True)
    print("  总耗时 %.1fs" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
