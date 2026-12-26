# -*- coding: utf-8 -*-
"""鲸鱼粒子 · 原视频动作驱动（v2：鲸鱼区域用稠密光流 + 背景用整体仿射；更干净）。

做法：
  1. 读原视频 → 缩到 960×540；用第 0 帧找出「鲸鱼 + 金色粒子带」的软权重 w（连通域过滤星点 → 闭运算 → 膨胀 → 高斯羽化）
  2. 相邻帧 Farneback 稠密光流（灰帧高斯模糊 σ2 + 窗口 27 + 光流平滑 σ1.8）：
       · 鲸鱼区域（w>0）：累积稠密位移场 D_k(p) = D_{k-1} + flow_k(p + D_{k-1})
       · 背景（w≈0）：每帧在背景采样点上稳健拟合仿射流 flow ≈ M·p + t，再合成累积仿射 (L_k, c_k)
     两类位移场都做 3 帧时间平滑
  3. 基础粒子云（16M，来自视频第 0 帧整幅粒子化）→ 每个输出帧（120 帧 / 4.0s / 30fps）：
       位移 = w · 稠密位移 + (1-w) · 仿射位移（按基础像素位置的 w 混合；星尘/bokeh 一律用仿射）
       粒子位置 = 基础位置 + 位移（960 像素 → ×2 → 1080p 像素 → ×K 世界）
       颜色 = 基础色 × (原视频对应帧在粒子新位置的像素色 / 第 0 帧原位置色)，twinkle 0.26
  4. 每帧写临时 PTC1 → particle_render.exe（--anim 0，相机固定 dist 3.6 与生成器对齐）→ 帧 → ffmpeg 编码

用法：
    python prep/render_whale_flow.py --only 0,30,60,90,119 --outdir work/whale_particle_test/flow_test2   # 检查帧
    python prep/render_whale_flow.py                                                                     # 全量 120 帧 + 编码
"""
import argparse
import glob
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import map_coordinates

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WF, HF = 960, 540                    # 光流计算分辨率
OUT_W, OUT_H = 1920, 1080
F = (OUT_H * 0.5) / np.tan(np.deg2rad(24.0 * 0.5))
DIST = 3.6
K = DIST / F                         # world / pixel(1080p)


def find_tool(name):
    exe = shutil.which(name) or shutil.which(name + ".exe")
    if exe:
        return exe
    pat = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "*", "*", "bin", name + ".exe")
    m = glob.glob(pat)
    return m[0] if m else name


def read_ptc1(path):
    with open(path, "rb") as f:
        magic = f.read(4)
        assert magic == b"PTC1", magic
        ver, n, a2, a3, a4 = struct.unpack("<5I", f.read(20))
        pos = np.fromfile(f, dtype=np.float32, count=n * 3).reshape(n, 3)
        col = np.fromfile(f, dtype=np.uint8, count=n * 3).reshape(n, 3)
        size = np.fromfile(f, dtype=np.float32, count=n)
    return pos, col, size


def write_ptc1(path, pos, col, size):
    n = pos.shape[0]
    with open(path, "wb") as f:
        f.write(b"PTC1")
        f.write(struct.pack("<5I", 1, n, 0, 0, 0))
        pos.astype(np.float32, copy=False).tofile(f)
        col.astype(np.uint8, copy=False).tofile(f)
        size.astype(np.float32, copy=False).tofile(f)


def load_video(path):
    cap = cv2.VideoCapture(str(path))
    rgbs = []
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        rgb = cv2.resize(rgb, (WF, HF), interpolation=cv2.INTER_AREA)
        rgbs.append(rgb)
    cap.release()
    return np.stack(rgbs)            # (K, HF, WF, 3) uint8


def make_whale_weight(frame0):
    """第 0 帧 → 鲸鱼 + 金色粒子带的软权重（0=背景，1=鲸鱼区域）。"""
    f = frame0.astype(np.float32) / 255.0
    R, G, B = f[..., 0], f[..., 1], f[..., 2]
    lum = 0.2126 * R + 0.7152 * G + 0.0722 * B
    # 只认「亮」的蓝/金（暗蓝星云不算鲸鱼；星点靠连通域面积过滤）
    blue = (B > 0.42) & (B > R * 1.12) & (lum > 0.22)
    bright = lum > 0.34
    gold = (R > 0.42) & (R > B * 1.15) & (G > 0.30)
    m = (blue | bright | gold).astype(np.uint8)
    num, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    keep = np.zeros_like(m)
    for i in range(1, num):
        if int(stats[i, cv2.CC_STAT_AREA]) >= 300:     # 丢掉星点/噪点小连通域
            keep[lab == i] = 1
    k1 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    keep = cv2.morphologyEx(keep, cv2.MORPH_CLOSE, k1, iterations=1)
    k2 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))
    keep = cv2.dilate(keep, k2, iterations=1)
    w = cv2.GaussianBlur(keep.astype(np.float32), (0, 0), 9.0)
    w = np.clip(w, 0, 1)
    print("  鲸鱼区域：原始亮/蓝/金 %.1f%% → 连通域过滤 %.1f%% → 扩边 %.1f%%（w>0.5 占 %.1f%%）" % (
        m.mean() * 100, (keep > 0).mean() * 100, keep.mean() * 100, (w > 0.5).mean() * 100))
    return w


def accumulate_flow(frames, wmap, cache_path, use_cache=True):
    """返回 D(稠密累积位移), Ls/cs(背景累积仿射)。960 空间 px。"""
    Kf = len(frames)
    if use_cache and cache_path.exists():
        try:
            z = np.load(cache_path)
            D = z["D"].astype(np.float32)
            Ls = z["Ls"].astype(np.float32)
            cs = z["cs"].astype(np.float32)
            if D.shape[0] == Kf and Ls.shape[0] == Kf:
                print("  光流缓存命中：%s" % cache_path.name)
                return D, Ls, cs
        except Exception:  # noqa: BLE001
            pass
    grays = [cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), (0, 0), 2.0) for f in frames]
    gy, gx = np.mgrid[0:HF, 0:WF].astype(np.float32)
    D = np.zeros((Kf, HF, WF, 2), dtype=np.float32)
    Ls = np.zeros((Kf, 2, 2), dtype=np.float64)
    cs = np.zeros((Kf, 2), dtype=np.float64)
    prev = np.zeros((HF, WF, 2), dtype=np.float32)
    L = np.zeros((2, 2), np.float64)
    c = np.zeros(2, np.float64)
    # 背景采样点（w<0.05，步长 6）
    bys, bxs = np.nonzero(wmap < 0.05)
    sel = np.arange(0, len(bxs), 6)
    bx = bxs[sel].astype(np.float64)
    by = bys[sel].astype(np.float64)
    P = np.stack([bx, by, np.ones(len(bx))], axis=1)         # (Nb,3)
    t0 = time.time()
    for k in range(1, Kf):
        flow = cv2.calcOpticalFlowFarneback(grays[k - 1], grays[k], None, 0.5, 4, 27, 3, 7, 1.5, 0)
        flow[..., 0] = cv2.GaussianBlur(flow[..., 0], (0, 0), 2.6)
        flow[..., 1] = cv2.GaussianBlur(flow[..., 1], (0, 0), 2.6)
        # ---- 背景：稳健拟合仿射流 ----
        fx_s = flow[bys[sel], bxs[sel], 0].astype(np.float64)
        fy_s = flow[bys[sel], bxs[sel], 1].astype(np.float64)
        use = np.ones(len(bx), bool)
        cx = cy = None
        for _ in range(2):
            cx, *_ = np.linalg.lstsq(P[use], fx_s[use], rcond=None)
            cy, *_ = np.linalg.lstsq(P[use], fy_s[use], rcond=None)
            res = np.hypot(fx_s - P @ cx, fy_s - P @ cy)
            thr = max(0.4, float(np.percentile(res[use], 92)) * 2.2)
            use = res < thr
        M = np.array([[cx[0], cx[1]], [cy[0], cy[1]]], np.float64)
        t = np.array([cx[2], cy[2]], np.float64)
        L = L + M + M @ L
        c = c + M @ c + t
        Ls[k] = L
        cs[k] = c
        # ---- 稠密：累积位移场 ----
        xs = gx + prev[..., 0]
        ys = gy + prev[..., 1]
        fx = map_coordinates(flow[..., 0], [ys, xs], order=1, mode="nearest").astype(np.float32)
        fy = map_coordinates(flow[..., 1], [ys, xs], order=1, mode="nearest").astype(np.float32)
        prev = prev + np.stack([fx, fy], axis=-1)
        mag = np.hypot(prev[..., 0], prev[..., 1])
        lim = 95.0
        over = mag > lim
        if over.any():
            prev[over] *= (lim / mag[over])[:, None]
        D[k] = prev
        if k % 24 == 0:
            print("    flow %d/%d  %.1fs  bg-inlier %d/%d" % (k, Kf - 1, time.time() - t0, int(use.sum()), len(use)))
    if Kf >= 3:
        Ds = D.copy()
        Ds[1:-1] = (D[:-2] + D[1:-1] + D[2:]) / 3.0
        D = Ds
        Ls2 = Ls.copy()
        Ls2[1:-1] = (Ls[:-2] + Ls[1:-1] + Ls[2:]) / 3.0
        Ls = Ls2
        cs2 = cs.copy()
        cs2[1:-1] = (cs[:-2] + cs[1:-1] + cs[2:]) / 3.0
        cs = cs2
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(cache_path, D=D.astype(np.float16), Ls=Ls.astype(np.float32), cs=cs.astype(np.float32))
        print("  位移场缓存 → %s（%.1fs）" % (cache_path.name, time.time() - t0))
    except Exception as exc:  # noqa: BLE001
        print("  cache 写失败：", exc)
    return D, Ls.astype(np.float32), cs.astype(np.float32)


def hash01(v):
    """和渲染器同款确定性哈希（uint32 输入 → [0,1)）。"""
    v = (v.astype(np.uint64) * 747796405 + 2891336453) & 0xFFFFFFFF
    v = (((v >> ((v >> 28) + 4)) ^ v) * 277803737) & 0xFFFFFFFF
    v = ((v >> 22) ^ v) & 0xFFFFFFFF
    return (v & 0xFFFFFF).astype(np.float32) / 16777216.0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "out" / "ai_ai1226165128ead.mp4"))
    ap.add_argument("--bin", default=str(ROOT / "shots" / "whale_particle" / "whale_16m.bin"))
    ap.add_argument("--frames", type=int, default=120, help="输出帧数（30fps → 4.0s）")
    ap.add_argument("--outdir", default=str(ROOT / "out" / "whale_particle" / "frames"))
    ap.add_argument("--out", default=str(ROOT / "out" / "whale_particle.mp4"))
    ap.add_argument("--only", default="", help="只渲这些帧号（逗号分隔；用于检查）")
    ap.add_argument("--no-encode", action="store_true")
    ap.add_argument("--exposure", default="0.36")
    ap.add_argument("--bloom", default="0.03")
    ap.add_argument("--bloom-thresh", default="0.9")
    ap.add_argument("--ambient", default="0.0008,0.0016,0.003")
    ap.add_argument("--twinkle", type=float, default=0.26)
    ap.add_argument("--threads", default="16")
    ap.add_argument("--flow-cache", default=str(ROOT / "work" / "whale_particle_test" / "flow_D_960_v5.npz"))
    ap.add_argument("--no-flow-cache", action="store_true")
    ap.add_argument("--pure-dense", action="store_true", help="关闭背景仿射（全部用稠密光流 = v1 行为）")
    args = ap.parse_args(argv)

    t_all = time.time()
    print("读取原视频 → %dx%d ..." % (WF, HF))
    frames = load_video(args.src)
    Kf = len(frames)
    print("  帧数 %d（%.2fs @ 24 fps）" % (Kf, Kf / 24.0))

    wmap = make_whale_weight(frames[0])
    D, Ls, cs = accumulate_flow(frames, wmap, Path(args.flow_cache), use_cache=not args.no_flow_cache)
    if args.pure_dense:
        Ls[:] = 0.0
        cs[:] = 0.0
        wmap[:] = 1.0

    print("读取基础点云 %s ..." % Path(args.bin).name)
    pos0, col0, size = read_ptc1(args.bin)
    N = pos0.shape[0]
    print("  N=%d" % N)

    # 基础像素坐标（1080p 像素；生成器 DIST=3.6 口径）→ 960 空间 (u, v)
    px = pos0[:, 0] / K + OUT_W * 0.5
    py = OUT_H * 0.5 - pos0[:, 1] / K
    u_raw = (px * 0.5).astype(np.float32)
    v_raw = (py * 0.5).astype(np.float32)
    u = np.clip(u_raw, 0, WF - 1.001)
    v = np.clip(v_raw, 0, HF - 1.001)
    del px, py
    u0 = np.floor(u).astype(np.int32)
    v0 = np.floor(v).astype(np.int32)
    fu = (u - u0).astype(np.float32)
    fv = (v - v0).astype(np.float32)
    idx00 = (v0 * WF + u0).astype(np.int64)
    idx10 = idx00 + 1
    idx01 = idx00 + WF
    idx11 = idx01 + 1
    w00 = ((1 - fu) * (1 - fv)).astype(np.float32)
    w10 = (fu * (1 - fv)).astype(np.float32)
    w01 = ((1 - fu) * fv).astype(np.float32)
    w11 = (fu * fv).astype(np.float32)

    # 每粒的鲸鱼权重 w_i：先按像素位置双线性取 wmap；星尘/bokeh 组强制 0（只用背景仿射）
    wflat = wmap.reshape(-1).astype(np.float32)
    w_i = wflat[idx00] * w00 + wflat[idx10] * w10 + wflat[idx01] * w01 + wflat[idx11] * w11
    groups_json = Path(args.bin).with_suffix(".json")
    if groups_json.exists():
        try:
            gj = json.loads(groups_json.read_text(encoding="utf-8")).get("groups") or {}
            n_extra = int(gj.get("dust", 0)) + int(gj.get("bokeh", 0))
            if 0 < n_extra <= N:
                w_i[N - n_extra:] = 0.0
                print("  星尘/bokeh %d 粒 → 纯背景仿射；其余 %d 粒按鲸鱼权重混合（w>0.5 的占比 %.1f%%）" % (
                    n_extra, N - n_extra, (w_i > 0.5).mean() * 100))
        except Exception:  # noqa: BLE001
            pass
    w_i = w_i.astype(np.float32)

    # 基础颜色（视频第 0 帧在粒子原始位置的颜色，960 空间采样）
    iu0 = np.clip(np.rint(u).astype(np.int32), 0, WF - 1)
    iv0 = np.clip(np.rint(v).astype(np.int32), 0, HF - 1)
    c_base = frames[0][iv0, iu0].astype(np.float32)
    del iu0, iv0
    tw_phase = hash01(np.arange(N, dtype=np.uint32) * np.uint32(3) + np.uint32(23))
    base_col_f = col0.astype(np.float32)
    vz = pos0[:, 2].copy()
    base_xy = pos0[:, :2].copy()
    del pos0, col0

    exe = str(ROOT / "render" / "particle_render.exe")
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    tmp_bin = ROOT / "work" / "whale_particle_test" / "_flow_tmp.bin"
    tmp_bin.parent.mkdir(parents=True, exist_ok=True)

    n_out = args.frames
    only = [int(x) for x in args.only.split(",") if x.strip() != ""] if args.only else list(range(n_out))
    render_args = [exe, "--width", str(OUT_W), "--height", str(OUT_H), "--anim", "0",
                   "--dist", "3.6", "--fov", "24", "--yaw", "0", "--pitch", "0",
                   "--exposure", args.exposure, "--bloom", args.bloom, "--bloom-thresh", args.bloom_thresh,
                   "--ambient", args.ambient, "--threads", args.threads, "--quiet"]
    Dflat = D.reshape(Kf, -1, 2)

    def blended(k):
        dxd = Dflat[k, idx00, 0] * w00 + Dflat[k, idx10, 0] * w10 + Dflat[k, idx01, 0] * w01 + Dflat[k, idx11, 0] * w11
        dyd = Dflat[k, idx00, 1] * w00 + Dflat[k, idx10, 1] * w10 + Dflat[k, idx01, 1] * w01 + Dflat[k, idx11, 1] * w11
        Lk = Ls[k]
        ck = cs[k]
        ax = Lk[0, 0] * u_raw + Lk[0, 1] * v_raw + ck[0]
        ay = Lk[1, 0] * u_raw + Lk[1, 1] * v_raw + ck[1]
        ax = np.clip(ax, -120.0, 120.0)
        ay = np.clip(ay, -120.0, 120.0)
        return w_i * dxd + (1.0 - w_i) * ax, w_i * dyd + (1.0 - w_i) * ay

    t0 = time.time()
    done = 0
    for i in only:
        t = i / max(1, n_out - 1)
        ts = t * (Kf - 1)
        k0 = int(math.floor(ts))
        k1 = min(Kf - 1, k0 + 1)
        a = ts - k0
        dxa, dya = blended(k0)
        if a > 1e-4 and k1 != k0:
            dxb, dyb = blended(k1)
            dxs = dxa * (1 - a) + dxb * a
            dys = dya * (1 - a) + dyb * a
        else:
            dxs, dys = dxa, dya
        # 960 空间位移 → 1080p 像素（×2）→ 世界（K）
        pos = np.empty((N, 3), dtype=np.float32)
        pos[:, 0] = base_xy[:, 0] + dxs * 2.0 * K
        pos[:, 1] = base_xy[:, 1] - dys * 2.0 * K
        pos[:, 2] = vz
        kc = k0 if a < 0.5 else k1
        ui = np.clip(np.rint(u + dxs).astype(np.int32), 0, WF - 1)
        vi = np.clip(np.rint(v + dys).astype(np.int32), 0, HF - 1)
        c_new = frames[kc][vi, ui].astype(np.float32)
        ratio = np.clip((c_new + 10.0) / (c_base + 10.0), 0.45, 2.2)
        col = base_col_f * ratio
        if args.twinkle > 0:
            tw = 1.0 - args.twinkle + args.twinkle * np.sin(6.2831853 * (3.2 * t + tw_phase))
            col *= tw[:, None]
        col = np.clip(col, 0, 255).astype(np.uint8)
        write_ptc1(tmp_bin, pos, col, size)
        frame_path = outdir / ("f_%05d.ppm" % i)
        r = subprocess.run(render_args + ["--input", str(tmp_bin), "--out", str(frame_path), "--t", "%.5f" % t],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print("  frame %d render failed: %s" % (i, (r.stderr or r.stdout)[-200:]))
            return 1
        done += 1
        if done % 10 == 0 or done == len(only):
            print("  frame %d/%d  %.1fs" % (i + 1, n_out, time.time() - t0))

    tmp_bin.unlink(missing_ok=True)
    if args.no_encode or args.only:
        print("完成检查帧：%d 帧 → %s（%.1fs）" % (done, outdir, time.time() - t0))
        return 0
    ff = find_tool("ffmpeg")
    outp = Path(args.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ff, "-y", "-framerate", "30", "-i", str(outdir / "f_%05d.ppm"), "-c:v", "libx264", "-preset", "slow",
           "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(outp)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print("ffmpeg 编码失败：", (r.stderr or "")[-400:])
        return 1
    print("编码 → %s（%.1f MB）｜总耗时 %.1fs" % (outp, outp.stat().st_size / 1048576, time.time() - t_all))
    return 0


if __name__ == "__main__":
    sys.exit(main())
