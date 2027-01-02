# -*- coding: utf-8 -*-
"""render —— 动作 → 逐帧：骨架 FK/LBS（kinematics）→ 临时 PTC1 → particle_render_path.exe → post → mp4/gif/静帧

曝光：以 2 亿粒 / dist 2.4 / ex .0012 为基准；按 粒数、sc=F/(dist−root_z)、gain 缩放：
   ex = 0.0012 · (2e8/N) · (sc / (F/2.4))² · 0.95 · gain
"""
import json
import math
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import assets
from .actions import get_action
from .kinematics import RigKinematics, write_ptc1
from .post import apply_post, make_stars

F = (1080 / 2) / math.tan(math.radians(12.0))
SK = F / 2.4
EXPOSURE_BASE = 0.0012
PARTICLE_REF = 200_000_000   # 基准曝光 0.0012 对应 2 亿粒


def render_action(action_name, frames=180, fps=30, out=None, cloud=None, threads=16, stars=True,
                  make_gif=True, sheet=True, verbose=True):
    act = get_action(action_name)
    out = Path(out) if out is not None else (assets.OUT / ("dragon_" + action_name))
    raw = out.parent / ("_rn_raw_" + action_name); png = out.parent / ("_rn_png_" + action_name)
    tmpbin = out.parent / ("_rn_tmp_%s.bin" % action_name)
    for d in (raw, png):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    rig = RigKinematics()
    rig.bind(cloud or assets.DEFAULT_CLOUD)
    star_img = make_stars() if stars else None
    N = rig.N
    _cj = Path(str(rig.cloud_path)[:-4] + ".json")
    cgain = float(json.loads(_cj.read_text(encoding="utf-8")).get("exposure_gain", 1.0)) if _cj.exists() else 1.0
    ex_n = EXPOSURE_BASE * (PARTICLE_REF / max(N, 1)) * 0.95 * cgain
    lag = float(getattr(act, "secondary_lag", 0.0))
    lag_mask = (rig.flut_mask > 0.20) if getattr(rig, "flut_mask", None) is not None else None
    prev_pos = None

    for i in range(int(frames)):
        t = i / float(max(1, frames - 1))
        prm = act.eval(t)
        cam = act.camera_at(t)
        pos = rig.frame(prm, t)
        # 次级运动滞后：鬃须/鳍/尾焰 accent 粒子跟随上一帧 → 比身体慢 2-3 帧（拖尾感）
        if lag > 0.0 and prev_pos is not None and lag_mask is not None:
            w = (lag * rig.flut_mask[lag_mask])[:, None]
            pos[lag_mask] = (1.0 - w) * pos[lag_mask] + w * prev_pos[lag_mask]
        prev_pos = pos.copy()
        write_ptc1(tmpbin, pos, rig.col, rig.sz)
        rz = float(prm.get("root_z", 0.0))
        depth = max(cam["dist"] - rz, 0.4)
        sc = F / depth
        ex = ex_n * (sc / SK) ** 2 * act.exposure_gain
        ppm = raw / ("r_%05d.ppm" % i)
        cmd = [str(assets.RENDER_EXE), "--input", str(tmpbin), "--out", str(ppm),
               "--width", "1920", "--height", "1080", "--dist", "%.3f" % cam["dist"], "--fov", "%.2f" % cam["fov"],
               "--yaw", "%.2f" % cam["yaw"], "--pitch", "%.2f" % cam["pitch"], "--target-y", "%.4f" % cam["target_y"],
               "--anim", "0", "--t", "0", "--exposure", "%.6f" % ex,
               "--bloom", "%.3f" % cam["bloom"], "--bloom-thresh", "%.3f" % cam["bloom_thresh"],
               "--ambient", "0.001,0.001,0.002", "--threads", str(threads), "--quiet"]
        rr = subprocess.run(cmd, capture_output=True, text=True)
        if rr.returncode != 0:
            print("frame %d fail: %s" % (i, rr.stderr[:300])); return None
        arr = np.asarray(Image.open(ppm).convert("RGB")).astype(np.float32) / 255.0
        g = apply_post(arr, star_img)
        Image.fromarray((g * 255).astype(np.uint8)).save(png / ("f_%05d.png" % i))
        ppm.unlink()
        if verbose and (i % 15 == 0 or i == frames - 1):
            print("  frame %3d/%d  (%.1fs)  ex=%.5f" % (i, frames, time.time() - t_start, ex), flush=True)
    if tmpbin.exists():
        tmpbin.unlink()
    if verbose:
        print("  渲染+蒙皮+调色 %d 帧 %.1fs  [%s / %s]" % (frames, time.time() - t_start, act.kind, act.name))
    ff = shutil.which("ffmpeg") or "ffmpeg"
    mp4 = out.with_suffix(".mp4")
    rr = subprocess.run([ff, "-y", "-framerate", str(fps), "-i", str(png / "f_%05d.png"),
                         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                         "-movflags", "+faststart", str(mp4)], capture_output=True, text=True)
    if rr.returncode != 0:
        print(rr.stderr[-300:]); return None
    if verbose:
        print("  → %s  %.2f MB" % (mp4.name, mp4.stat().st_size / 1048576))
    res = {"mp4": str(mp4)}
    if make_gif:
        gif = str(out) + "_preview.gif"
        subprocess.run([ff, "-y", "-i", str(mp4), "-vf",
                        "fps=15,scale=480:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
                        gif], capture_output=True)
        res["gif"] = gif
    if frames >= 20:
        for frac, nm in [(0.22, "f1"), (0.55, "f2"), (0.80, "f3")]:
            idx = int(round(frac * (frames - 1)))
            p = str(out.parent / ("%s_%s.png" % (out.name, nm)))
            Image.open(png / ("f_%05d.png" % idx)).save(p)
            res[nm] = p
        if sheet:
            # 联系表：12 帧
            idxs = [int(round(k * (frames - 1) / 11.0)) for k in range(12)]
            cols, rows, w, h = 4, 3, 480, 270
            sh = Image.new("RGB", (cols * w, rows * h + 20), (6, 7, 10)); dr = ImageDraw.Draw(sh)
            for k, idx in enumerate(idxs):
                im = Image.open(png / ("f_%05d.png" % idx)).convert("RGB").resize((w, h))
                x = (k % cols) * w; y = (k // cols) * h + 16
                sh.paste(im, (x, y)); dr.text((x + 6, y - 14), "t=%.2fs" % (idx / fps), fill=(255, 220, 120))
            sp = str(out) + "_sheet.png"; sh.save(sp); res["sheet"] = sp
        shutil.rmtree(png, ignore_errors=True)
        shutil.rmtree(raw, ignore_errors=True)
    if verbose:
        print("  总 %.1fs" % (time.time() - t_start))
    return res
