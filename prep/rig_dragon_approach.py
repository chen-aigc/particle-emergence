# -*- coding: utf-8 -*-
"""龙 · v6 迎面游来（骨架转头看镜头 + 沿脊椎游动 + 位移靠近）
  · rig: work/dragon/rig.npz（auto_rig.py 自动生成：25 脊椎关节 + 4 腿链，top-4 蒙皮权重）
  · 每帧：脊柱骨链 FK（沿脊椎行进波：面内 Rz + 侧向 Ry）+ 线性混合蒙皮（LBS）逐粒变形 → 临时 PTC1
          → particle_render_path.exe（--path 位移飞行/切线俯仰）→ grade → 星空 → PNG
  · 不再用 renderer 的 --swim 位移技巧（那是纯位移；这里是真的骨骼旋转带动身体）
  用法：python prep/rig_dragon_flight.py [--frames 180]
"""
import argparse, json, math, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
EXE = ROOT / "render" / "particle_render_path.exe"
BIN = ROOT / "shots" / "dragon" / "dragon_5m_flight.bin"
RIG = ROOT / "work" / "dragon" / "rig.npz"
F = (1080 / 2) / math.tan(math.radians(12.0))
SK = F / 2.4
DIST = 3.4
# v6 迎面游来：骨架转头看镜头（头/颈绕 Y 累积 yaw 到 HEAD_YAW，往 s 大处衰减回 0 → 身体保持侧视 S 形）
HEAD_END = 0.30                          # s < 0.30 的头/颈段参与转头
HYAW0, HYAW_AMP, HYAW_CYC, HYAW_PH = -64.0, -9.0, 0.85, 0.25   # 头朝镜头 ~64°（3/4 正脸），左右轻摆
# 行波（骨骼角度）沿脊椎
AMP, AMPZ, K, CYC, WHIP = 0.50, 0.36, 1.30, 2.0, 1.10
ROOT_BOB, ROOT_BOB_CYC = 0.02, 1.0
# 整体位移：由远及近（Z）+ 轻微游移
TX0, TXAMP, TXCYC, TXPH = -0.02, 0.12, 0.80, 0.55
TY0, TYAMP, TYCYC, TYPH = 0.00, 0.09, 0.95, 0.15
TZ0, TZ1 = -0.45, 0.22
CAM_DIST, CAM_PITCH = 3.2, -4.0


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
    b[:40] = rng.uniform(0.45, 0.9, 40)
    cols = np.where(rng.random(n)[:, None] < 0.72, np.array([0.82, 0.90, 1.0], np.float32),
                    np.where(rng.random(n)[:, None] < 0.85, np.array([1.0, 0.93, 0.82], np.float32), np.array([1.0, 0.82, 0.90], np.float32))).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for i in range(n):
        sig = 0.55 + 1.2 * b[i] + (0.6 if b[i] > 0.45 else 0)
        rad = int(math.ceil(3.2 * sig)) + 1
        x0, x1 = max(0, int(xs[i]) - rad), min(W, int(xs[i]) + rad + 1)
        y0, y1 = max(0, int(ys[i]) - rad), min(H, int(ys[i]) + rad + 1)
        if x1 <= x0 or y1 <= y0: continue
        g = np.exp(-(((xx[y0:y1, x0:x1] - xs[i]) ** 2 + (yy[y0:y1, x0:x1] - ys[i]) ** 2) / (2 * sig * sig))).astype(np.float32)
        img[y0:y1, x0:x1] += g[..., None] * (cols[i] * b[i] * 1.4)
    return np.clip(img, 0, 1)


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], np.float64)


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], np.float64)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=180)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", default=str(ROOT / "out" / "dragon_flight_v6"))
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--stars", type=int, default=1)
    a = ap.parse_args(argv)
    out = Path(a.out)
    raw = out.parent / "_rigf7_raw"; png = out.parent / "_rigf7_png"; tmpbin = out.parent / "_rigf7_tmp.bin"
    for d in (raw, png):
        if d.exists(): shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    stars = make_stars() if a.stars else None
    t_start = time.time()

    # ---------- load rig & cloud ----------
    r = np.load(RIG)
    J = r["joints"].astype(np.float64)          # centered frame, nose -x
    parent = r["parent"].astype(int)
    NS = int(r["nspine"]); NJ = len(J)
    widx = r["widx"].astype(np.int32); wwt = r["wwt"].astype(np.float32)
    ctr = r["ctr"].astype(np.float32)
    flip = np.array([-1, 1, -1], np.float64)
    Jf = J * flip                                # flight cloud frame: nose +x
    dvec = np.zeros_like(Jf)
    for i in range(1, NJ): dvec[i] = Jf[i] - Jf[parent[i]]

    d = np.load(ROOT / "work" / "dragon" / "mesh_data.npz")
    Pv = (d["P"] - ctr) * flip                   # mesh verts in flight frame
    tree = cKDTree(Pv)
    import struct
    N = int(struct.unpack("<5I", open(BIN, "rb").read(24)[4:24])[1])
    pos_mm = np.memmap(BIN, dtype=np.float32, mode="r", offset=24, shape=(N, 3))
    col_mm = np.memmap(BIN, dtype=np.uint8, mode="r", offset=24 + 12 * N, shape=(N, 3))
    sz_mm = np.memmap(BIN, dtype=np.float32, mode="r", offset=24 + 15 * N, shape=(N,))
    col = np.asarray(col_mm); sz = np.asarray(sz_mm)
    print("  cloud N=%d  rig %d joints (%d spine + %d legs)" % (N, NJ, NS, NJ - NS))
    # per-particle weights = nearest mesh vertex's weights
    t0 = time.time()
    pw_idx = np.empty((N, 4), np.int32); pw_w = np.empty((N, 4), np.float32)
    CH = 1_000_000
    for s0 in range(0, N, CH):
        s1 = min(N, s0 + CH)
        _, vi = tree.query(np.asarray(pos_mm[s0:s1]), k=1, workers=-1)
        pw_idx[s0:s1] = widx[vi]; pw_w[s0:s1] = wwt[vi]
    # 尾迹粒子（最后 trail 个）不接触网格：直接绑到尾尖骨，避免最近邻错绑到腿/身体
    ntrail = json.loads(Path(str(BIN).replace(".bin", ".json")).read_text(encoding="utf-8")).get("trail", 0)
    if ntrail > 0:
        pw_idx[N - ntrail:] = NS - 1; pw_w[N - ntrail:] = 0.0; pw_w[N - ntrail:, 0] = 1.0
    print("  particle weights via KD-tree: %.1fs (trail %d -> tail bone)" % (time.time() - t0, ntrail))

    si = np.linspace(0, 1, NS)
    wgt = si ** WHIP
    Jf32 = Jf.astype(np.float32)

    def pose(t):
        ph = 2 * math.pi * (K * si - CYC * t)
        A = AMP * wgt * np.sin(ph)               # 面内（绕 Z）累积角
        B = AMPZ * wgt * np.sin(ph + math.pi / 2)  # 侧向（绕 Y）累积角
        dA = np.diff(A, prepend=0.0)
        dB = np.diff(B, prepend=0.0)
        # 头/颈累积 yaw：s=0 → H=hyaw；s>=HEAD_END → 0；余弦衰减
        hyaw = math.radians(HYAW0 + HYAW_AMP * math.sin(2 * math.pi * (HYAW_CYC * t + HYAW_PH)))
        g = np.where(si < HEAD_END, 0.5 * (1 + np.cos(math.pi * np.clip(si / HEAD_END, 0, 1))), 0.0)
        Hc = hyaw * g
        dH = np.diff(Hc, prepend=0.0); dH[0] = Hc[0]
        Q = np.zeros((NJ, 3, 3)); Q[:NS] = np.array([ry(dB[i] + dH[i]) @ rz(dA[i]) for i in range(NS)])
        Q[NS:] = np.eye(3)
        Rg = np.zeros((NJ, 3, 3)); X = np.zeros((NJ, 3))
        Rg[0] = Q[0]; X[0] = Jf[0] + np.array([0.0, ROOT_BOB * math.sin(2 * math.pi * ROOT_BOB_CYC * t), 0.0])
        for i in range(1, NJ):
            p = parent[i]
            Rg[i] = Rg[p] @ Q[i] if i < NS else Rg[p]
            X[i] = X[p] + Rg[p] @ dvec[i]
        return Rg, X

    def skin(Rg, X, pos):
        out = np.empty_like(pos)
        Rg32 = Rg.astype(np.float32); X32 = X.astype(np.float32)
        for s0 in range(0, len(pos), CH):
            s1 = min(len(pos), s0 + CH)
            p = pos[s0:s1]; acc = np.zeros_like(p)
            for k in range(4):
                idx = pw_idx[s0:s1, k]; w = pw_w[s0:s1, k]
                Rk = Rg32[idx]
                v = p - Jf32[idx]
                q = np.einsum("nij,nj->ni", Rk, v) + X32[idx]
                acc += w[:, None] * q
            out[s0:s1] = acc
        return out

    # ---------- frames ----------
    for i in range(int(a.frames)):
        t = i / float(max(1, a.frames - 1))
        Rg, X = pose(t)
        pos = skin(Rg, X, np.asarray(pos_mm))
        # 整体位移：由远及近 + 游移
        tx = TX0 + TXAMP * math.sin(2 * math.pi * (TXCYC * t + TXPH))
        ty = TY0 + TYAMP * math.sin(2 * math.pi * (TYCYC * t + TYPH))
        tz = TZ0 + (TZ1 - TZ0) * t
        pos[:, 0] += tx; pos[:, 1] += ty; pos[:, 2] += tz
        with open(tmpbin, "wb") as f:
            f.write(b"PTC1"); f.write(np.array([1, N, 0, 0, 0], np.uint32).tobytes())
            pos.astype(np.float32).tofile(f); col.tofile(f); sz.tofile(f)
        depth = CAM_DIST - tz
        sc = F / depth
        ex = 0.0012 * 40 * (sc / SK) ** 2 * 0.95
        ppm = raw / ("r_%05d.ppm" % i)
        cmd = [str(EXE), "--input", str(tmpbin), "--out", str(ppm),
               "--width", "1920", "--height", "1080", "--dist", "%.2f" % CAM_DIST, "--fov", "24",
               "--yaw", "0", "--pitch", "%.1f" % CAM_PITCH, "--target-y", "0",
               "--anim", "0", "--t", "0",
               "--exposure", "%.6f" % ex, "--bloom", "0.10", "--bloom-thresh", "0.45",
               "--ambient", "0.001,0.001,0.002", "--threads", str(a.threads), "--quiet"]
        rr = subprocess.run(cmd, capture_output=True, text=True)
        if rr.returncode != 0:
            print("frame %d fail: %s" % (i, rr.stderr[:300])); return 1
        arr = np.asarray(Image.open(ppm).convert("RGB")).astype(np.float32) / 255.0
        g = grade(arr)
        if stars is not None:
            g = 1.0 - (1.0 - g) * (1.0 - stars)
        Image.fromarray((np.clip(g, 0, 1) * 255).astype(np.uint8)).save(png / ("f_%05d.png" % i))
        ppm.unlink()
        if i % 15 == 0 or i == a.frames - 1:
            print("  frame %3d/%d  (%.1fs)" % (i, a.frames, time.time() - t_start), flush=True)
    if tmpbin.exists(): tmpbin.unlink()
    print("  渲染+蒙皮+调色 %d 帧 %.1fs" % (a.frames, time.time() - t_start))
    ff = shutil.which("ffmpeg") or "ffmpeg"
    mp4 = out.with_suffix(".mp4")
    rr = subprocess.run([ff, "-y", "-framerate", str(a.fps), "-i", str(png / "f_%05d.png"),
                         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                         "-movflags", "+faststart", str(mp4)], capture_output=True, text=True)
    if rr.returncode != 0:
        print(rr.stderr[-300:]); return 1
    print("  → %s %.1f MB" % (mp4.name, mp4.stat().st_size / 1048576))
    subprocess.run([ff, "-y", "-i", str(mp4), "-vf",
                    "fps=15,scale=480:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
                    str(out) + "_preview.gif"], capture_output=True)
    for frac, nm in [(0.22, "f1"), (0.55, "f2"), (0.80, "f3")]:
        idx = int(round(frac * (a.frames - 1)))
        Image.open(png / ("f_%05d.png" % idx)).save(out.parent / ("%s_%s.png" % (out.name, nm)))
    if a.frames >= 30:
        shutil.rmtree(png, ignore_errors=True)
    print("  gif + stills ok (总 %.1fs)" % (time.time() - t_start))
    return 0


if __name__ == "__main__":
    sys.exit(main())
