# -*- coding: utf-8 -*-
"""真坐标 HUD 后期：用 track_landmarks.py 算出的「真实地标粒子」每帧世界坐标 & 屏幕投影来画 HUD。

与 post_galaxy.py 相同的色散 + 光斑 + 雷达/数据流/波形 + LOCKED 闪白，
区别：右侧 4 个标签（核心 / 旋臂 / 外缘）的 x,z,r 与十字准星 = 真实点云粒子经
gather → spin → bang → 相机投影 后的值（不是写死的常数 + 正弦抖动）；雷达 6 个 blip 也是真亮点。

用法：
    python prep/track_landmarks.py --shot galaxy500m      # 先算 truth_galaxy500m.json
    python prep/post_galaxy_truth.py --shot galaxy500m   # → out/galaxy500m_final.mp4 (+gif+stills)
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"

CY = (150, 232, 236)
CY_DIM = (96, 170, 184)
AMB = (255, 208, 130)

try:
    F_CN = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
    F_MONO = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 14)
    F_MONO_S = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 12)
    F_MONO_XS = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 11)
    F_HEAD = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 22)
except Exception:
    F_CN = F_MONO = F_MONO_S = F_MONO_XS = F_HEAD = ImageFont.load_default()

SHOTS = {
    "galaxy100m": dict(particles="100,000,000", target="M-100", bin="galaxy_100m.bin", gb=1.77),
    "galaxy200m": dict(particles="200,000,000", target="M-200", bin="galaxy_200m.bin", gb=3.54),
    "galaxy500m": dict(particles="500,000,000", target="M-500", bin="galaxy_500m.bin", gb=8.85),
}
PARTICLE_LABEL = "100,000,000"
TARGET_LABEL = "M-100"
CUR_BIN = "galaxy_100m.bin"
CUR_GB = 1.77

# ---- 真实遥测：从「未加 HUD 的原始渲染帧」量出来的统计量 ----
GRID = {}


def init_grids(W=1920, H=1080):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    GRID["xx"] = xx
    GRID["yy"] = yy
    rr = np.sqrt((xx - W * 0.5) ** 2 + (yy - H * 0.5) ** 2)
    GRID["r"] = rr
    rbin = np.clip((rr / 960.0 * 32).astype(np.int32), 0, 31)
    GRID["rbin"] = rbin
    GRID["counts"] = np.bincount(rbin.ravel(), minlength=32).astype(np.float32)
    GRID["rr2"] = rr * rr


def measure(rgb, prev_small=None):
    """rgb float32 HxWx3 0..1（原始帧，未叠色散/光斑/HUD）→ 真实统计量。"""
    l = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]).astype(np.float32) * 255.0
    w = l * l
    sw = float(w.sum()) + 1e-6
    cx = float((w * GRID["xx"]).sum() / sw)
    cy = float((w * GRID["yy"]).sum() / sw)
    rgyr = float(np.sqrt((w * GRID["rr2"]).sum() / sw))
    pk = int(np.argmax(l))
    pky, pkx = divmod(pk, l.shape[1])
    sat_px = int((l >= 250.0).sum())
    mean = float(l.mean())
    p99 = float(np.percentile(l, 99))
    mx = float(l.max())
    sums = np.bincount(GRID["rbin"].ravel(), weights=l.ravel(), minlength=32)
    prof = (sums / np.maximum(GRID["counts"], 1)).astype(np.float32)
    half = 0.5 * float(prof[0])
    rhalf = 31 * 30
    for k in range(1, 32):
        if prof[k] < half:
            rhalf = k * 30
            break
    crc = zlib.crc32(np.ascontiguousarray((rgb * 255.0).astype(np.uint8)).tobytes()) & 0xFFFFFFFF
    # 最亮的一行（行和 ΣL 最大）→ 扫描线落在真实最亮行
    rowsum = l.sum(axis=1)
    rowpk = int(np.argmax(rowsum))
    rowsum_pk = float(rowsum[rowpk])
    # 帧间运动量：1/4 抽样亮度图的平均绝对差 mean|L_i − L_{i−1}| → MOTION 指示
    ls = l[::4, ::4].copy()
    dL = 0.0 if prev_small is None else float(np.abs(ls - prev_small).mean())
    return dict(mean=mean, p99=p99, max=mx, sat=sat_px / float(l.size), sat_px=sat_px,
                cx=cx, cy=cy, rgyr=rgyr, pkx=pkx, pky=pky, prof=prof, rhalf=rhalf, crc=crc,
                rowpk=rowpk, rowsum=rowsum_pk, dL=dL, _small=ls)


def post_light(img, t, t_lock=0.90):
    """img float32 HxWx3 0..1 → 色散 + 光斑（同 post_galaxy.py）。"""
    h, w, _ = img.shape
    cx, cy = 960.0, 525.0
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    e = 0.0016
    out = np.empty_like(img)
    for ch, sc in ((0, 1 + e), (1, 1.0), (2, 1 - e)):
        if sc == 1.0:
            out[..., ch] = img[..., ch]
        else:
            mx = (xs - cx) / sc + cx
            my = (ys - cy) / sc + cy
            out[..., ch] = cv2.remap(img[..., ch], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    img = out
    dx = xs - cx
    dy = ys - cy
    r2 = dx * dx + dy * dy
    amp = 1.0 + 2.4 * math.exp(-t * 8.0)
    fl = np.zeros((h, w, 3), dtype=np.float32)
    g = (np.exp(-r2 / (2 * 80 ** 2)) * 0.11 + np.exp(-r2 / (2 * 260 ** 2)) * 0.05) * amp
    fl += g[..., None] * np.array([1.0, 0.82, 0.62], dtype=np.float32)
    st = np.exp(-(dy / 2.4) ** 2) * np.exp(-(np.abs(dx) / 340.0) ** 1.7) * 0.30 * amp
    fl += st[..., None] * np.array([0.62, 0.80, 1.0], dtype=np.float32)
    for ang, ln, a in [(math.radians(22), 310, 0.16), (math.radians(108), 190, 0.11)]:
        ca, sa = math.cos(ang), math.sin(ang)
        along = dx * ca + dy * sa
        perp = -dx * sa + dy * ca
        ray = np.exp(-(perp / 1.8) ** 2) * np.exp(-(np.abs(along) / ln) ** 1.5) * a * amp
        fl += ray[..., None] * np.array([1.0, 0.94, 0.84], dtype=np.float32)
    ga = math.radians(-22)
    gc, gs = math.cos(ga), math.sin(ga)
    ghosts = [(170, 16, (1.0, 0.72, 0.42), 0.10), (320, 26, (0.5, 0.85, 1.0), 0.075),
              (480, 14, (1.0, 0.55, 0.75), 0.07), (-140, 30, (0.55, 1.0, 0.85), 0.06),
              (-280, 46, (0.85, 0.65, 1.0), 0.055), (-420, 74, (0.55, 0.8, 1.0), 0.045)]
    for off, R, col, al in ghosts:
        gx = cx + gc * off
        gy = cy + gs * off
        rr = np.sqrt((xs - gx) ** 2 + (ys - gy) ** 2) / R
        ring = np.clip(1.0 - rr, 0, 1)
        ring = (ring * ring * (3 - 2 * ring)) ** 2
        fl += (ring * al * amp)[..., None] * np.array(col, dtype=np.float32)
    wf = 0.80 * math.exp(-((t - t_lock) / 0.013) ** 2)   # 闪白定在「最后重新锁定」的真实帧
    if wf > 0.005:
        fl = fl + wf
    return np.clip(img + fl, 0, 1)


def lock_frame(truth, n=120):
    """真实锁定帧：4 个地标全部 ready 且未 EDGE，且 tA≥0.5 的第一帧（=爆炸后最后一次全部重新捕获）。"""
    for i in range(n):
        tracked = sum(1 for lm in truth["landmarks"] if lm["per_frame"][i]["ready"] and not lm["per_frame"][i]["edge"])
        if tracked == 4 and truth["state"][i]["tA"] >= 0.5:
            return i
    return n - 1


def draw_hud(im, i, n, truth, st, hist, lock_i=107):
    t = i / max(1, n - 1)
    t_lock = lock_i / max(1, n - 1)
    W, H = im.size
    d = ImageDraw.Draw(im, "RGBA")
    m = 30
    for (ax, ay, sx, sy) in [(m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)]:
        d.line([(ax, ay), (ax + 26 * sx, ay)], fill=CY + (150,), width=2)
        d.line([(ax, ay), (ax, ay + 26 * sy)], fill=CY + (150,), width=2)

    d.text((62, 40), "SECTOR_07  //  SPIRAL GALAXY " + TARGET_LABEL, font=F_HEAD, fill=CY + (235,))
    d.text((62, 72), PARTICLE_LABEL + " PARTICLES · REAL COORDS + TELEMETRY · CHARGE 0.4s · BANG 0.32 · SPIN 2.2 rad · ZOOM 3.40→2.40",
           font=F_MONO_S, fill=CY_DIM + (210,))
    d.line([(62, 96), (700, 96)], fill=CY + (110,), width=1)

    # TRACK% = 当前在画面内（ready & 非 EDGE）的地标数 / 4 —— 真实跟踪率
    tA = truth["state"][i]["tA"] if "state" in truth else 0.0
    tracked = sum(1 for lm in truth["landmarks"] if lm["per_frame"][i]["ready"] and not lm["per_frame"][i]["edge"])
    pct = int(round(100.0 * tracked / 4.0))
    locked = i >= lock_i
    state_txt = "LOCKED" if locked else ("TRACKING 4/4" if tracked == 4 else "ACQUIRING %d/4" % tracked)
    state_short = "LOCKED" if locked else ("TRACKING" if tracked == 4 else "ACQUIRING")
    d.text((W - 62 - 150, 44), "TRACK", font=F_MONO_S, fill=CY_DIM + (220,))
    d.text((W - 62 - 88, 34), "%3d%%" % pct, font=F_HEAD, fill=CY + (240,))
    bx0, bx1, by = W - 62 - 230, W - 62, 84
    d.line([(bx0, by), (bx1, by)], fill=CY_DIM + (120,), width=2)
    d.line([(bx0, by), (bx0 + int((bx1 - bx0) * pct / 100), by)], fill=CY + (230,), width=3)
    d.text((W - 62 - 190, 92), state_txt, font=F_MONO_S,
           fill=(AMB if locked else CY_DIM) + (230 if locked else 190,))

    # 扫描线 = 真实「最亮行」（行和 ΣL 最大的一行），不再按时间扫
    ys = st["rowpk"]
    for xx in range(110, 1810, 26):
        d.line([(xx, ys), (xx + 13, ys)], fill=CY + (46,), width=1)
    ltxt = "SCAN ROW  y=%d  (max ΣL %.0f)" % (st["rowpk"], st["rowsum"])
    if ys - 18 > 430:
        d.text((110, ys - 18), ltxt, font=F_MONO_S, fill=CY_DIM + (165,))
    else:
        d.text((110, min(ys + 8, H - 80)), ltxt, font=F_MONO_S, fill=CY_DIM + (165,))

    # 时间码（真实帧时间）+ MOTION：帧间平均亮度差 ΔL 指示（非闪烁）
    tc = "T+%05.2fs  f%03d  tA %.2f" % (t * 4.0, i, tA)
    d.text((W // 2 - 172, 42), tc, font=F_MONO, fill=CY + (220,))
    mv = st["dL"]
    moving = mv >= 0.4
    mcol = AMB if moving else CY_DIM
    if moving:
        d.ellipse([W // 2 + 86, 46, W // 2 + 98, 58], fill=mcol + (225,))
    else:
        d.ellipse([W // 2 + 86, 46, W // 2 + 98, 58], outline=mcol + (200,), width=1)
    d.text((W // 2 + 106, 42), ("MOTION" if moving else "STATIC") + " dL %.2f" % mv, font=F_MONO, fill=mcol + (220,))

    # 左侧数据流：真实遥测（从原始帧量出来的亮度/质心/峰点/剖面 + 地标 + 爆炸状态 + CRC32）
    y0 = 138
    lf = [truth["landmarks"][j]["per_frame"][i] for j in range(4)]
    stt = truth.get("state", [dict(ee=0.0, os=1.0, ringPeak=1.0)] * n)[i]

    def lmline(tag, fr):
        if not fr["ready"]:
            return tag, "---  (charge)"
        s = "x%+.2f z%+.2f r%.2f" % (fr["x"], fr["z"], fr["r"])
        if fr["edge"]:
            s += " EDGE"
        return tag, s

    rows = [
        ("FRAME", "%03d/%03d  t=%.3fs" % (i, n - 1, t * 4.0)),
        ("LUMA", "mean %.2f  p99 %.0f  max %.0f" % (st["mean"], st["p99"], st["max"])),
        ("SAT>=250", "%.2f%%  (%d px)" % (st["sat"] * 100.0, st["sat_px"])),
        ("CENTROID", "(%d,%d)  L2-weighted" % (round(st["cx"]), round(st["cy"]))),
        ("CORE PEAK", "px(%d,%d)  L=%.0f" % (st["pkx"], st["pky"], st["max"])),
        ("RADIAL", "R_GYR %.0fpx  r_half %.0fpx" % (st["rgyr"], st["rhalf"])),
        lmline("CORE", lf[0]),
        lmline("ARM-1", lf[1]),
        lmline("ARM-2", lf[2]),
        lmline("HALO", lf[3]),
        ("BANG", "ee %.2f  os %.2f  ringPeak %.2f" % (stt["ee"], stt["os"], stt["ringPeak"])),
        ("MOTION", "dL %.2f  mean|L_i-L_{i-1}|" % st["dL"]),
        ("TRACK", "%d/4  %s" % (tracked, state_short)),
        ("CRC32", "0x%08X" % st["crc"]),
        ("SRC", "%s  %.2f GB" % (CUR_BIN, CUR_GB)),
    ]
    for k, (key, val) in enumerate(rows):
        yy = y0 + k * 19
        d.text((62, yy), "%02d" % k, font=F_MONO_XS, fill=CY_DIM + (120,))
        d.text((86, yy), key.ljust(9), font=F_MONO_XS, fill=CY_DIM + (200,))
        d.text((152, yy), val, font=F_MONO_XS, fill=CY + (205,))
    d.text((62, y0 - 22), "DATA STREAM // MEASURED FROM RAW FRAME", font=F_MONO_S, fill=CY + (170,))

    # ===== 右侧标签：真实坐标（地标粒子 → 平移/自转/爆炸 → 相机投影）=====
    ly = 132
    for idx, lm in enumerate(truth["landmarks"]):
        fr = lm["per_frame"][i]
        nm = lm["name"]
        hc = AMB if locked else CY
        d.text((W - 62 - 196, ly), nm, font=F_CN, fill=hc + (235,))
        if fr["ready"]:
            d.text((W - 62 - 192, ly + 21), "x=%+.2f  z=%+.2f" % (fr["x"], fr["z"]), font=F_MONO_S,
                   fill=(hc if locked else CY) + (230,))
            d.text((W - 62 - 192, ly + 38), "r=%.2f  px %4d,%4d%s" % (fr["r"], round(fr["sx"]), round(fr["sy"]),
                                                                      "  EDGE" if fr["edge"] else ""),
                   font=F_MONO_S, fill=CY_DIM + (195,))
            cxx, cyy = fr["sx"], fr["sy"]
            if fr["edge"]:   # 出画：准星贴到可视区边缘（EDGE），仍指向真实方向
                cxx = min(max(cxx, 44.0), W - 350.0)
                cyy = min(max(cyy, 124.0), H - 160.0)
            tx = W - 62 - 200
            ty = ly + 24
            lc = AMB if fr["edge"] else CY
            if cxx < tx - 70:
                d.line([(cxx, cyy), (cxx + 26, cyy - 10), (tx - 18, ty), (tx, ty)], fill=lc + (120,), width=1)
            else:
                d.line([(cxx, cyy), (tx, ty)], fill=lc + (90,), width=1)
            d.line([(cxx - 9, cyy), (cxx + 9, cyy)], fill=hc + (200,), width=1)
            d.line([(cxx, cyy - 9), (cxx, cyy + 9)], fill=hc + (200,), width=1)
            d.ellipse([cxx - 4, cyy - 4, cxx + 4, cyy + 4], outline=hc + (190,), width=1)
            if fr["edge"]:
                d.ellipse([cxx - 11, cyy - 11, cxx + 11, cyy + 11], outline=AMB + (150,), width=1)
                d.text((cxx + 14, cyy - 22), "EDGE", font=F_MONO_S, fill=AMB + (210,))
        else:
            d.text((W - 62 - 192, ly + 21), "x=---  z=---", font=F_MONO_S, fill=CY_DIM + (200,))
            d.text((W - 62 - 192, ly + 38), "CHARGE // 蓄能中", font=F_MONO_S, fill=CY_DIM + (180,))
        ly += 88

    d.line([(W - 38, 128), (W - 38, 880)], fill=CY_DIM + (90,), width=1)
    for k in range(13):
        yy = 150 + k * 60
        d.line([(W - 38, yy), (W - 26, yy)], fill=CY_DIM + (110,), width=1)

    # ===== 雷达：6 颗真实亮点（盘面极角 a / 归一化半径 rr）=====
    rx, ry, RR = 1772, 890, 62
    d.ellipse([rx - RR, ry - RR, rx + RR, ry + RR], outline=CY + (140,), width=1)
    d.ellipse([rx - RR * 2 // 3, ry - RR * 2 // 3, rx + RR * 2 // 3, ry + RR * 2 // 3], outline=CY_DIM + (110,), width=1)
    d.ellipse([rx - RR // 3, ry - RR // 3, rx + RR // 3, ry + RR // 3], outline=CY_DIM + (110,), width=1)
    d.line([(rx - RR, ry), (rx + RR, ry)], fill=CY_DIM + (90,), width=1)
    d.line([(rx, ry - RR), (rx, ry + RR)], fill=CY_DIM + (90,), width=1)
    # 雷达扫描角 = 星系真实自转角 spin·tA（不再按时间乱转）
    ang = truth["params"]["spin"] * tA if "params" in truth else 2.2 * tA
    for k in range(22):
        aa = ang - k * 0.045
        al = int(150 * (1 - k / 22.0))
        d.line([(rx, ry), (rx + math.cos(aa) * RR, ry + math.sin(aa) * RR)], fill=CY + (max(6, al // 4),), width=1)
    d.line([(rx, ry), (rx + math.cos(ang) * RR, ry + math.sin(ang) * RR)], fill=CY + (220,), width=2)
    for bl in truth["blips"]:
        bf = bl["per_frame"][i]
        ba, br_ = bf["a"], bf["rr"] * 0.88
        da = (ang - ba) % (2 * math.pi)
        al = 0.25 + 0.75 * max(0.0, 1 - da / 1.4)
        bxp = rx + math.cos(ba) * RR * br_
        byp = ry + math.sin(ba) * RR * br_
        d.ellipse([bxp - 3, byp - 3, bxp + 3, byp + 3], fill=AMB + (int(210 * al),))
    d.text((rx - RR, ry + RR + 8), "RADAR · 6 PTS · SWEEP=SPIN", font=F_MONO_S, fill=CY_DIM + (190,))
    d.text((rx - RR, ry + RR + 23), "TGT LOCK: %s" % ("YES" if locked else "NO"), font=F_MONO_S,
           fill=(AMB if locked else CY_DIM) + (210,))

    # 底部波形：真实「帧平均亮度」时间线（120 帧历史；亮线=已播放，暗线=未来，游标=当前帧）
    wx0, wx1 = 760, 1150
    base_y = 1038
    hn = len(hist)
    hmaxv = max(hist) or 1.0

    def yv(v):
        return base_y - (v / hmaxv) * 32.0

    allpts = [(wx0 + (wx1 - wx0) * k / max(1, hn - 1), yv(v)) for k, v in enumerate(hist)]
    d.line([(wx0, base_y), (wx1, base_y)], fill=CY_DIM + (120,), width=1)
    d.line(allpts, fill=CY_DIM + (95,), width=1)
    d.line(allpts[:min(i + 1, hn)], fill=CY + (225,), width=2)
    hx, hy = allpts[min(i, hn - 1)]
    d.ellipse([hx - 3, hy - 3, hx + 3, hy + 3], fill=AMB + (235,))
    am = int(np.argmax(hist))
    d.text((wx0, base_y - 42), "SIGNAL // FRAME MEAN LUMA HISTORY · now %.1f · peak %.1f @ f%d" % (hist[i], hmaxv, am),
           font=F_MONO_S, fill=CY_DIM + (195,))
    for k in (0, hn // 3, 2 * hn // 3, hn - 1):
        xx = wx0 + (wx1 - wx0) * k / max(1, hn - 1)
        d.line([(xx, base_y + 2), (xx, base_y + 6)], fill=CY_DIM + (130,), width=1)
        d.text((min(max(xx - 8, wx0), wx1 - 28), base_y + 8), "f%03d" % k, font=F_MONO_XS, fill=CY_DIM + (130,))

    # 说明 + 左下状态
    d.text((62, 980), "COORDS: real 3D→2D projection · DATA STREAM & SIGNAL measured from raw frame · TRACK = in-frame landmarks/4 · SCAN ROW = max ΣL row",
           font=F_MONO_S, fill=CY_DIM + (170,))
    d.text((62, 1006), "MODE: CHARGE → BANG → SPIN + ZOOM · RING×3 · FLASH 2.5 · TWINKLE 0.30", font=F_MONO_S, fill=CY_DIM + (190,))
    d.text((62, 1030), "TRACK  " + ("█" * tracked).ljust(4, "░") + "  %d/4 LANDMARKS · LOCK f%03d" % (tracked, lock_i),
           font=F_MONO_S, fill=CY + (160,))
    if locked:
        aa = min(1.0, (t - t_lock) / 0.02)
        d.text((W // 2 - 178, 146), "LOCK ACQUIRED // TARGET " + TARGET_LABEL, font=F_HEAD, fill=AMB + (int(245 * aa),))
        d.line([(W // 2 - 178, 178), (W // 2 + 178, 178)], fill=AMB + (int(180 * aa),), width=1)
        d.text((W // 2 - 150, 186), "4/4 LANDMARKS TRACKED · LOCKED AT f%03d" % lock_i, font=F_MONO_S, fill=CY + (int(210 * aa),))
    return im


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", required=True, choices=list(SHOTS))
    ap.add_argument("--no-gif", action="store_true")
    a = ap.parse_args(argv)
    global PARTICLE_LABEL, TARGET_LABEL, CUR_BIN, CUR_GB
    PARTICLE_LABEL = SHOTS[a.shot]["particles"]
    TARGET_LABEL = SHOTS[a.shot]["target"]
    CUR_BIN = SHOTS[a.shot]["bin"]
    CUR_GB = SHOTS[a.shot]["gb"]
    init_grids()
    truth = json.loads((OUT / ("truth_%s.json" % a.shot)).read_text(encoding="utf-8"))
    src = OUT / (a.shot + ".mp4")
    dst = OUT / (a.shot + "_final.mp4")
    prefix = a.shot + "_final"
    fr = OUT / (prefix + "_frames")
    if fr.exists():
        shutil.rmtree(fr)
    fr.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    # 预扫每帧平均亮度（SIGNAL 波形 = 真实 FRAME MEAN LUMA HISTORY）
    hist = []
    cap0 = cv2.VideoCapture(str(src))
    while True:
        ok0, bgr0 = cap0.read()
        if not ok0:
            break
        rgb0 = cv2.cvtColor(bgr0, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        hist.append(float(((0.2126 * rgb0[..., 0] + 0.7152 * rgb0[..., 1] + 0.0722 * rgb0[..., 2]) * 255.0).mean()))
    cap0.release()
    lock_i = lock_frame(truth, n)
    t_lock = lock_i / max(1, n - 1)
    print("  %s: %d 帧 → 真坐标 + 真实遥测 HUD（hist %d）· 真实锁定帧 f%03d (t=%.3f)" % (a.shot, n, len(hist), lock_i, t_lock))
    i = 0
    prev_small = None
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        t = i / max(1, n - 1)
        st = measure(rgb, prev_small)   # 原始帧统计量（先量，再叠色散/光斑/ HUD）
        prev_small = st.pop("_small")
        img = post_light(rgb, t, t_lock)
        im = Image.fromarray((img * 255).astype(np.uint8))
        im = draw_hud(im, i, n, truth, st, hist, lock_i)
        im.save(fr / ("f_%05d.png" % i))
        if i % 30 == 0:
            print("  frame %d/%d" % (i, n), flush=True)
        i += 1
    cap.release()
    ff = shutil.which("ffmpeg") or "ffmpeg"
    r = subprocess.run([ff, "-y", "-framerate", str(fps), "-i", str(fr / "f_%05d.png"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(dst)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-400:]); return 1
    print("  成片 %s (%.1f MB)" % (dst.name, dst.stat().st_size / 1048576))
    if not a.no_gif:
        subprocess.run([ff, "-y", "-i", str(dst), "-vf",
                        "fps=12,scale=420:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
                        str(OUT / (prefix + "_preview.gif"))], capture_output=True)
    for frac, nm in [(0.05, "f0"), (0.30, "f1"), (0.55, "f2"), (0.96, "f3")]:
        idx = min(i - 1, int(round(frac * (i - 1))))
        Image.open(fr / ("f_%05d.png" % idx)).save(OUT / ("%s_%s.png" % (prefix, nm)))
    shutil.rmtree(fr, ignore_errors=True)
    print("  gif + 静帧 ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
