# -*- coding: utf-8 -*-
"""混元 3D 龙 (GLB) → 粒子点云 PTC1
   · 解析 GLB（POSITION/NORMAL/TEXCOORD_0/indices）+ tex_0.png（白模基色，取亮度细节）
   · 逐顶点特征：curv（法线拉普拉斯 → 尖刺/鬃毛/鳍/须/爪）、s（头部测地距离 0→1，尾端=1）、tlum（贴图亮度）
   · 采样：三角面按面积均匀 × N；重心插值 P/N/UV/特征
   · 上色（启发式）：赤金鳞甲 + 青蓝高曲率（鬃须/鳍刺/爪/角）+ 朱红尾（s>0.74）
       shade = 0.42+0.62·max(0,N·L)+0.18·max(0,Nz)（L 左上前方光）——把体积明暗烘进粒子亮度
       tl = 贴图亮度细节（0.55–1.25）
       b  = lognormal(ln .55, σ .45) + 亮星 tiers (1.2% / 0.15%)
   · 输出 shots/dragon/dragon_<N>.bin（默认 2000 万粒）
用法：python prep/mesh_to_dragon_particles.py [--particles 20000000]
"""
import argparse
import json
import struct
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
WD = ROOT / "work" / "dragon"
OUT = ROOT / "shots" / "dragon"
GLB = r"C:\Users\ASUS\Downloads\3d龙.glb"


def load_glb(path):
    raw = open(path, "rb").read()
    clen = struct.unpack("<I", raw[12:16])[0]
    js = json.loads(raw[20:20 + clen].decode("utf-8"))
    binoff = 20 + clen + 8

    def acc(i):
        a = js["accessors"][i]; bv = js["bufferViews"][a["bufferView"]]
        o = binoff + bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]]
        comps = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        return np.frombuffer(raw, dtype=dt, count=a["count"] * comps, offset=o).reshape(a["count"], comps).copy()

    prim = js["meshes"][0]["primitives"][0]
    P = acc(prim["attributes"]["POSITION"]); N = acc(prim["attributes"]["NORMAL"])
    UV = acc(prim["attributes"]["TEXCOORD_0"]); I = acc(prim["indices"]).reshape(-1, 3)
    return P, N, UV, I


def compute_features(P, N, UV, I, tex_path):
    """curv / s / tlum（带缓存，若 feat3.npz 存在且形状匹配就用缓存）。"""
    cache = WD / "feat4.npz"
    if not cache.exists():
        cache = WD / "feat3.npz"
    if cache.exists():
        f = np.load(cache)
        if len(f["s"]) == len(P):
            print("  features from cache:", cache.name)
            return f["curv"], f["s"], f["tlum"]
    t0 = time.time()
    V = len(P)
    key = np.round(P / 0.0002).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    Vw = len(uniq)
    Pw = np.zeros((Vw, 3), np.float32); cnt = np.zeros(Vw, np.float32)
    np.add.at(Pw, inv, P); np.add.at(cnt, inv, 1); Pw /= cnt[:, None]
    Nw = np.zeros((Vw, 3), np.float32); np.add.at(Nw, inv, N); Nw /= np.maximum(np.linalg.norm(Nw, axis=1, keepdims=True), 1e-9)
    Iw = inv[I]
    u = np.concatenate([Iw[:, 0], Iw[:, 1], Iw[:, 2]]); v = np.concatenate([Iw[:, 1], Iw[:, 2], Iw[:, 0]])
    m = u != v; u = u[m]; v = v[m]
    elen = np.linalg.norm(Pw[u] - Pw[v], axis=1).astype(np.float32)
    G = coo_matrix((elen, (u, v)), shape=(Vw, Vw)).tocsr()
    seedw = int(np.argmin(((Pw - Pw[P[:, 0] < -0.40].mean(0)) ** 2).sum(1)))
    dist = dijkstra(G, directed=False, indices=seedw)
    ok = np.isfinite(dist)
    s = np.full(Vw, np.nan, np.float32)
    lo, hi = np.percentile(dist[ok], 1), np.percentile(dist[ok], 99)
    s[ok] = np.clip((dist[ok] - lo) / (hi - lo), 0, 1)
    if not ok.all():
        tree = cKDTree(Pw[ok]); dd, ii = tree.query(Pw[~ok], k=1); s[~ok] = np.clip(s[ok][ii] + dd / (hi - lo), 0, 1)
    sumN = np.zeros((Vw, 3), np.float32); np.add.at(sumN, u, Nw[v]); np.add.at(sumN, v, Nw[u])
    cntw = np.zeros(Vw, np.float32); np.add.at(cntw, u, 1); np.add.at(cntw, v, 1)
    curv = 1.0 - np.einsum("ij,ij->i", Nw, sumN / np.maximum(cntw, 1)[:, None])
    curv_o = curv[inv]; s_o = s[inv]
    # texture luminance
    tex = np.asarray(Image.open(tex_path).convert("RGB")).astype(np.float32) / 255.0
    th, tw = tex.shape[:2]
    tx = np.clip((UV[:, 0] * tw).astype(int), 0, tw - 1); ty = np.clip((UV[:, 1] * th).astype(int), 0, th - 1)
    tlum = (0.2126 * tex[ty, tx, 0] + 0.7152 * tex[ty, tx, 1] + 0.0722 * tex[ty, tx, 2]).astype(np.float32)
    np.savez(cache, curv=curv_o, s=s_o, tlum=tlum, seedw=seedw)
    print("  features computed %.1fs" % (time.time() - t0))
    return curv_o, s_o, tlum


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--particles", type=int, default=200_000_000)
    ap.add_argument("--out", default=str(OUT / "dragon_200m.bin"))
    ap.add_argument("--seed", type=int, default=20261220)
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    t0 = time.time()
    P, N, UV, I = load_glb(GLB)
    curv, s, tlum = compute_features(P, N, UV, I, WD / "tex_0.png")
    # 居中 & 缩放：让模型中心在原点、约 1.16 宽（不缩放，直接平移）
    ctr = (P.min(0) + P.max(0)) / 2.0
    P = P - ctr
    print("  mesh: verts %d tris %d  centered bbox %s..%s" % (len(P), len(I), np.round(P.min(0), 3), np.round(P.max(0), 3)))
    # 眼睛：中心（居中坐标）≈ (-0.4155, 0.169, 0.0695)，半径 ~.03 → 高斯权重（只影响前侧）
    CE = np.array([-0.4155, 0.1693, 0.0695], np.float32)
    weye_v = np.exp(-((P - CE) ** 2).sum(1) / (2 * 0.0145 ** 2)).astype(np.float32)
    print("  eye verts (w>.3): %d  (>.7): %d" % (int((weye_v > 0.3).sum()), int((weye_v > 0.7).sum())))
    # 三角面积
    e1 = P[I[:, 1]] - P[I[:, 0]]; e2 = P[I[:, 2]] - P[I[:, 0]]
    ar = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1); ar = ar.astype(np.float64); ar /= ar.sum()
    cum = np.cumsum(ar)
    Ntot = a.particles
    CH = 4_000_000
    OUT.mkdir(parents=True, exist_ok=True)
    outp = Path(a.out)
    fout = open(outp, "wb")
    fout.write(b"PTC1"); fout.write(np.array([1, Ntot, 0, 0, 0], np.uint32).tobytes())
    OFF_POS = 24; OFF_COL = 24 + 12 * Ntot; OFF_SIZE = 24 + 15 * Ntot
    sout = open(str(outp)[:-4] + "_s.u8", "wb")
    L = np.array([-0.35, 0.55, 0.76], np.float32); L /= np.linalg.norm(L)
    GOLD = np.array([1.0, 0.60, 0.16], np.float32); CYAN = np.array([0.10, 0.72, 1.0], np.float32); RED = np.array([1.0, 0.18, 0.07], np.float32)
    # 贴图亮度（逐顶点 → 采样时线性插值；32 级量化足够）
    i0 = 0
    while i0 < Ntot:
        n = min(CH, Ntot - i0)
        r = rng.random(n)
        ti = np.searchsorted(cum, r, side="right"); np.minimum(ti, len(I) - 1, out=ti)
        uu = rng.random(n).astype(np.float32); vv = rng.random(n).astype(np.float32)
        m = uu + vv > 1.0
        uu[m] = 1.0 - uu[m]; vv[m] = 1.0 - vv[m]
        r1 = np.sqrt(uu); b0 = (1 - r1)[:, None]; b1 = (r1 * (1 - vv))[:, None]; b2 = (r1 * vv)[:, None]
        ia = I[ti, 0]; ib = I[ti, 1]; ic = I[ti, 2]
        p = b0 * P[ia] + b1 * P[ib] + b2 * P[ic]
        nn = b0 * N[ia] + b1 * N[ib] + b2 * N[ic]
        nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
        cu = b0[:, 0] * curv[ia] + b1[:, 0] * curv[ib] + b2[:, 0] * curv[ic]
        ss = b0[:, 0] * s[ia] + b1[:, 0] * s[ib] + b2[:, 0] * s[ic]
        tl = b0[:, 0] * tlum[ia] + b1[:, 0] * tlum[ib] + b2[:, 0] * tlum[ic]
        eye = np.clip((b0[:, 0] * weye_v[ia] + b1[:, 0] * weye_v[ib] + b2[:, 0] * weye_v[ic]) * 1.6, 0, 1)
        # 上色
        diff = np.clip(nn @ L, 0, 1)
        shade = 0.36 + 0.60 * diff + 0.22 * np.clip(nn[:, 2], 0, 1)
        wc0 = np.clip((cu - 0.022) / 0.070, 0, 1) ** 0.85
        upf = np.clip((nn[:, 1] - 0.02) / 0.42, 0, 1)          # 朝上的背侧
        wc = np.clip(wc0 * 0.75 + upf * np.clip((cu - 0.014) / 0.060, 0, 1) ** 0.8 * 0.85, 0, 1)
        wr = np.clip((ss - 0.751) / 0.214, 0, 1) ** 1.1
        c = GOLD[None, :] * (1 - wc[:, None]) * (1 - wr[:, None]) + CYAN[None, :] * wc[:, None] * (1 - wr[:, None] * 0.7) + RED[None, :] * wr[:, None]
        EYECOL = np.array([0.72, 0.97, 1.0], np.float32)
        c = c * (1 - eye[:, None]) + EYECOL[None, :] * eye[:, None]
        tlf = np.clip((tl - 0.33) / 0.36, 0.60, 1.20)
        b = rng.lognormal(np.log(0.55), 0.45, n).astype(np.float32); b = np.clip(b, 0.12, 1.6)
        rr = rng.random(n).astype(np.float32)
        mid = rr < 0.012; hi = rr < 0.0015
        b[mid] = rng.uniform(1.6, 2.8, int(mid.sum())).astype(np.float32)
        b[hi] = rng.uniform(2.8, 4.6, int(hi.sum())).astype(np.float32)
        colf = np.clip(c * (shade * tlf)[:, None] * b[:, None] * (1.0 + 2.2 * eye[:, None]), 0, 1)
        sz = rng.uniform(0.42, 0.95, n).astype(np.float32)
        sz[mid] = rng.uniform(1.0, 1.5, int(mid.sum())).astype(np.float32)
        sz[hi] = rng.uniform(1.5, 2.2, int(hi.sum())).astype(np.float32)
        sz = (sz * (1.0 + 0.45 * eye)).astype(np.float32)
        fout.seek(OFF_POS + i0 * 12); p.astype(np.float32).tofile(fout)
        fout.seek(OFF_COL + i0 * 3); (colf * 255).astype(np.uint8).tofile(fout)
        fout.seek(OFF_SIZE + i0 * 4); sz.tofile(fout)
        sout.write((np.clip(ss, 0, 1) * 255).astype(np.uint8).tobytes())
        i0 += n
        if i0 % 4_000_000 == 0 or i0 == Ntot:
            print("  sampled %d/%d  (%.1fs)" % (i0, Ntot, time.time() - t0), flush=True)
    fout.close(); sout.close()
    meta = {"shot": "dragon_particles", "source": "Hunyuan3D from 即梦龙.png (white clay dragon)", "particles": int(Ntot),
            "center": [float(x) for x in ctr], "seed": a.seed, "scheme": "gold scales / cyan high-curvature (mane,fins,claws,horns) / red tail s>0.74 + baked shade + tex lum + lognormal b + bright tiers"}
    (outp.parent / (outp.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  → %s  %.1f MB  (%.1fs)" % (outp.name, outp.stat().st_size / 1048576, time.time() - t0))


if __name__ == "__main__":
    main()
