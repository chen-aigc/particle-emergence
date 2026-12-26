# -*- coding: utf-8 -*-
"""缩小的银河系（Milky Way mini）动画：gather 涌现 + 缓慢自转 + 相机轻环绕。

输入：shots/milkyway/mw_mini.bin（prep/gen_milkyway_mini.py）
输出：out/milkyway_mini.mp4 + _preview.gif + f1/f2/f3 静帧
用法：python prep/render_milkyway.py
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
    ap.add_argument("--input", default=str(ROOT / "shots" / "milkyway" / "mw_mini.bin"))
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / "out" / "milkyway_mini_raw"))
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
               "--dist", "2.80", "--fov", "24", "--yaw", "-10", "--pitch", "-35",
               "--yaw1", "8", "--pitch1", "-31", "--dist1", "2.66",
               "--anim", "1", "--cam-linear", "1", "--t", "%.5f" % t,
               "--scatter", "0.85", "--twinkle", "0.18",
               "--gather", "0.32", "--delay-y", "0.08", "--delay-rand", "0.20",
               "--spin", "1.7", "--spin-diff", "0.35",
               "--exposure", "0.014", "--bloom", "0.085", "--bloom-thresh", "0.45",
               "--ambient", "0.0025,0.0035,0.009", "--threads", str(a.threads), "--quiet"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("frame %d fail: %s" % (i, r.stderr[:300]))
            return 1
        if i % 15 == 0:
            print("  frame %3d / %d  (%.1fs)" % (i, a.frames, time.time() - t0), flush=True)
    print("  渲染 %d 帧 %.1fs" % (a.frames, time.time() - t0))
    ff = shutil.which("ffmpeg") or "ffmpeg"
    mp4 = out.with_suffix(".mp4")
    r = subprocess.run([ff, "-y", "-framerate", str(a.fps), "-i", str(frames / "f_%05d.ppm"),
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
        subprocess.run([ff, "-y", "-i", str(frames / ("f_%05d.ppm" % idx)), str(out.parent / ("%s_%s.png" % (out.name, nm)))], capture_output=True)
    shutil.rmtree(frames, ignore_errors=True)
    print("  gif + stills ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
