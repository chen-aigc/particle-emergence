# -*- coding: utf-8 -*-
"""把 200M 粒子龙 (dragon_200m.bin) 变成「盘旋飞」点云：
   · 绕体轴 roll（bank 侧倾）→ 绕 Y 预转 α=−90°（让龙首沿飞行方向）→ 平移中心到 (R,0,0)（绕 Y 轴公转的半径）
   · 渲染时用 renderer 的 --spin 2π（绕原点 Y 轴）= 一条 360° 环飞轨迹；tangent 朝前，可循环
   · 追加 400 万「尾迹星尘」：沿轨迹后方 δ∈[0.03,1.15] rad 的弧线，金→红渐变、向外漂、渐暗
   输出 shots/dragon/dragon_orbit_204m.bin (≈3.87GB)
用法：python prep/build_dragon_orbit.py
"""
import argparse, json, sys, time
from pathlib import Path
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
SRC = ROOT / "shots" / "dragon" / "dragon_200m.bin"
DST = ROOT / "shots" / "dragon" / "dragon_orbit_204m.bin"
R_ORBIT = 1.15
BANK_DEG = 16.0      # 侧倾：绕 X 轴 roll（符号后面按观感调）
ALPHA = -np.pi / 2   # 预转：nose -x → -z（正 spin 时车头朝前）
N_TRAIL = 4_000_000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bank", type=float, default=BANK_DEG)
    ap.add_argument("--r", type=float, default=R_ORBIT)
    ap.add_argument("--trail", type=int, default=N_TRAIL)
    ap.add_argument("--seed", type=int, default=20261220)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    t0 = time.time()
    import struct
    with open(SRC, "rb") as _f:
        _hdr = _f.read(24)
    N = int(struct.unpack("<5I", _hdr[4:24])[1])
    MT = a.trail
    Ntot = N + MT
    SRC_S = Path(str(SRC)[:-4] + "_s.u8")
    DST_S = Path(str(DST)[:-4] + "_s.u8")
    print("  N=%d  sfile=%s (%d bytes)" % (N, SRC_S.name, SRC_S.stat().st_size))
    src_s = np.memmap(SRC_S, dtype=np.uint8, mode="r", shape=(N,)) if SRC_S.stat().st_size == N else None
    if src_s is None:
        print("  WARN: no s file / wrong size; swim s will be zeros")
    src_pos = np.memmap(SRC, dtype=np.float32, mode="r", offset=24, shape=(N, 3))
    src_col = np.memmap(SRC, dtype=np.uint8, mode="r", offset=24 + 12 * N, shape=(N, 3))
    src_sz = np.memmap(SRC, dtype=np.float32, mode="r", offset=24 + 15 * N, shape=(N,))
    beta = np.deg2rad(a.bank)
    cb, sb = np.cos(beta), np.sin(beta)
    ca, sa = np.cos(ALPHA), np.sin(ALPHA)
    R = a.r
    sout = open(DST_S, "wb")
    with open(DST, "wb") as f:
        f.write(b"PTC1"); f.write(np.array([1, Ntot, 0, 0, 0], np.uint32).tobytes())
        off_col = 24 + 12 * Ntot; off_size = 24 + 15 * Ntot
        CH = 10_000_000
        i0 = 0
        while i0 < N:
            n = min(CH, N - i0)
            p = np.array(src_pos[i0:i0 + n], dtype=np.float32)
            # 1) roll about X（bank）
            y = p[:, 1] * cb - p[:, 2] * sb
            z = p[:, 1] * sb + p[:, 2] * cb
            x = p[:, 0]
            # 2) rotate about Y by ALPHA
            x2 = x * ca + z * sa
            z2 = -x * sa + z * ca
            # 3) offset to orbit radius
            x2 += R
            f.seek(24 + i0 * 12); np.stack([x2, y, z2], 1).astype(np.float32).tofile(f)
            f.seek(off_col + i0 * 3); np.asarray(src_col[i0:i0 + n], dtype=np.uint8).tofile(f)
            f.seek(off_size + i0 * 4); np.asarray(src_sz[i0:i0 + n], dtype=np.float32).tofile(f)
            if src_s is not None:
                sout.write(np.asarray(src_s[i0:i0 + n], dtype=np.uint8).tobytes())
            i0 += n
            print("  base %d/%d (%.1fs)" % (i0, N, time.time() - t0), flush=True)
        # ---- 尾迹星尘 ----
        print("  trail %d ..." % MT, flush=True)
        # 颜色：余烬金 → 暗红；混 18% 青蓝星屑
        c_gold = np.array([1.0, 0.55, 0.12], np.float32); c_red = np.array([1.0, 0.20, 0.05], np.float32); c_cyan = np.array([0.30, 0.72, 1.0], np.float32)
        d = 0
        while d < MT:
            n = min(4_000_000, MT - d); d += n
            delta = (0.03 + 1.12 * rng.beta(1.0, 2.2, n)).astype(np.float32)   # 离龙尾的角度（后方）
            r = (R + rng.normal(0, 1, n).astype(np.float32) * (0.045 + 0.035 * delta) + 0.10 * delta).astype(np.float32)
            x = r * np.cos(delta); z = r * np.sin(delta)
            y = (rng.normal(0, 1, n).astype(np.float32) * (0.022 + 0.11 * delta) + 0.05 * np.sin(delta * 22.0 + 1.7)).astype(np.float32)
            tt = np.clip(delta / 1.15, 0, 1)[:, None]
            cc = c_gold[None, :] * (1 - tt) + c_red[None, :] * tt
            cy = (rng.random(n) < 0.18)
            cc = np.where(cy[:, None], c_cyan[None, :] * (0.9 - 0.4 * tt), cc).astype(np.float32)
            fall = np.exp(-delta * 2.3).astype(np.float32)
            b = rng.lognormal(np.log(0.42), 0.55, n).astype(np.float32) * fall
            b = np.clip(b, 0.008, 1.6)
            rr = rng.random(n).astype(np.float32)
            mid = rr < 0.030; hi = rr < 0.004
            b[mid] = (rng.uniform(1.2, 2.4, int(mid.sum())) * fall[mid]).astype(np.float32)
            b[hi] = (rng.uniform(2.4, 4.0, int(hi.sum())) * fall[hi]).astype(np.float32)
            col = np.clip(cc * (0.55 + 0.45 * rng.random(n).astype(np.float32))[:, None] * b[:, None], 0, 1)
            sz = rng.uniform(0.45, 1.35, n).astype(np.float32)
            sz[mid] = rng.uniform(1.4, 2.6, int(mid.sum())).astype(np.float32)
            sz[hi] = rng.uniform(2.6, 4.2, int(hi.sum())).astype(np.float32)
            f.seek(24 + (N + (d - n)) * 12); np.stack([x, y, z], 1).astype(np.float32).tofile(f)
            f.seek(off_col + (N + (d - n)) * 3); (col * 255).astype(np.uint8).tofile(f)
            f.seek(off_size + (N + (d - n)) * 4); sz.tofile(f)
        f.close()
    if src_s is None:
        sout.write(np.zeros(N, np.uint8).tobytes())
    sout.write(np.zeros(MT, np.uint8).tobytes()); sout.close()
    meta = {"shot": "dragon_orbit", "particles": Ntot, "dragon": N, "trail": MT, "R": R, "bank_deg": a.bank,
            "alpha_deg": -90, "note": "orbit via renderer --spin 6.283185 (360 deg about Y); trail behind in cloud frame"}
    (DST.parent / (DST.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  → %s  %.2f GB  (%.1fs)" % (DST.name, DST.stat().st_size / 1073741824, time.time() - t0))


if __name__ == "__main__":
    main()
