# -*- coding: utf-8 -*-
"""自动绑骨架模块（auto_rig）：Hunyuan 龙 mesh → 25 脊椎关节 + 4 腿链 + top-4 蒙皮权重

流程（全自动，无手工标注）：
  1. 读 mesh + 每顶点测地参数 s (0=头 → 1=尾)  → 顶点焊接、建图
  2. 骨架：
       脊椎：从头部种子沿测地最短路 → 尾尖（Dijkstra 前驱回溯），按弧长取 25 个关节；
             每个关节 = 路径邻域内、s 相近顶点的去离群质心（迭代修剪），再平滑 → 脊柱中心线
       四肢：顶点到脊椎折线的距离 ds > 阈值 → 体素连通聚类 → 自动挑出 4 条腿（按大小/s 区间/伸出长度）；
             每条腿在簇内做测地最短路 → 取 4 个关节（3 骨）→ 挂到最近脊椎关节
  3. 蒙皮：每个顶点 → 最多 4 根骨骼权重（脊柱：沿 s 的双骨 tent 权重；腿：簇内沿骨链 tent，
             根部与脊柱权重 smoothstep 混合）→ 归一化
  4. 输出 work/dragon/rig.npz（关节/父节点/权重/腿信息）+ rig.json + 骨架叠加预览图

用法： python prep/auto_rig.py
作为模块： from auto_rig import auto_rig; rig = auto_rig(P, I, s, curv_pct=...)
"""
import argparse, json, sys, time
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding="utf-8")
from . import assets as _A
ROOT = _A.ROOT; WD = _A.WD; OUT = _A.OUT

NS = 25          # 脊椎关节数
NL = 4           # 每条腿关节数
DS_THR = 0.155   # 到脊椎距离 > 此值视为“突出物”候选
VOX = 0.03       # 体素聚类边长
MIN_LIMB = 2500  # 腿簇最少顶点
MAX_TOP = 4      # 最多腿数
ATT_S_RANGE = (0.08, 0.80)


def weld_graph(P, I, tol=0.0002):
    key = np.round(P / tol).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    Vw = len(uniq)
    Pw = np.zeros((Vw, 3), np.float32); cnt = np.zeros(Vw, np.float32)
    np.add.at(Pw, inv, P); np.add.at(cnt, inv, 1); Pw /= cnt[:, None]
    Iw = inv[I]
    u = np.concatenate([Iw[:, 0], Iw[:, 1], Iw[:, 2]]); v = np.concatenate([Iw[:, 1], Iw[:, 2], Iw[:, 0]])
    m = u != v; u = u[m]; v = v[m]
    elen = np.linalg.norm(Pw[u] - Pw[v], axis=1).astype(np.float32)
    G = coo_matrix((elen, (u, v)), shape=(Vw, Vw)).tocsr()
    return Pw, inv, cnt, u, v, elen, G


def dist_to_poly(pts, poly):
    best = np.full(len(pts), 1e9, np.float32)
    for i in range(len(poly) - 1):
        a = poly[i]; b = poly[i + 1]; ab = b - a
        t = np.clip(((pts - a) @ ab) / (ab @ ab), 0, 1)
        dd = np.linalg.norm(pts - (a + t[:, None] * ab), axis=1)
        np.minimum(best, dd, out=best)
    return best


def voxel_components(pts, vox=0.03):
    """体素连通分量: 返回每个点的分量 id (0..nc-1) 与数量"""
    key = np.round(pts / vox).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    uv = len(uniq); lut = {tuple(k): i for i, k in enumerate(uniq)}
    par = np.arange(uv)

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    for i, k in enumerate(uniq):
        for dx in (0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if (dx, dy, dz) <= (0, 0, 0): continue
                    j = lut.get((k[0] + dx, k[1] + dy, k[2] + dz))
                    if j is not None:
                        ra, rb = find(i), find(j)
                        if ra != rb: par[rb] = ra
    roots = np.array([find(i) for i in range(uv)])
    rid, cnt = np.unique(roots, return_counts=True)
    # 把 root → compact id
    m = {int(r): i for i, r in enumerate(rid)}
    comp = np.array([m[int(r)] for r in roots])[inv]
    return comp, len(rid)


def auto_rig(P, I, s, verbose=True, **kw):
    """P: (V,3) 原始坐标; I: (F,3); s: (V,) 0..1 沿体轴. 返回 rig dict."""
    ds_thr = kw.get("ds_thr", DS_THR); vox = kw.get("vox", VOX); min_limb = kw.get("min_limb", MIN_LIMB)
    t0 = time.time()
    P = np.asarray(P, np.float32); s = np.asarray(s, np.float32)
    ctr = (P.min(0) + P.max(0)) / 2.0
    Pc = P - ctr
    V = len(P)
    Pw, inv, cnt, u, v, elen, G = weld_graph(P, I)
    Vw = len(Pw); Pwc = Pw - ctr
    sw = np.zeros(Vw, np.float32); np.add.at(sw, inv, s); sw /= cnt

    # ---------------- 1) 脊椎 ----------------
    seedw = int(np.argmin(sw))
    dist, pred = dijkstra(G, directed=False, indices=seedw, return_predecessors=True)
    tailw = int(np.argmax(np.where(sw > 0.85, dist, -1)))
    path = []
    cur = tailw
    while cur != seedw and cur >= 0 and len(path) < 200000:
        path.append(cur); cur = int(pred[cur])
    path.append(seedw); path = np.array(path[::-1])
    pp = Pwc[path]
    seg = np.linalg.norm(np.diff(pp, axis=0), axis=1)
    arc = np.concatenate([[0.0], np.cumsum(seg)]); arc /= arc[-1]
    J = np.zeros((NS, 3), np.float32)
    for k in range(NS):
        c = k / (NS - 1)
        # 路径顶点按弧长不一定均匀：附近没有点时退到最近的路径点，
        # 否则空均值得到 NaN 引导，候选点全被筛掉。
        near = np.abs(arc - c) < (0.65 / (NS - 1))
        guide = pp[near].mean(0) if near.any() else pp[int(np.argmin(np.abs(arc - c)))]
        cand = np.where((np.abs(sw - c) < 0.032) & (np.linalg.norm(Pwc - guide, axis=1) < 0.22))[0]
        if len(cand) < 10:
            cand = np.where(np.abs(sw - c) < 0.05)[0]
        pts = Pwc[cand]
        mu = pts.mean(0)
        for _ in range(3):
            dd = np.linalg.norm(pts - mu, axis=1)
            # 用 <=：规则网格/圆环上点到质心的距离可能完全相同，
            # 严格小于会把点全部筛掉，导致空均值（NaN 关节）。
            keep = dd <= np.percentile(dd, 72)
            if not keep.any():
                break
            mu = pts[keep].mean(0)
        J[k] = mu
    for _ in range(3):
        J[1:-1] = 0.25 * J[:-2] + 0.5 * J[1:-1] + 0.25 * J[2:]
    if verbose:
        print("  spine joints (%d):" % NS)
        for i in range(0, NS, 4):
            print("    %2d s=%.2f (%+.2f,%+.2f,%+.2f)" % (i, i / (NS - 1), *J[i]))
    ds = dist_to_poly(Pc, J)
    if verbose:
        print("  ds pct:", np.round(np.percentile(ds, [50, 75, 90, 95, 99]), 3), " t=%.1fs" % (time.time() - t0))

    # ---------------- 2) 腿 ----------------
    cand = np.where(ds > ds_thr)[0]
    comp, nc = voxel_components(Pc[cand], vox)
    clusters = []
    for ci in range(nc):
        l = np.where(comp == ci)[0]
        if len(l) < min_limb: continue
        vi = cand[l]
        sa = s[vi].min(); smax = s[vi].max(); cen = Pc[vi].mean(0)
        att_s = float(np.median(s[vi]))  # 用中位 s 做附着位置
        clusters.append(dict(n=len(l), vi=vi, s_min=sa, s_max=smax, s_med=att_s, cen=cen, dsmax=float(ds[vi].max())))
    clusters.sort(key=lambda c: -c["n"])
    if verbose:
        print("  limb candidate clusters (%d):" % len(clusters))
        for c in clusters[:10]:
            print("    n=%6d  s=%.2f..%.2f (med %.2f)  cen=(%+.2f,%+.2f,%+.2f) dsmax=%.2f" % (c["n"], c["s_min"], c["s_max"], c["s_med"], *c["cen"], c["dsmax"]))
    # 选腿：在脊椎“下方”（y 低于该处脊椎）、够大、s 在区间内；大腿簇若合并了左右两条腿，按 z 拆分
    cands = []
    for c in clusters:
        if c["n"] < 6000 or c["dsmax"] <= 0.20: continue
        pj = int(np.clip(round(c["s_med"] * (NS - 1)), 0, NS - 1))
        if c["cen"][1] > J[pj, 1] - 0.02: continue     # 排除角/鬃/背鳍等“上方”突出物
        if not (ATT_S_RANGE[0] <= c["s_med"] <= ATT_S_RANGE[1]): continue
        zs = Pc[c["vi"], 2]; zsplit = J[pj, 2]
        zspan = float(zs.max() - zs.min())
        if len(c["vi"]) > 80000 or (zspan > 0.16 and (zs > zsplit).sum() > 6000 and (zs <= zsplit).sum() > 6000):
            # 左右腿合并 → 按 z 分开，各自再做体素连通分量
            for side in (zs > zsplit, zs <= zsplit):
                sub = c["vi"][side]
                if len(sub) < 6000: continue
                comp2, nc2 = voxel_components(Pc[sub], vox)
                for k2 in range(nc2):
                    vi2 = sub[comp2 == k2]
                    if len(vi2) < 6000: continue
                    c2 = dict(n=len(vi2), vi=vi2, s_min=float(s[vi2].min()), s_max=float(s[vi2].max()), s_med=float(np.median(s[vi2])),
                              cen=Pc[vi2].mean(0), dsmax=float(ds[vi2].max()))
                    cands.append(c2)
        else:
            cands.append(c)
    cands.sort(key=lambda c: -c["n"])
    legs = sorted(cands[:MAX_TOP], key=lambda c: c["s_med"])
    if verbose:
        print("  leg cands: ", [(c["n"], round(c["s_med"], 2), tuple(np.round(c["cen"], 2))) for c in cands[:8]])
        print("  legs selected:", [(c["n"], round(c["s_med"], 2)) for c in legs])

    # 图里按 welded 顶点算腿内最短路
    limbs = []
    for li, c in enumerate(legs):
        vi = c["vi"]
        wset = np.zeros(Vw, bool); wset[inv[vi]] = True
        # 取簇内 welded 顶点 & 边
        wid = np.where(wset)[0]
        remap = -np.ones(Vw, np.int32); remap[wid] = np.arange(len(wid))
        eu = remap[u]; ev = remap[v]
        mk = (eu >= 0) & (ev >= 0)
        Gl = coo_matrix((elen[mk], (eu[mk], ev[mk])), shape=(len(wid), len(wid))).tocsr()
        # 附着点：簇内 s 最小的 welded 顶点；末端：簇内 dist 最大
        d_in = np.full(Vw, np.nan, np.float32)
        d_att = np.full(Vw, np.inf, np.float32)
        att_w = wid[np.argmin(sw[wid])]
        tip_w = wid[np.argmax(dist[wid])]
        dl, predl = dijkstra(Gl, directed=False, indices=int(remap[att_w]), return_predecessors=True)
        if not np.isfinite(dl[remap[tip_w]]):
            tip_w = wid[np.argmax(np.where(np.isfinite(dl[remap[wid]]), dl[remap[wid]], -1))]
        pth = []; cur = int(remap[tip_w])
        while cur != int(remap[att_w]) and cur >= 0:
            pth.append(cur); cur = int(predl[cur])
        pth.append(int(remap[att_w])); pth = np.array(pth[::-1])
        seg = np.linalg.norm(np.diff(Pwc[wid[pth]], axis=0), axis=1)
        arc_l = np.concatenate([[0], np.cumsum(seg)]); L = arc_l[-1]
        jl = []
        for q in np.linspace(0, 1, NL):
            idxp = pth[np.argmin(np.abs(arc_l - q * L))]
            jl.append(Pwc[wid[idxp]])
        jl = np.array(jl, np.float32)
        # 与脊柱连接：父 = 最近脊柱关节（按 attach 点）
        pj = int(np.clip(round(sw[att_w] * (NS - 1)), 0, NS - 1))
        # 附着点向脊柱节点靠一点（避免腿根悬空）: 用 att 点本身
        jl[0] = 0.5 * jl[0] + 0.5 * J[pj]
        limbs.append(dict(jl=jl, parent_spine=pj, wid=wid, d_l=dl, L=float(L), n=c["n"], s_med=float(c["s_med"])))
        if verbose:
            print("    leg %d: n=%d  attach_s=%.2f  L=%.3f  spine_parent=%d  jl0=(%.2f,%.2f,%.2f) tip=(%.2f,%.2f,%.2f)" % (
                li, c["n"], sw[att_w], L, pj, *jl[0], *jl[-1]))

    # ---------------- 3) 骨骼表 ----------------
    # joints: 0..NS-1 spine; 然后每腿 NL 个
    joints = [J[i] for i in range(NS)]
    parent = [-1] + [i - 1 for i in range(1, NS)]
    names = ["spine_%02d" % i for i in range(NS)]
    bone_kind = ["spine"] * NS
    limb_joint_idx = []
    for li, lm in enumerate(limbs):
        base = len(joints)
        for k in range(NL):
            joints.append(lm["jl"][k]); names.append("leg%d_%d" % (li, k)); bone_kind.append("leg")
            parent.append(lm["parent_spine"] if k == 0 else base + k - 1)
        limb_joint_idx.append(list(range(base, base + NL)))
    joints = np.array(joints, np.float32)
    parent = np.array(parent, np.int32); NJ = len(joints)

    # ---------------- 4) 蒙皮权重 ----------------
    # 脊柱 tent 权重（按 s）
    f = np.clip(s * (NS - 1), 0, NS - 1)
    i0 = np.floor(f).astype(int).clip(0, NS - 2); t = (f - i0)[:, None]
    w_sp = np.zeros((V, NS), np.float32)
    w_sp[np.arange(V), i0] += (1 - t)[:, 0] if t.ndim == 2 else (1 - t)
    w_sp[np.arange(V), i0 + 1] += t[:, 0] if t.ndim == 2 else t
    W = np.zeros((V, NJ), np.float32); W[:, :NS] = w_sp
    for li, lm in enumerate(limbs):
        wid = lm["wid"]; base = limb_joint_idx[li][0]
        d = np.array(lm["d_l"], np.float32)   # 到附着点簇内测地距离 (inf 无效)
        ok = np.isfinite(d)
        wl = np.zeros(len(wid), np.float32)
        L = lm["L"]
        # 沿骨链参数 u = d/L → 4 关节 tent
        u = np.clip(np.where(ok, d / max(L, 1e-6), 0) * (NL - 1), 0, NL - 1)
        k0 = np.floor(u).astype(int).clip(0, NL - 2); tt = (u - k0)
        # 顶点 → 原顶点索引
        ov = inv[wid]
        # 混合：离附着点越远越属于腿
        wl = np.clip(np.where(ok, d / max(L, 1e-6), 0) / 0.30, 0, 1) ** 1.5
        # 守卫：簇里混入的远段顶点（s 偏离簇中位 > .14，如尾尖）不绑腿，保留脊柱权重
        wl = np.where(np.abs(s[ov] - lm.get("s_med", 0.0)) < 0.14, wl, 0.0).astype(np.float32)
        # 先把 spine 权重缩放 (1-wl)
        W[ov, :NS] *= (1 - wl)[:, None]
        W[ov, base + k0] += wl * (1 - tt)
        W[ov, base + k0 + 1] += wl * tt
    # top-4
    idx4 = np.argsort(-W, axis=1)[:, :4]
    wt4 = np.take_along_axis(W, idx4, axis=1)
    wt4 /= np.maximum(wt4.sum(1, keepdims=True), 1e-9)
    if verbose:
        print("  weights: verts %d bones %d  (%.1fs)" % (V, NJ, time.time() - t0))

    rig = dict(joints=joints, parent=parent, names=np.array(names), kind=np.array(bone_kind), limb_joint_idx=np.array(limb_joint_idx, np.int32).reshape(len(limbs), NL),
               widx=idx4.astype(np.int16), wwt=wt4.astype(np.float16), ctr=ctr.astype(np.float32),
               nspine=NS, nleg=len(limbs), nl=NL, s=s.astype(np.float32), ds=ds.astype(np.float32),
               limb_attach_s=[float(sw[lm["wid"][0]]) for lm in limbs], limb_parent=[int(lm["parent_spine"]) for lm in limbs])
    return rig


def overlay_preview(rig, out_png=None):
    """把骨架画在 200M 静帧上（俯视正面 1920x1080: dist 2.4 fov24 yaw0 pitch0 targetY0）"""
    bg_path = OUT / "dragon_particles_200m_still.png"
    sc = (1080 / 2) / np.tan(np.radians(12.0)) / 2.4
    ctr = rig["ctr"]; J = rig["joints"] + ctr  # centered coords → raw
    def scr(p):
        return (960 + (p[0] - ctr[0]) * sc, 540 - (p[1] - ctr[1]) * sc)
    if bg_path.exists():
        im = Image.open(bg_path).convert("RGB")
    else:
        im = Image.new("RGB", (1920, 1080), (5, 6, 9))
    dr = ImageDraw.Draw(im); parent = rig["parent"]; kind = rig["kind"]
    cols = {"spine": (90, 235, 255), "leg": (255, 180, 60)}
    # 画骨骼线段
    for j in range(len(J)):
        p = parent[j]
        if p < 0: continue
        c = cols.get(str(kind[j]), (255, 120, 200))
        a = scr(J[p]); b = scr(J[j])
        dr.line([a, b], fill=c, width=4)
    for j in range(len(J)):
        c = cols.get(str(kind[j]), (255, 120, 200))
        a = scr(J[j]); r = 6 if kind[j] == "spine" and (j % 3 == 0 or j == 0) else 4
        dr.ellipse([a[0] - r - 2, a[1] - r - 2, a[0] + r + 2, a[1] + r + 2], fill=(15, 18, 24), outline=c, width=2)
    dr.text((24, 20), "auto-rig: spine (cyan, %d joints) + %d legs (amber, %d joints each)" % (rig["nspine"], rig["nleg"], rig["nl"]), fill=(200, 220, 230))
    if out_png is None: out_png = OUT / "dragon_rig_skeleton.png"
    im.save(out_png); return out_png


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ds-thr", type=float, default=DS_THR)
    ap.add_argument("--out", default=str(WD / "rig.npz"))
    a = ap.parse_args(argv)
    d = np.load(WD / "mesh_data.npz"); P = d["P"]; I = d["I"]
    f = np.load(WD / "feat4.npz"); s = f["s"]
    rig = auto_rig(P, I, s, ds_thr=a.ds_thr)
    np.savez(a.out, **rig)
    meta = {"module": "auto_rig", "nspine": int(rig["nspine"]), "nleg": int(rig["nleg"]), "nl": int(rig["nl"]),
            "nj": int(len(rig["joints"])), "weights": "top4 per vertex",
            "limb_attach_s": [round(x, 3) for x in rig["limb_attach_s"]], "limb_parent": [int(x) for x in rig["limb_parent"]]}
    (WD / "rig.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    p = overlay_preview(rig, OUT / "dragon_rig_skeleton.png")
    print("  →", a.out, " + rig.json +", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
