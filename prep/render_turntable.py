# -*- coding: utf-8 -*-
"""3D 演示：光粒子树 360° 环绕转台（5M 3D 点云 → 相机绕 Y 轴转一圈）。

    python prep/render_turntable.py --frames 150 --fps 30 --out out/tree3d_turntable

- 相机：yaw 0→360°（线性）、pitch -8°、dist 3.85
- 粒子：先用 0.2 的窗口从尘云聚成树（delayY .10 / delayRand .12），之后保持
- 全程 twinkle 0.3
- 输出 mp4 + gif + 4 张关键角度静帧（0°/120°/240°/360°）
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
    ap.add_argument("--input", default=str(ROOT / "shots" / "tree" / "warm_5m.bin"))
    ap.add_argument("--frames", type=int, default=150)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / "out" / "tree3d_turntable"))
    ap.add_argument("--threads", type=int, default=16)
    a = ap.parse_args(argv)
    out = Path(a.out)
    frames = out / "frames"
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    for i in range(a.frames):
        t = i / float(max(1, a.frames - 1))
        ppm = frames / ("f_%05d.ppm" % i)
        cmd = [str(EXE), "--input", a.input, "--out", str(ppm),
               "--width", "1920", "--height", "1080",
               "--dist", "3.85", "--fov", "24", "--yaw", "0", "--pitch", "-8",
               "--yaw1", "360", "--pitch1", "-8", "--dist1", "3.85",
               "--anim", "1", "--cam-linear", "1", "--t", "%.5f" % t,
               "--scatter", "1.15", "--twinkle", "0.3",
               "--gather", "0.2", "--delay-y", "0.10", "--delay-rand", "0.12",
               "--exposure", "0.022", "--bloom", "0.06", "--bloom-thresh", "0.3",
               "--ambient", "0.004,0.010,0.016", "--threads", str(a.threads), "--quiet"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("frame %d fail: %s" % (i, r.stderr[:200]))
            return 1
        if i % 15 == 0:
            print("  frame %3d / %d  (%.1fs)" % (i, a.frames, time.time() - t0), flush=True)
    print("  渲染 %d 帧 %.1fs" % (a.frames, time.time() - t0))

    ff = shutil.which("ffmpeg")
    mp4 = out.with_suffix(".mp4")
    r = subprocess.run([ff, "-y", "-framerate", str(a.fps), "-i", str(frames / "f_%05d.ppm"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(mp4)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-400:]); return 1
    print("  成片 %s (%.1f MB)" % (mp4, mp4.stat().st_size / 1048576))
    # gif
    gif = out.with_name(out.name + "_preview.gif")
    subprocess.run([ff, "-y", "-i", str(mp4), "-vf",
                    "fps=12,scale=420:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=96[p];[s1][p]paletteuse=dither=bayer",
                    str(gif)], capture_output=True)
    # 关键角度静帧
    from PIL import Image
    for frac in (0.0, 1 / 3, 2 / 3, 1.0):
        idx = min(a.frames - 1, int(round(frac * (a.frames - 1))))
        Image.open(frames / ("f_%05d.ppm" % idx)).save(out.with_name(out.name + "_y%03d.png" % int(360 * frac)))
    if "--keep" not in sys.argv:
        shutil.rmtree(frames, ignore_errors=True)
    print("  总耗时 %.1fs" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
