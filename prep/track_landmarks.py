# -*- coding: utf-8 -*-
"""真实坐标 HUD 的数据源：从点云里挑「真实粒子」当地标 → 复刻渲染器同款变换 → 每帧投影。

对每个地标粒子（index 指向 PTC1 点云里的某粒）：
    gather(ee) → 绕 Y 差速自转(spin) → 大爆炸过冲/冲击环(os,re) → 相机 yaw/pitch/dist → 屏幕 (sx,sy)
与 render/particle_render.cpp 中的公式逐项一致（参数读 shots/manifest.json 的 render 数组）。

输出：out/truth_<shot>.json
    landmarks: [{id,name,idx,target:[x,y,z], per_frame:[{x,z,r,sx,sy,on,edge,ready}]}]
    blips:     [{idx,target, per_frame:[{a,rr}]}]      # 雷达：6 颗真实亮点在银盘平面的极角/半径
    params:    全部参数（便于核对）

用法：python prep/track_landmarks.py --shot galaxy100m
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots"
OUT = ROOT / "out"

R_MIN, R_MAX = 0.05, 1.06
N_ARMS, ARM_K = 3, 2.05


def wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def get_params(shot):
    m = json.loads((SHOTS / "manifest.json").read_text(encoding="utf-8"))
    s = [x for x in m["shots"] if x["name"] == shot][0]
    r = s["render"]

    def g(k, default):
        return float(r[r.index(k) + 1]) if k in r else default

    P = dict(
        dist=g("--dist", 3.4), dist1=g("--dist1", 2.4),
        yaw=g("--yaw", -8), yaw1=g("--yaw1", 6),
        pitch=g("--pitch", -30), pitch1=g("--pitch1", -42),
        targetY=g("--target-y", 0.02), fovY=g("--fov", 24),
        spin=g("--spin", 2.2), spinDiff=g("--spin-diff", 0.5),
        charge=g("--charge", 0.10), bang=g("--bang", 0.32), bangRing=g("--bang-ring", 0.8),
        frames=int(s["frames"]), seconds=float(s["seconds"]), W=1920, H=1080,
    )
    return P, s


def scan_landmarks(shot, P):
    """扫点云挑地标：core / arm1 / arm2 / halo / 6 个 radar blips。"""
    binp = SHOTS / "galaxy" / {
        "galaxy100m": "galaxy_100m.bin", "galaxy200m": "galaxy_200m.bin", "galaxy500m": "galaxy_500m.bin",
    }[shot]
    hdr = np.fromfile(binp, dtype=np.uint32, count=6, offset=4)
    N = int(hdr[1])
    pos = np.memmap(binp, dtype=np.float32, mode="r", offset=24, shape=(N, 3))
    col = np.memmap(binp, dtype=np.uint8, mode="r", offset=24 + N * 12, shape=(N, 3))
    size = np.memmap(binp, dtype=np.float32, mode="r", offset=24 + N * 15, shape=(N,))
    CH = 10_000_000
    t0 = time.time()
    best = {k: (-1.0, -1, None) for k in ("core", "arm1", "arm2", "halo")}
    cand = []  # (metric, idx, theta0, r)
    for s in range(0, N, CH):
        e = min(N, s + CH)
        x = np.asarray(pos[s:e, 0], dtype=np.float32)
        z = np.asarray(pos[s:e, 2], dtype=np.float32)
        sz = np.asarray(size[s:e], dtype=np.float32)
        c = np.asarray(col[s:e], dtype=np.float32)
        metric = c.sum(axis=1) * sz
        r = np.sqrt(x * x + z * z)
        th = np.arctan2(z, x)
        base = ARM_K * np.log(np.maximum(r, 1e-3) / R_MIN)
        arm = np.mod(np.rint((th - base) / (2 * np.pi / N_ARMS)).astype(np.int32), N_ARMS)
        dth = wrap(th - (arm * (2 * np.pi / N_ARMS) + base))
        # 半径带避开三层冲击环（.60/.80/.92 ± σ）且选在动画全程基本不出画的臂段
        masks = {
            "core": (r < 0.025) & (sz > 1.0),
            "arm1": (r >= 0.68) & (r <= 0.74) & (arm == 0) & (np.abs(dth) < 0.10),
            "arm2": (r >= 0.66) & (r <= 0.72) & (arm == 1) & (np.abs(dth) < 0.10),
            "halo": (r >= 0.84) & (r <= 0.90) & (arm == 0) & (np.abs(dth) < 0.10),
        }
        for k, mk in masks.items():
            if not mk.any():
                continue
            ii = np.flatnonzero(mk)
            mm = metric[ii]
            j = int(np.argmax(mm))
            if mm[j] > best[k][0]:
                gi = s + int(ii[j])
                best[k] = (float(mm[j]), gi, (float(pos[gi, 0]), float(pos[gi, 1]), float(pos[gi, 2])))
        # radar 候选：臂上较亮的
        mk = (r >= 0.35) & (r <= 0.88) & (np.abs(dth) < 0.08)
        if mk.any():
            ii = np.flatnonzero(mk)
            mm = metric[ii]
            top = ii[np.argsort(mm)[-40:]]
            for gi0 in top:
                gi = s + int(gi0)
                cand.append((float(metric[gi0]), gi, float(th[gi0]), float(r[gi0])))
        if (s // CH) % 10 == 0:
            print("    scan %d/%d  (%.1fs)" % (e, N, time.time() - t0), flush=True)
    # 6 个 blip：按亮度降序，角度尽量分散
    cand.sort(key=lambda t: -t[0])
    picks = []
    for m, idx, th, r in cand:
        if all(abs(wrap(th - p[2])) > 0.75 for p in picks):
            picks.append((m, idx, th, r))
        if len(picks) >= 6:
            break
    print("  扫描 %.1fs；地标：core idx=%d  arm1=%d  arm2=%d  halo=%d  blips=%s" % (
        time.time() - t0, best["core"][1], best["arm1"][1], best["arm2"][1], best["halo"][1], [p[1] for p in picks]))
    return N, best, picks


def transform(targets, t, P):
    """复刻 particle_render.cpp：targets (n,3) f64 → 每帧 x,z,r(盘面), sx,sy, depth。"""
    x0 = targets[:, 0].copy(); y0 = targets[:, 1].copy(); z0 = targets[:, 2].copy()
    tA = (t - P["charge"]) / (1.0 - P["charge"])
    tA = min(1.0, max(0.0, tA))
    ee = 1.0 - (1.0 - tA) ** 3
    x = x0 * ee
    z = z0 * ee
    yw = 0.02 + (y0 - 0.02) * ee            # scatter=0 → sy0 = 0.02
    # spin（差速）
    rr = np.sqrt(x * x + z * z)
    ff = 1.0 + P["spinDiff"] * (1.0 - rr / 1.15)
    ff = np.maximum(ff, 0.25)
    ang = P["spin"] * tA * ff
    cs, sn = np.cos(ang), np.sin(ang)
    nx = x * cs + z * sn
    nz = -x * sn + z * cs
    x, z = nx, nz
    # bang：过冲 + 三层冲击环
    os_ = 1.0 + P["bang"] * np.exp(-((tA - 0.40) / 0.24) ** 2)
    rr2 = np.sqrt(x * x + z * z)
    k1 = np.exp(-((rr2 - 0.60) / 0.11) ** 2) * np.exp(-((tA - 0.40) / 0.15) ** 2) * 0.85
    k2 = np.exp(-((rr2 - 0.80) / 0.11) ** 2) * np.exp(-((tA - 0.45) / 0.15) ** 2) * 0.45
    k3 = np.exp(-((rr2 - 0.92) / 0.12) ** 2) * np.exp(-((tA - 0.50) / 0.15) ** 2) * 0.50
    re = 1.0 + P["bangRing"] * (k1 + k2 + k3)
    scb = os_ * re
    x *= scb; z *= scb; yw *= os_
    y = yw - P["targetY"]
    # 相机（cam-linear=1）
    sm = t
    yawE = P["yaw"] + (P["yaw1"] - P["yaw"]) * sm
    pitchE = P["pitch"] + (P["pitch1"] - P["pitch"]) * sm
    distE = P["dist"] + (P["dist1"] - P["dist"]) * sm
    distE = max(distE, 0.5)
    cyaw, syaw = math.cos(math.radians(yawE)), math.sin(math.radians(yawE))
    cpit, spit = math.cos(math.radians(pitchE)), math.sin(math.radians(pitchE))
    x1 = x * cyaw + z * syaw
    z1 = -x * syaw + z * cyaw
    y2 = y * cpit - z1 * spit
    z2 = y * spit + z1 * cpit
    depth = distE - z2
    f = (P["H"] * 0.5) / math.tan(math.radians(P["fovY"] * 0.5))
    sc = f / np.maximum(depth, 1e-3)
    sx = P["W"] * 0.5 + x1 * sc
    sy = P["H"] * 0.5 - y2 * sc
    rplane = np.sqrt(x * x + z * z)
    return x, z, rplane, sx, sy, depth


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", required=True, choices=["galaxy100m", "galaxy200m", "galaxy500m"])
    a = ap.parse_args(argv)
    P, s = get_params(a.shot)
    print("  %s: frames=%d  %.1fs  charge=%.2f bang=%.2f ring=%.2f spin=%.2f/%.2f" % (
        a.shot, P["frames"], P["seconds"], P["charge"], P["bang"], P["bangRing"], P["spin"], P["spinDiff"]))
    N, best, picks = scan_landmarks(a.shot, P)
    names = [("core", "核心 CORE"), ("arm1", "旋臂 ARM-1"), ("arm2", "旋臂 ARM-2"), ("halo", "外缘 HALO")]
    idxs = [best[k][1] for k, _ in names]
    targets = np.array([best[k][2] for k, _ in names], dtype=np.float64)
    b_idxs = [p[1] for p in picks]
    # 直接读 memmap 取 blip 的 target
    binp = SHOTS / "galaxy" / {"galaxy100m": "galaxy_100m.bin", "galaxy200m": "galaxy_200m.bin", "galaxy500m": "galaxy_500m.bin"}[a.shot]
    pos = np.memmap(binp, dtype=np.float32, mode="r", offset=24, shape=(N, 3))
    b_targets = np.array([pos[i] for i in b_idxs], dtype=np.float64)

    nf = P["frames"]
    lm_frames = [[] for _ in names]
    bl_frames = [[] for _ in b_idxs]
    state = []
    for fi in range(nf):
        t = fi / float(nf - 1)
        tA = min(1.0, max(0.0, (t - P["charge"]) / (1.0 - P["charge"])))
        ee = 1.0 - (1.0 - tA) ** 3
        os_ = 1.0 + P["bang"] * math.exp(-((tA - 0.40) / 0.24) ** 2)
        ksum = (0.85 * math.exp(-((tA - 0.40) / 0.15) ** 2) + 0.45 * math.exp(-((tA - 0.45) / 0.15) ** 2)
                + 0.50 * math.exp(-((tA - 0.50) / 0.15) ** 2))
        state.append(dict(tA=round(tA, 4), ee=round(ee, 4), os=round(os_, 4),
                          ringPeak=round(1.0 + P["bangRing"] * ksum, 4)))
        x, z, rp, sx, sy, depth = transform(targets, t, P)
        ready = t >= P["charge"] + 1e-6
        for j in range(len(names)):
            on = bool(0 <= sx[j] < P["W"] and 0 <= sy[j] < P["H"] and depth[j] > 0.2)
            edge = not (40 <= sx[j] <= P["W"] - 340 and 120 <= sy[j] <= P["H"] - 40)
            lm_frames[j].append(dict(
                x=round(float(x[j]), 4), z=round(float(z[j]), 4), r=round(float(rp[j]), 4),
                sx=round(float(sx[j]), 1), sy=round(float(sy[j]), 1),
                on=on, edge=bool(edge), ready=bool(ready)))
        bx, bz, br, bsx, bsy, bd = transform(b_targets, t, P)
        for j in range(len(b_idxs)):
            bl_frames[j].append(dict(a=round(float(math.atan2(bz[j], bx[j])), 4), rr=round(float(br[j] / R_MAX), 4)))

    out = dict(
        shot=a.shot, frames=nf, seconds=P["seconds"], W=P["W"], H=P["H"], R_MAX=R_MAX,
        params=P,
        state=state,
        landmarks=[dict(id=k, name=nm, idx=int(idxs[j]), target=[round(float(v), 4) for v in targets[j]], per_frame=lm_frames[j])
                   for j, (k, nm) in enumerate(names)],
        blips=[dict(idx=int(b_idxs[j]), target=[round(float(v), 4) for v in b_targets[j]], per_frame=bl_frames[j])
               for j in range(len(b_idxs))],
    )
    outp = OUT / ("truth_%s.json" % a.shot)
    outp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("  → %s  (%.1f KB)" % (outp.name, outp.stat().st_size / 1024))
    # 打印几个检查点
    for fi in (12, 30, 66, 119):
        print("    f%03d t=%.2f  " % (fi, fi / (nf - 1)) + " | ".join(
            "%s x=%+.2f z=%+.2f r=%.2f px=(%d,%d)%s" % (
                names[j][0], lm_frames[j][fi]["x"], lm_frames[j][fi]["z"], lm_frames[j][fi]["r"],
                round(lm_frames[j][fi]["sx"]), round(lm_frames[j][fi]["sy"]),
                " EDGE" if lm_frames[j][fi]["edge"] else "")
            for j in range(len(names))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
