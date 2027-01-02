# -*- coding: utf-8 -*-
"""资产路径（相对本包定位，便于整体迁移）"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / "work" / "dragon"            # mesh_data.npz / feat4.npz / rig.npz / tex_0.png
SHOTS = ROOT / "shots" / "dragon"        # 点云 *.bin / *_s.u8
OUT = ROOT / "out"                       # 成片输出
RENDER_EXE = ROOT / "render" / "particle_render_path.exe"
MESH = WD / "mesh_data.npz"
FEAT = WD / "feat4.npz"
RIG = WD / "rig.npz"
ACTIONS_DIR = Path(__file__).resolve().parent / "actions"
DEFAULT_CLOUD = SHOTS / "dragon_5m_flight.bin"
