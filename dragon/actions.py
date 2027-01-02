# -*- coding: utf-8 -*-
"""actions —— 动作模块注册表（可选）

两类动作，统一接口 `eval(t) → prm`（参数见 kinematics.PARAM_DEFAULTS）：
  · 公式动作 (kind="formula")：纯数学公式，代码在下面（flyby / approach）
  · AI 动作   (kind="ai")：AI 编排的关键帧 JSON，放在 dragon/actions/*.json，自动注册
新增公式动作：写一个 `def xxx_params(t)` 然后 `@register_formula(...)`；
新增 AI 动作：往 dragon/actions/ 放一个 json（格式见 dragon/README.md），`python -m dragon list` 可直接看到。
"""
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import assets
from .kinematics import PARAM_DEFAULTS

TAU = 2 * math.pi

DEFAULT_CAMERA = dict(dist=3.4, pitch=-2.0, yaw=0.0, fov=24.0, target_y=0.0, bloom=0.10, bloom_thresh=0.45)


@dataclass
class Action:
    name: str
    kind: str                 # "formula" | "ai"
    title: str
    desc: str
    fn: Callable[[float], dict]
    camera: dict = field(default_factory=lambda: dict(DEFAULT_CAMERA))
    camera_tracks: dict = field(default_factory=dict)   # 相机关键帧：dist/pitch/yaw/target_y（可选）
    secondary_lag: float = 0.0     # 鬃须/鳍/尾焰 跟随滞后 0..0.7（0.45 ≈ 慢 2–3 帧）
    exposure_gain: float = 1.0
    source: str = ""

    def eval(self, t):
        return self.fn(float(t))

    def camera_at(self, t):
        c = dict(self.camera)
        for k, keys in (self.camera_tracks or {}).items():
            c[k] = float(_interp(keys, float(t), "spline"))
        return c


ACTIONS = {}


def register_formula(name, title, desc, camera=None, exposure_gain=1.0):
    def deco(fn):
        cam = dict(DEFAULT_CAMERA); cam.update(camera or {})
        ACTIONS[name] = Action(name=name, kind="formula", title=title, desc=desc, fn=fn, camera=cam,
                               exposure_gain=exposure_gain, source="dragon/actions.py")
        return fn
    return deco


# ============================ 公式动作 ============================

@register_formula("flyby", "公式 · 位移飞行（横穿）",
                  "v5：左→右位移 + 上下波浪 + 掠近变大 + 切线俯仰/偏航 + 沿脊椎行波",
                  camera=dict(dist=3.4, pitch=-2.0))
def flyby_params(t):
    PX, PY0, PYA, PYC, PYP = 1.2, -0.02, 0.17, 0.95, 0.0
    PZ0, PZA, PZC, PZP = -0.10, 0.45, 0.5, -0.25
    ATT = 0.85
    x = PX * (t - 0.5)
    y = PY0 + PYA * math.sin(TAU * (PYC * t + PYP))
    z = PZ0 + PZA * math.sin(TAU * (PZC * t + PZP))
    dxt = PX
    dyt = PYA * TAU * PYC * math.cos(TAU * (PYC * t + PYP))
    dzt = PZA * TAU * PZC * math.cos(TAU * (PZC * t + PZP))
    gyaw = -math.degrees(math.atan2(dzt, dxt)) * ATT
    gpitch = math.degrees(math.atan2(dyt, math.hypot(dxt, dzt))) * ATT
    return dict(wave_amp=0.55, wave_ampz=0.42, wave_k=1.35, wave_cycles=2.2, wave_phase=0.0, wave_whip=1.10,
                head_yaw=0.0, head_end=0.30,
                root_x=x, root_y=y, root_z=z, root_bob=0.02, root_bob_cycles=1.0,
                gyaw=gyaw, gpitch=gpitch, groll=0.0)


@register_formula("approach", "公式 · 迎面游来（回头看你）",
                  "v6：头/颈骨骼 yaw 转 3/4 正脸朝镜头 + 体轴行波 + 由远及近位移（tz -0.45→+0.22）",
                  camera=dict(dist=3.2, pitch=-4.0))
def approach_params(t):
    tx = -0.02 + 0.12 * math.sin(TAU * (0.80 * t + 0.55))
    ty = 0.09 * math.sin(TAU * (0.95 * t + 0.15))
    tz = -0.45 + 0.67 * t
    hy = -(64.0 + 9.0 * math.sin(TAU * (0.85 * t + 0.25)))
    return dict(wave_amp=0.50, wave_ampz=0.36, wave_k=1.30, wave_cycles=2.0, wave_phase=0.0, wave_whip=1.10,
                head_yaw=hy, head_end=0.30,
                root_x=tx, root_y=ty, root_z=tz, root_bob=0.02, root_bob_cycles=1.0,
                gyaw=0.0, gpitch=0.0, groll=0.0)


# ============================ AI 动作（关键帧 JSON） ============================

def _interp(keys, t, mode="spline"):
    """关键帧插值。
    mode="spline"  : 非均匀 Catmull-Rom / 三次 Hermite（C1 连续：过节点速度不归零 → 流畅，无停顿感）
    mode="smooth"  : 段内 smoothstep（旧版；每段首尾速度=0 → 会一顿一顿）
    mode="linear"  : 线性（挣扎/顿挫用）
    keys = [[t0, v0], [t1, v1], ...]，v 可标量或 list。
    """
    ks = sorted(keys, key=lambda k: k[0])
    ts = [k[0] for k in ks]; vs = [k[1] for k in ks]
    n = len(ts)
    if n == 1 or t <= ts[0]:
        return vs[0]
    if t >= ts[-1]:
        return vs[-1]
    # 找区间
    i = 0
    for j in range(n - 1):
        if ts[j] <= t <= ts[j + 1]:
            i = j; break
    t0, t1 = ts[i], ts[i + 1]; v0, v1 = vs[i], vs[i + 1]
    h = t1 - t0; u = (t - t0) / max(h, 1e-9)

    def _add(a, b, w):
        if isinstance(a, (list, tuple)):
            return [x + y * w for x, y in zip(a, b)]
        return a + b * w

    def _sub(a, b):
        if isinstance(a, (list, tuple)):
            return [x - y for x, y in zip(a, b)]
        return a - b

    if mode == "linear":
        return _add(v0, _sub(v1, v0), u)
    if mode == "smooth":
        s = u * u * (3 - 2 * u)
        return _add(v0, _sub(v1, v0), s)
    # --- Catmull-Rom / Hermite（非均匀）---
    if i == 0:
        m0 = _sub(v1, v0); m0 = [x / h for x in m0] if isinstance(m0, list) else m0 / h
    else:
        m0 = _sub(vs[i + 1], vs[i - 1]); dt = ts[i + 1] - ts[i - 1]
        m0 = [x / dt for x in m0] if isinstance(m0, list) else m0 / dt
    if i + 2 >= n:
        m1 = _sub(v1, v0); m1 = [x / h for x in m1] if isinstance(m1, list) else m1 / h
    else:
        m1 = _sub(vs[i + 2], vs[i]); dt = ts[i + 2] - ts[i]
        m1 = [x / dt for x in m1] if isinstance(m1, list) else m1 / dt
    u2 = u * u; u3 = u2 * u
    h00 = 2 * u3 - 3 * u2 + 1; h10 = u3 - 2 * u2 + u; h01 = -2 * u3 + 3 * u2; h11 = u3 - u2
    if isinstance(v0, (list, tuple)):
        return [h00 * a + h10 * h * ma + h01 * b + h11 * h * mb for a, b, ma, mb in zip(v0, v1, m0, m1)]
    return h00 * v0 + h10 * h * m0 + h01 * v1 + h11 * h * m1


def load_ai_action(path):
    path = Path(path)
    spec = json.loads(path.read_text(encoding="utf-8"))
    name = spec["name"]
    base = dict(PARAM_DEFAULTS); base.update(spec.get("base", {}))
    tracks = spec.get("tracks", {})
    consts = {k: v for k, v in tracks.items() if not isinstance(v, list)}

    _mode = spec.get("ease", "spline")

    def fn(t, _spec=spec, _base=base, _tracks=tracks, _consts=consts, _mode=_mode):
        p = dict(_base); p.update(_consts)
        for k, keys in _tracks.items():
            if isinstance(keys, list):
                p[k] = _interp(keys, t * _spec.get("duration", 6.0), _mode)
        return p

    cam = dict(DEFAULT_CAMERA); cam.update(spec.get("camera", {}))
    return Action(name=name, kind="ai", title=spec.get("title", name), desc=spec.get("desc", ""), fn=fn,
                  camera=cam, camera_tracks=spec.get("camera_tracks", {}),
                  secondary_lag=float(spec.get("secondary_lag", 0.0)),
                  exposure_gain=float(spec.get("exposure_gain", 1.0)), source=str(path))


def load_ai_actions(verbose=False):
    for p in sorted(Path(assets.ACTIONS_DIR).glob("*.json")):
        try:
            a = load_ai_action(p)
            ACTIONS[a.name] = a
            if verbose:
                print("  AI action: %s ← %s" % (a.name, p.name))
        except Exception as e:  # 单个 JSON 坏了不影响其它
            print("  ! skip %s: %s" % (p.name, e))


def get_action(name):
    load_ai_actions()
    if name not in ACTIONS:
        raise KeyError("unknown action %r — 可用: %s" % (name, ", ".join(sorted(ACTIONS))))
    return ACTIONS[name]


def list_actions():
    load_ai_actions()
    return [ACTIONS[k] for k in sorted(ACTIONS)]
