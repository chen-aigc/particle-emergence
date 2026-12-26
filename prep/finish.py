# -*- coding: utf-8 -*-
"""收尾：5 段成片加 0.4s 交叉溶解（xfade）+ 开头淡入 / 结尾淡出 → out/final.mp4。

用法：
    python prep/finish.py            # 读 out/<shot>.mp4（manifest 顺序）→ out/final.mp4
    python prep/finish.py --no-xfade # 退回硬切（concat copy）
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--transition", type=float, default=0.4)
    ap.add_argument("--no-xfade", action="store_true")
    ap.add_argument("--out", default=str(OUT / "final.mp4"))
    a = ap.parse_args(argv)

    ff = shutil.which("ffmpeg")
    if not ff:
        print("找不到 ffmpeg")
        return 1
    m = json.loads((ROOT / "shots" / "manifest.json").read_text(encoding="utf-8"))
    shots = m["shots"]
    files = [OUT / (s["name"] + ".mp4") for s in shots]
    for f in files:
        if not f.exists():
            print("缺少", f)
            return 1
    durs = [s["frames"] / float(m.get("fps", 30)) for s in shots]

    out = Path(a.out)
    if a.no_xfade:
        lst = OUT / "_concat.txt"
        lst.write_text("".join("file '%s'\n" % str(f).replace("\\", "/") for f in files), encoding="utf-8")
        cmd = [ff, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stderr[-400:]); return 1
        print("硬切拼好 →", out, "%.1f MB" % (out.stat().st_size / 1048576))
        return 0

    T = a.transition
    # 输入 + xfade 链 + 首尾 fade
    cmd = [ff, "-y"]
    for f in files:
        cmd += ["-i", str(f)]
    parts = []
    prev = "0:v"
    for i in range(1, len(files)):
        offset = sum(durs[:i]) - i * T
        nxt = "v%d" % i
        parts.append("[%s][%d:v]xfade=transition=fade:duration=%.3f:offset=%.3f[%s]" % (prev, i, T, offset, nxt))
        prev = nxt
    total = sum(durs) - (len(files) - 1) * T
    # 首尾淡入淡出（黑场）
    parts.append("[%s]fade=t=in:st=0:d=0.45,fade=t=out:st=%.3f:d=0.55[vout]" % (prev, total - 0.55))
    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]",
            "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("xfade 失败:", r.stderr[-800:])
        return 1
    print("转场版 → %s  (%.1f s, %.1f MB)" % (out, sum(durs) - (len(files) - 1) * T, out.stat().st_size / 1048576))
    return 0


if __name__ == "__main__":
    sys.exit(main())
