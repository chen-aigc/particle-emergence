# -*- coding: utf-8 -*-
"""2 亿粒子龙 → 「飞行位移」点云（不绕圈）：
   · 把 centering 后的龙绕 Y 转 π（头朝 +x = 前进方向）
   · 追加 4M 尾迹星尘：沿 −x 方向（身后）拖出 0.03–1.15 的尘带，金→红渐变 + 18% 青蓝星屑
   · 每粒 s（0 头 → 1 尾）另存 u8 → 渲染器 --sfile 做沿脊椎的行波
   输出 shots/dragon/dragon_flight_204m.bin + _s.u8
用法：python prep/build_dragon_flight.py
"""
import argparse, json, struct, sys, time
from pathlib import Path
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(r"D:\deepseek文件区\粒子涌现")
SRC = ROOT / "shots" / "dragon" / "dragon_200m.bin"
SRC_S = ROOT / "shots" / "dragon" / "dragon_200m_s.u8"
DST = ROOT / "shots" / "dragon" / "dragon_flight_204m.bin"
DST_S = ROOT / "shots" / "dragon" / "dragon_flight_204m_s.u8"
MT = 4_000_000


def main():
    global SRC, SRC_S, DST, DST_S, MT
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC))
    ap.add_argument("--dst", default="")
    ap.add_argument("--trail", type=int, default=MT)
    ap.add_argument("--seed", type=int, default=20261220)
    a = ap.parse_args()
    SRC = Path(a.src); SRC_S = Path(str(SRC)[:-4] + "_s.u8")
    DST = Path(a.dst) if a.dst else Path(str(SRC).replace(".bin", "_flight.bin"))
    DST_S = Path(str(DST)[:-4] + "_s.u8")
    MT = a.trail
    rng = np.random.default_rng(a.seed)
    t0 = time.time()
    with open(SRC, "rb") as f:
        hdr = f.read(24)
    N = int(struct.unpack("<5I", hdr[4:24])[1])
    Ntot = N + MT
    print("  N=%d  trail=%d  total=%d" % (N, MT, Ntot))
    pos = np.memmap(SRC, dtype=np.float32, mode="r", offset=24, shape=(N, 3))
    col = np.memmap(SRC, dtype=np.uint8, mode="r", offset=24 + 12 * N, shape=(N, 3))
    sz = np.memmap(SRC, dtype=np.float32, mode="r", offset=24 + 15 * N, shape=(N,))
    s8 = np.memmap(SRC_S, dtype=np.uint8, mode="r", shape=(N,))
    sout = open(DST_S, "wb")
    with open(DST, "wb") as f:
        f.write(b"PTC1"); f.write(np.array([1, Ntot, 0, 0, 0], np.uint32).tobytes())
        off_col = 24 + 12 * Ntot; off_size = 24 + 15 * Ntot
        CH = 10_000_000
        i0 = 0
        while i0 < N:
            n = min(CH, N - i0)
            p = np.array(pos[i0:i0 + n], dtype=np.float32)
            p[:, 0] = -p[:, 0]; p[:, 2] = -p[:, 2]
            f.seek(24 + i0 * 12); p.tofile(f)
            f.seek(off_col + i0 * 3); np.asarray(col[i0:i0 + n], dtype=np.uint8).tofile(f)
            f.seek(off_size + i0 * 4); np.asarray(sz[i0:i0 + n], dtype=np.float32).tofile(f)
            sout.write(np.asarray(s8[i0:i0 + n], dtype=np.uint8).tobytes())
            i0 += n
            print("  base %d/%d (%.1fs)" % (i0, N, time.time() - t0), flush=True)
        # trail
        c_gold = np.array([1.0, 0.55, 0.12], np.float32); c_red = np.array([1.0, 0.20, 0.05], np.float32); c_cyan = np.array([0.30, 0.72, 1.0], np.float32)
        d = 0
        while d < MT:
            n = min(4_000_000, MT - d); d += n
            delta = (0.03 + 1.12 * rng.beta(1.0, 2.2, n)).astype(np.float32)
            x = (-0.56 - delta * 0.95 + rng.normal(0, 1, n).astype(np.float32) * (0.05 + 0.06 * delta)).astype(np.float32)
            y = (rng.normal(0, 1, n).astype(np.float32) * (0.025 + 0.13 * delta) + 0.06 * np.sin(delta * 18.0 + 0.7)).astype(np.float32)
            z = (rng.normal(0, 1, n).astype(np.float32) * (0.03 + 0.09 * delta)).astype(np.float32)
            tt = np.clip(delta / 1.15, 0, 1)[:, None]
            cc = c_gold[None, :] * (1 - tt) + c_red[None, :] * tt
            cy = rng.random(n) < 0.18
            cc = np.where(cy[:, None], c_cyan[None, :] * (0.9 - 0.4 * tt), cc).astype(np.float32)
            fall = np.exp(-delta * 2.2).astype(np.float32)
            b = rng.lognormal(np.log(0.42), 0.55, n).astype(np.float32) * fall
            b = np.clip(b, 0.008, 1.6)
            rr = rng.random(n).astype(np.float32)
            mid = rr < 0.030; hi = rr < 0.004
            b[mid] = (rng.uniform(1.2, 2.4, int(mid.sum())) * fall[mid]).astype(np.float32)
            b[hi] = (rng.uniform(2.4, 4.0, int(hi.sum())) * fall[hi]).astype(np.float32)
            colo = np.clip(cc * (0.55 + 0.45 * rng.random(n).astype(np.float32))[:, None] * b[:, None], 0, 1)
            szi = rng.uniform(0.45, 1.35, n).astype(np.float32)
            szi[mid] = rng.uniform(1.4, 2.6, int(mid.sum())).astype(np.float32)
            szi[hi] = rng.uniform(2.6, 4.2, int(hi.sum())).astype(np.float32)
            f.seek(24 + (N + d - n) * 12); np.stack([x, y, z], 1).astype(np.float32).tofile(f)
            f.seek(off_col + (N + d - n) * 3); (colo * 255).astype(np.uint8).tofile(f)
            f.seek(off_size + (N + d - n) * 4); szi.tofile(f)
            sout.write(np.zeros(n, np.uint8).tobytes())
        f.close()
    sout.close()
    meta = {"shot": DST.stem, "particles": Ntot, "dragon": N, "trail": MT,
            "note": "nose +x; trail along -x; s u8 file (0=trail)"}
    (DST.parent / (DST.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  → %s %.2f GB  (%.1fs)" % (DST.name, DST.stat().st_size / 1073741824, time.time() - t0))


if __name__ == "__main__":
    main()
