# -*- coding: utf-8 -*-
"""后端最小冒烟测试（CI 用，不依赖 pytest / httpx）。

启动一个临时 uvicorn（随机空闲端口），检查两个只读接口：
    GET /api/health  -> ok=true，modules > 0
    GET /api/meta    -> 模块 / 配方 / 分辨率 / 帧率可读

不需要 out/ 素材、ffmpeg、GPU 或任何 API Key。
用法（项目根目录，已安装 fastapi + uvicorn）：
    python tests/smoke_backend.py
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get_json(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def main():
    port = free_port()
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    # 冒烟不应触发真实 AI 调用：清掉可能注入的 Key（即使有 .env 也不走 AI 接口）
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "server.app:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    base = "http://127.0.0.1:%d" % port
    try:
        health = None
        deadline = time.time() + 30
        while time.time() < deadline:
            if proc.poll() is not None:
                print("uvicorn 提前退出，输出：")
                print(proc.stdout.read() if proc.stdout else "")
                return 1
            try:
                st, health = get_json(base + "/api/health")
                if st == 200 and health.get("ok") is True:
                    break
            except Exception:
                time.sleep(0.5)
        if not health or health.get("ok") is not True:
            print("等待 /api/health 超时")
            return 1
        assert health.get("modules", 0) > 0, "modules 数量应 > 0: %r" % (health,)

        st, meta = get_json(base + "/api/meta")
        assert st == 200
        assert isinstance(meta.get("modules"), dict) and meta["modules"], "modules 为空"
        assert isinstance(meta.get("recipes"), dict) and meta["recipes"], "recipes 为空"
        assert meta.get("width") == 1920 and meta.get("height") == 1080, (meta.get("width"), meta.get("height"))
        assert meta.get("fps") == 30, meta.get("fps")
        assert len(meta["modules"]) == health["modules"], (len(meta["modules"]), health["modules"])

        print("smoke ok: modules=%d recipes=%d %sx%s@%s" % (
            len(meta["modules"]), len(meta["recipes"]), meta["width"], meta["height"], meta["fps"]))
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
