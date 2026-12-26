# -*- coding: utf-8 -*-
"""M1：把光粒子树「涌现」动画渲成 1080p mp4（逐帧调 C++ 渲染器 + ffmpeg 合片）。

用法：
    python prep/render_anim.py --input shots/tree/warm_5m.bin --seconds 3.5 --fps 30 --out out/tree_warm_emerge

做的事：
    1) 对 i in 0..N-1 调 particle_render.exe --anim 1 --t i/(N-1) → frames/f_%05d.ppm
    2) ffmpeg 合成 H.264 mp4（crf 16, yuv420p, faststart）
    3) 存 3 张关键帧 png（0.25 / 0.55 / 1.0），其余中间帧删除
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
    ap.add_argument("--seconds", type=float, default=3.5)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / "out" / "tree_warm_emerge"))
    ap.add_argument("--exposure", default="0.022")
    ap.add_argument("--bloom", default="0.06")
    ap.add_argument("--keep-frames", action="store_true")
    a = ap.parse_args(argv)

    out = Path(a.out)
    frames = out / "frames"
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True, exist_ok=True)

    n = int(round(a.seconds * a.fps))
    t_start = time.time()
    for i in range(n):
        t = i / max(1, n - 1)
        out_ppm = frames / ("f_%05d.ppm" % i)
        cmd = [str(EXE), "--input", a.input, "--out", str(out_ppm),
               "--width", "1920", "--height", "1080",
               "--dist", "3.8", "--fov", "24", "--yaw", "0", "--pitch", "0",
               "--yaw1", "6", "--pitch1", "-1.5", "--dist1", "3.45",
               "--anim", "1", "--t", "%.5f" % t, "--scatter", "1.15",
               "--twinkle", "0.3", "--exposure", a.exposure, "--bloom", a.bloom,
               "--bloom-thresh", "0.3", "--ambient", "0.004,0.010,0.016", "--quiet"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("  frame %d failed: %s" % (i, r.stderr[:200]))
            return 1
        if i % 10 == 0:
            print("  frame %3d / %d  (%.1fs)" % (i, n, time.time() - t_start), flush=True)

    print("  渲染 %d 帧完成 %.1fs" % (n, time.time() - t_start))
    ff = shutil.which("ffmpeg")
    if not ff:
        print("  ❌ 找不到 ffmpeg")
        return 1
    mp4 = out.with_suffix(".mp4")
    cmd = [ff, "-y", "-framerate", str(a.fps), "-i", str(frames / "f_%05d.ppm"),
           "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", "-metadata", "title=粒子涌现 · 光树", str(mp4)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("  ffmpeg 失败:", r.stderr[-500:])
        return 1
    print("  成片:", mp4, "%.1f MB" % (mp4.stat().st_size / 1048576))

    # 关键帧存 png（0.25 / 0.55 / 1.0）
    try:
        from PIL import Image
        for frac in (0.25, 0.55, 1.0):
            idx = min(n - 1, int(round(frac * (n - 1))))
            Image.open(frames / ("f_%05d.ppm" % idx)).save(out.parent / ("%s_t%02d.png" % (out.name, int(frac * 100))))
    except Exception as e:
        print("  关键帧转 png 失败（不影响 mp4）:", e)

    if not a.keep_frames:
        shutil.rmtree(frames, ignore_errors=True)
    print("  总耗时 %.1fs" % (time.time() - t_start))
    return 0


if __name__ == "__main__":
    sys.exit(main())
