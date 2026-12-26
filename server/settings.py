# -*- coding: utf-8 -*-
"""粒子涌现 · 项目自己的配置（读项目根目录 `.env`，不依赖 manju 或任何外部项目）。

优先级：进程环境变量 > 项目 `.env` > 代码默认值。改完 `.env` 重启后端生效。

可用键：
    LLM_API_KEY / LLM_BASE_URL / LLM_MODEL                   对话 AI（制作助手；任意 OpenAI 兼容 /chat/completions）
    ARK_API_KEY / ARK_BASE_URL                               火山方舟（AI 镜头：Seedream 文生图 + Seedance 图生视频）
    ARK_IMAGE_MODEL / ARK_IMAGE_SIZE                         图片模型（默认 doubao-seedream-5-5-261028 / 1920x1080）
    ARK_VIDEO_MODEL / ARK_VIDEO_DURATION / ARK_VIDEO_RESOLUTION / ARK_AUDIO
                                                             视频模型 / 时长（4–15s）/ 分辨率（720p|1080p）/ 是否带声音

访客在制作界面「AI 设置」里填了自己的 Key 时，用访客的；没填才用这里的默认。
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"

DEFAULTS = {
    "LLM_BASE_URL": "https://api.deepseek.com/v1",
    "LLM_MODEL": "deepseek-chat",
    "ARK_BASE_URL": "https://ark.cn-beijing.volces.com/api/v3",
    "ARK_IMAGE_MODEL": "doubao-seedream-5-5-261028",
    "ARK_IMAGE_SIZE": "1920x1080",
    "ARK_VIDEO_MODEL": "doubao-seedance-2-5-flash-261115",
    "ARK_VIDEO_DURATION": "4",
    "ARK_VIDEO_RESOLUTION": "720p",
}


def _parse_env(path: Path) -> dict:
    """极简 .env 解析：KEY=VALUE、忽略 # 注释、允许引号与 export 前缀。"""
    out: dict = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return out
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        if k:
            out[k] = v
    return out


_FILE = _parse_env(ENV_FILE)


def get(name: str, default: str = "") -> str:
    """环境变量 > .env > default。"""
    env = os.environ.get(name)
    if env:
        return env
    return _FILE.get(name) or default


def cfg(name: str) -> str:
    """带代码默认值的配置读取。"""
    return get(name, DEFAULTS.get(name, ""))


def has(name: str) -> bool:
    return bool(get(name, "").strip())
