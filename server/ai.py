# -*- coding: utf-8 -*-
"""粒子涌现 · 自带 AI 客户端（只用 Python 标准库，不依赖 manju / 任何第三方 SDK）。

- chat_completion(...)  OpenAI 兼容的 /chat/completions（DeepSeek、通义、Kimi、智谱、Ollama…）
- generate_image(...)   火山方舟 Seedream 文生图 → 文件
- generate_video(...)   火山方舟 Seedance 图生视频（首帧）→ 文件

Key / 地址 / 模型都由调用方传入：要么来自项目的 `.env`（server/settings.py），
要么是访客在制作界面「AI 设置」里填的自己的 Key。
"""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path


class ProviderError(Exception):
    """外部 AI 服务报错（消息里带 HTTP 码与返回片段，方便前端直接显示）。"""

    def __init__(self, message: str, status=None):
        super().__init__(message)
        self.status = status


def _check_base(base: str, what: str) -> str:
    b = str(base or "").strip().rstrip("/")
    if not re.match(r"^https?://", b, re.I):
        raise ProviderError("%s 的 Base URL 要以 http:// 或 https:// 开头" % what)
    return b


def _request_json(method: str, url: str, payload=None, key: str = "", timeout: int = 60, what: str = "AI"):
    """发一个 JSON 请求；HTTP 错误转成带状态码的 ProviderError。"""
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:500]
        if "ModelNotOpen" in body:
            raise ProviderError(
                "%s：模型没开通 —— 请在火山方舟控制台「开通管理」里开通对应模型（控制台能查到 ≠ 已开通）" % what,
                exc.code) from exc
        raise ProviderError("%s 接口报错 %s：%s" % (what, exc.code, body), exc.code) from exc
    except ProviderError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ProviderError("%s 请求失败：%s" % (what, exc)) from exc


def _download(url: str, out_path: str, timeout: int = 300, what: str = "AI") -> Path:
    """下载结果到 out_path（先写 .part 再改名，避免半截文件）。"""
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "Mozilla/5.0")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except Exception as exc:  # noqa: BLE001
        raise ProviderError("下载%s结果失败：%s" % (what, exc)) from exc
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".part")
    tmp.write_bytes(raw)
    size = tmp.stat().st_size
    if size < 512:
        tmp.unlink(missing_ok=True)
        raise ProviderError("下载%s结果失败：文件太小（%d 字节）" % (what, size))
    tmp.replace(p)
    return p


# ---------------------------------------------------------------- 对话（制作助手）
def chat_completion(messages, *, api_key: str, base_url: str, model: str, timeout: int = 120, json_mode: bool = True):
    """POST {base}/chat/completions；json_mode=True 时带 response_format=json_object。返回原始响应 dict。"""
    base = _check_base(base_url, "对话 AI")
    key = str(api_key or "").strip()
    if not key:
        raise ProviderError("没有可用的对话 AI API Key")
    payload = {"model": model or "deepseek-chat", "messages": messages,
               "temperature": 0.3, "max_tokens": 2400, "stream": False}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    return _request_json("POST", base + "/chat/completions", payload, key=key, timeout=timeout, what="对话 AI")


# ---------------------------------------------------------------- 图片（Seedream 文生图）
def generate_image(prompt: str, out_path: str, *, api_key: str, base_url: str, model: str,
                   size: str = "1920x1080", timeout: int = 180) -> Path:
    """Seedream 文生图：POST /images/generations → url / b64_json → 写入 out_path。"""
    base = _check_base(base_url, "火山方舟")
    key = str(api_key or "").strip()
    if not key:
        raise ProviderError("没有可用的火山方舟 ARK API Key")
    payload = {"model": model, "prompt": str(prompt or "")[:8000], "size": size or "1920x1080",
               "response_format": "url", "watermark": False}
    try:
        data = _request_json("POST", base + "/images/generations", payload, key=key, timeout=timeout, what="Seedream 文生图")
    except ProviderError as exc:
        # 个别模型/版本不认 watermark 字段 → 去掉重试一次
        if "watermark" in str(exc) and "InvalidParameter" in str(exc):
            payload.pop("watermark", None)
            data = _request_json("POST", base + "/images/generations", payload, key=key, timeout=timeout, what="Seedream 文生图")
        else:
            raise
    items = data.get("data") or []
    if not items:
        raise ProviderError("Seedream 没有返回图片数据：%s" % str(data)[:300])
    item = items[0] or {}
    b64 = item.get("b64_json") or ""
    url = item.get("url") or ""
    if b64:
        raw = base64.b64decode(b64)
        if len(raw) < 512:
            raise ProviderError("Seedream 返回的图片太小（%d 字节）" % len(raw))
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
        return p
    if url:
        return _download(url, out_path, timeout=timeout, what="图片")
    raise ProviderError("Seedream 返回里既没有 url 也没有 b64_json：%s" % str(item)[:300])


# ---------------------------------------------------------------- 视频（Seedance 图生视频）
def _image_data_url(image) -> str:
    """本地图片转 data URL；已经是 URL 就原样返回。"""
    p = Path(str(image))
    if p.exists():
        raw = p.read_bytes()
        ext = p.suffix.lower().lstrip(".") or "png"
        if ext == "jpg":
            ext = "jpeg"
        return "data:image/%s;base64,%s" % (ext, base64.b64encode(raw).decode("ascii"))
    return str(image)


def generate_video(image, prompt: str, out_path: str, *, api_key: str, base_url: str, model: str,
                   duration: int = 4, resolution: str = "720p", audio: bool = False,
                   timeout: int = 900, poll_interval: int = 5) -> Path:
    """Seedance 图生视频（首帧）：POST /contents/generations/tasks → 轮询 → 下载 mp4。"""
    base = _check_base(base_url, "火山方舟")
    key = str(api_key or "").strip()
    if not key:
        raise ProviderError("没有可用的火山方舟 ARK API Key")
    res = "1080p" if str(resolution or "").lower() in ("1080p", "1080") else "720p"
    try:
        secs = int(round(float(duration or 0)))
    except (TypeError, ValueError):
        secs = 4
    if secs <= 0:
        secs = 4
    secs = max(4, min(15, secs))          # Seedance 最短 4 秒；上限按 15 秒兜底
    payload = {
        "model": model,
        "content": [
            {"type": "text", "text": str(prompt or "")[:2500]},
            {"type": "image_url", "image_url": {"url": _image_data_url(image)}, "role": "first_frame"},
        ],
        "ratio": "adaptive",              # 图生视频保持首帧比例
        "duration": secs,
        "resolution": res,
        "generate_audio": bool(audio),
    }
    created = _request_json("POST", base + "/contents/generations/tasks", payload, key=key, timeout=60, what="Seedance 图生视频")
    task_id = created.get("id")
    if not task_id:
        raise ProviderError("Seedance 没有返回任务 id：%s" % str(created)[:200])
    deadline = time.time() + timeout
    last = "?"
    while time.time() < deadline:
        time.sleep(poll_interval)
        item = _request_json("GET", base + "/contents/generations/tasks/" + str(task_id), key=key, timeout=60, what="Seedance 任务查询")
        status = str(item.get("status") or "").lower()
        last = status or last
        if status in ("failed", "expired", "cancelled"):
            raise ProviderError("Seedance 生成失败：%s" % (item.get("error") or status))
        if status != "succeeded":
            continue
        url = ""
        body = item.get("content") or {}
        if isinstance(body, dict):
            url = body.get("video_url") or body.get("url") or ""
        if not url:
            for k in ("video_url", "url", "file_url"):
                if isinstance(item.get(k), str) and item[k]:
                    url = item[k]
                    break
        if not url:
            raise ProviderError("Seedance 任务成功但没找到视频地址：%s" % str(item)[:300])
        return _download(url, out_path, timeout=300, what="视频")
    raise ProviderError("Seedance 等待超时（%d 秒，最后状态 %s）" % (timeout, last))
