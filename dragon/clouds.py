# -*- coding: utf-8 -*-
"""clouds —— 点云装配：把静止龙点云转成「飞行帧」点云（头朝 +x）+ 尾迹星尘
    （kinematics 在飞行帧里做骨架 FK/LBS；相机在 +z 看向原点）
"""
import json
import struct
import time
from pathlib import Path

import numpy as np

from . import assets


def build_flight_cloud(src, dst=None, trail=120000, seed=20261220, verbose=True, palette="gold"):
    src = Path(src)
    dst = Path(dst) if dst is not None else src.with_name(src.stem + "_flight.bin")
    src_s = Path(str(src)[:-4] + "_s.u8")
    dst_s = Path(str(dst)[:-4] + "_s.u8")
    with open(src, "rb") as f:
        hdr = f.read(24)
    N = int(struct.unpack("<5I", hdr[4:24])[1]); MT = int(trail); Ntot = N + MT
    rng = np.random.default_rng(seed)
    t0 = time.time()
    pos = np.memmap(src, dtype=np.float32, mode="r", offset=24, shape=(N, 3))
    col = np.memmap(src, dtype=np.uint8, mode="r", offset=24 + 12 * N, shape=(N, 3))
    sz = np.memmap(src, dtype=np.float32, mode="r", offset=24 + 15 * N, shape=(N,))
    s8 = np.memmap(src_s, dtype=np.uint8, mode="r", shape=(N,))
    sout = open(dst_s, "wb")
    with open(dst, "wb") as f:
        f.write(b"PTC1"); f.write(np.array([1, Ntot, 0, 0, 0], np.uint32).tobytes())
        off_col = 24 + 12 * Ntot; off_size = 24 + 15 * Ntot
        CH = 10_000_000
        i0 = 0
        while i0 < N:
            n = min(CH, N - i0)
            p = np.array(pos[i0:i0 + n], dtype=np.float32)
            p[:, 0] = -p[:, 0]; p[:, 2] = -p[:, 2]      # 绕 Y 转 π：头朝 +x
            f.seek(24 + i0 * 12); p.tofile(f)
            f.seek(off_col + i0 * 3); np.asarray(col[i0:i0 + n], dtype=np.uint8).tofile(f)
            f.seek(off_size + i0 * 4); np.asarray(sz[i0:i0 + n], dtype=np.float32).tofile(f)
            sout.write(np.asarray(s8[i0:i0 + n], dtype=np.uint8).tobytes())
            i0 += n
        # 尾迹：沿 −x 拖出 0.03–1.15；颜色取自 palette（base→tail 渐变 + 18% accent 星屑）
        if MT > 0:
            from .palettes import get_palette
            _pal = get_palette(palette)
            c_gold = np.clip(_pal["base"] * 1.25, 0, 1).astype(np.float32)
            c_red = np.clip(_pal["tail"] * 1.15, 0, 1).astype(np.float32)
            c_cyan = np.clip(_pal["accent"] * 1.15, 0, 1).astype(np.float32)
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
                b = np.clip(rng.lognormal(np.log(0.42), 0.55, n).astype(np.float32) * fall, 0.008, 1.6)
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
    sout.close()
    # 继承源点云的质感/曝光增益（look、exposure_gain）
    gain = 1.0; look = "solid"
    _sj = Path(str(src)[:-4] + ".json")
    if _sj.exists():
        _sm = json.loads(_sj.read_text(encoding="utf-8"))
        gain = float(_sm.get("exposure_gain", 1.0)); look = _sm.get("look", "solid")
    meta = {"kind": "dragon_flight", "particles": Ntot, "dragon": N, "trail": MT, "palette": palette,
            "look": look, "exposure_gain": gain, "note": "nose +x; trail along -x; s u8 (0=trail)"}
    (dst.parent / (dst.stem + ".json")).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        print("  flight cloud: %s (N=%d + trail %d)  %.1fs" % (dst.name, N, MT, time.time() - t0))
    return dst
