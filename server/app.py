# -*- coding: utf-8 -*-
"""粒子涌现 · 后端 API（FastAPI）—— 独立项目，不依赖 manju / 漫剧。

统一接口（2026-12-26）：渲染拼片 与 AI 生成镜头 走同一套任务接口。
AI 能力由 server/ai.py 直接调用外部接口（OpenAI 兼容对话 / 火山方舟文生图 + 图生视频，仅用标准库）；
默认 Key 读项目根目录 .env（server/settings.py），访客也可在制作界面「AI 设置」里填自己的。

    GET  /api/health                 后端在线？
    GET  /api/meta                   模块 / 配方 / 尺寸（读 film/modules.json + recipes.json）
    GET  /api/modules                素材库（AI 生成过的镜头，前端模块 shape 的数组）
    POST /api/jobs                   提交任务：{"type":"assemble","recipe":{...}} 或 {"type":"ai","prompt":"...","motion":"..."}
    GET  /api/jobs?type=&limit=      任务列表（两种类型统一排序，新的在前）
    GET  /api/jobs/{id}              单个任务：status / stage / elapsed / log 尾 / url / module ...
    DELETE /api/jobs/{id}            取消
    POST /api/assistant              AI 助手：{"message","history","recipe"} → {"reply","recipe","ai_clip"}
    GET  /api/data                   前端数据（模块 / 配方 / 统计 / 最近渲染，带缓存）
    GET  /media/{path}               out/ 下视频/图片，支持 Range 206
    /                                web/dist 静态前端

自带 AI（BYOK，可选字段）：/api/assistant 可带 llm={api_key,base_url,model}（任意 OpenAI 兼容）；
                            /api/jobs {type:"ai",...} 可带 ark={api_key,base_url,image_model,video_model}；
                            不带就用项目 .env 的默认（LLM_* / ARK_*）。

兼容别名（老调用还能用，内部走同一套）：
    POST /api/render                  = POST /api/jobs {type:"assemble", recipe:<flattened recipe>}
    POST /api/ai/clip                 = POST /api/jobs {type:"ai", ...}
    GET  /api/ai/jobs/{id}            = GET /api/jobs/{id}
    GET  /api/ai/modules              = GET /api/modules

启动（在 粒子涌现 根目录，用项目自己的 .venv）：
    .venv\\Scripts\\python.exe -X utf8 -m uvicorn server.app:app --host 127.0.0.1 --port 8787
"""
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

_SERVER_DIR = Path(__file__).resolve().parent
if str(_SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(_SERVER_DIR))
import ai as ai_client      # noqa: E402  本项目的 AI 客户端（只用标准库，不依赖 manju）
import settings             # noqa: E402  读项目根目录 .env（server/settings.py）

ROOT = Path(__file__).resolve().parent.parent      # 粒子涌现/
OUT = ROOT / "out"
FILM = ROOT / "film"
DIST = ROOT / "web" / "dist"
JOBS_DIR = ROOT / "server" / "jobs"
JOBS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="粒子涌现 · API", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ================================================================ 统一任务模型
# 一个 JOBS 表装两种任务：type = "assemble" | "ai"
#   assemble：排进 ORDER，由 _worker 线程串行跑 prep/assemble_film.py
#   ai      ：独立线程跑 Seedream 文生图 → Seedance 图生视频（同时只允许一条）
JOBS: dict = {}
ORDER: deque = deque()
_cond = threading.Condition()
_worker_started = False


def _public_job(j: dict) -> dict:
    """去掉内部字段（_proc）与密钥（ark：访客自带的火山方舟 Key）再给前端。"""
    return {k: v for k, v in j.items() if not k.startswith("_") and k not in ("ark", "llm")}


def _now_job(j: dict) -> None:
    """收尾：统一算 elapsed。"""
    j["ended"] = time.time()
    j["elapsed"] = round(j["ended"] - (j.get("started") or j["ended"]), 1)


def _find_tool(name):
    """和 assemble_film.tool() 一个口径：PATH 找不到就翻 WinGet 的 Gyan.FFmpeg 目录。"""
    p = shutil.which(name)
    if p:
        return p
    import glob
    hits = glob.glob(r"C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg*\**\%s.exe" % name,
                     recursive=True)
    if hits:
        return hits[0]
    raise RuntimeError("找不到 " + name)


# ---------------------------------------------------------------- assemble worker
def _worker():
    """单线程串行跑拼片任务（1080p xfade ffmpeg 同时跑两个只会互相拖慢）。"""
    while True:
        with _cond:
            while not ORDER:
                _cond.wait()
            jid = ORDER.popleft()
            job = JOBS.get(jid)
            if not job or job["status"] == "cancelled":
                continue
            job["status"] = "running"
            job["started"] = time.time()
            job["stage"] = "启动 ffmpeg 拼片"
            rj = JOBS_DIR / (jid + ".json")
            rj.write_text(json.dumps(job["recipe"], ensure_ascii=False, indent=1), encoding="utf-8")
            out_name = "cut_%s.mp4" % jid
            outp = OUT / out_name
            cmd = [sys.executable, "-X", "utf8", str(ROOT / "prep" / "assemble_film.py"),
                   "--recipe-json", str(rj), "--out", str(outp), "--no-gif", "--no-sheet"]
        proc = None
        try:
            env = dict(**__import__("os").environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
            proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace", bufsize=1, env=env)
            job["_proc"] = proc
            for line in proc.stdout:                      # 逐行收日志，前端轮询看得到
                line = line.rstrip("\n")
                if not line.strip():
                    continue
                job["log"].append(line[:500])
                if len(job["log"]) > 300:
                    del job["log"][:150]
                if "渲染中" in line:
                    job["stage"] = "ffmpeg 编码中"
                elif "成片 →" in line:
                    job["stage"] = "写时间线"
                elif "配方 " in line:
                    job["stage"] = "读取素材 / 探测时长"
            rc = proc.wait()
            if job["status"] == "cancelled":
                job["stage"] = "已取消"
            elif rc == 0 and outp.exists():
                job["status"] = "done"; job["stage"] = "完成"
                job["url"] = "/media/" + out_name
                job["size_mb"] = round(outp.stat().st_size / 1048576, 2)
                job["timeline"] = "/media/" + outp.stem + "_timeline.json"
            else:
                job["status"] = "failed"; job["stage"] = "失败"
                job["error"] = "assemble_film 退出码 %s（看日志尾）" % rc
        except Exception as exc:  # noqa: BLE001
            if job["status"] != "cancelled":
                job["status"] = "failed"; job["stage"] = "失败"; job["error"] = repr(exc)[:500]
        finally:
            job.pop("_proc", None)
            _now_job(job)
            try:
                if proc and proc.poll() is None:
                    proc.kill()
            except Exception:  # noqa: BLE001
                pass


def _ensure_worker():
    global _worker_started
    with _cond:
        if not _worker_started:
            threading.Thread(target=_worker, name="pe-render-worker", daemon=True).start()
            _worker_started = True


# ---------------------------------------------------------------- ai worker（自带实现，不依赖 manju）
def _ai_settings(ark=None):
    """本次 AI 任务用的火山方舟配置：访客自带的 ark 优先，否则用项目 .env。

    返回 (key, base, image_model, video_model, is_own_key)。
    """
    own = isinstance(ark, dict) and bool(str(ark.get("api_key") or "").strip())
    if own:
        key = str(ark.get("api_key")).strip()
        base = str(ark.get("base_url") or "").strip() or settings.cfg("ARK_BASE_URL")
        image_model = str(ark.get("image_model") or "").strip() or settings.cfg("ARK_IMAGE_MODEL")
        video_model = str(ark.get("video_model") or "").strip() or settings.cfg("ARK_VIDEO_MODEL")
        return key, base, image_model, video_model, True
    return (settings.get("ARK_API_KEY", "").strip(), settings.cfg("ARK_BASE_URL"),
            settings.cfg("ARK_IMAGE_MODEL"), settings.cfg("ARK_VIDEO_MODEL"), False)


def _ai_run(job, prompt, motion):
    """后台线程：Seedream 出首帧（约 ¥0.2）→ Seedance 图生视频（约 ¥2.4）→ 注册成可拼片的模块。

    直接调火山方舟（server/ai.py，只用标准库）；访客带了 ark 就用访客的 Key/模型/地址，
    否则用项目 `.env`。任务表对外返回时已去掉 ark，不会把 Key 回传给前端。
    """
    secs = 4
    try:
        key, base, image_model, video_model, own = _ai_settings(job.get("ark"))
        if not key:
            raise RuntimeError("没有可用的 ARK Key：在制作界面「AI 设置」里填你自己的，或在 粒子涌现/.env 配 ARK_API_KEY")
        if not re.match(r"^https?://", base, re.I):
            raise RuntimeError("ARK 接口地址要以 http:// 或 https:// 开头")
        job["log"].append("AI 服务：火山方舟 %s（%s）" % (base.rstrip("/"), "访客自带 Key" if own else ".env 默认 Key"))
        aid = job["id"]
        png = OUT / ("ai_%s_first.png" % aid)
        mp4 = OUT / ("ai_%s.mp4" % aid)
        job["stage"] = "Seedream 文生图…"
        ai_client.generate_image(prompt.strip(), str(png), api_key=key, base_url=base, model=image_model,
                                 size=settings.cfg("ARK_IMAGE_SIZE"))
        job["log"].append("首帧已出：%s" % png.name)
        if job["status"] == "cancelled":
            return
        try:
            secs = max(4, min(15, int(float(settings.get("ARK_VIDEO_DURATION", "4") or 4))))
        except (TypeError, ValueError):
            secs = 4
        job["stage"] = "Seedance 图生视频（%ds）…" % secs
        mp = (motion or "").strip() or (prompt.strip() + "；镜头缓缓推进，粒子与光点流动，主体清晰，电影感光影")
        audio = str(settings.get("ARK_AUDIO", "off") or "").strip().lower() in ("1", "on", "true", "native", "yes")
        ai_client.generate_video(str(png), mp, str(mp4), api_key=key, base_url=base, model=video_model,
                                 duration=secs, resolution=settings.cfg("ARK_VIDEO_RESOLUTION"), audio=audio)
        if job["status"] == "cancelled":
            return
        if not mp4.exists():
            raise RuntimeError("没有生成视频文件")
        # 写进 film/modules.json → 拼片器 / assemble_film 都能直接用它
        reg_path = FILM / "modules.json"
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        mid = "ai_%s" % aid
        title = "AI · " + ((prompt.strip().replace("\n", " ")[:16]) or "生成镜头")
        reg.setdefault("modules", {})[mid] = {"title": title, "file": mp4.name, "kind": "AI 生成", "at": 2.0}
        reg_path.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
        job["module"] = {"id": mid, "title": title, "kind": "AI", "kindLabel": "AI 生成",
                         "dur": float(secs), "file": mp4.name, "poster": "", "particles": None}
        job["url"] = "/media/" + mp4.name
        job["size_mb"] = round(mp4.stat().st_size / 1048576, 2)
        job["status"] = "done"; job["stage"] = "完成"
    except Exception as exc:  # noqa: BLE001
        if job["status"] != "cancelled":
            job["status"] = "failed"; job["stage"] = "失败"; job["error"] = repr(exc)[:600]
    finally:
        _now_job(job)


# ================================================================ 提交 / 查询 / 取消（统一）
class JobIn(BaseModel):
    """统一提交体：type=assemble 用 recipe；type=ai 用 prompt / motion。"""
    type: str = "assemble"
    recipe: dict | None = None
    prompt: str = ""
    motion: str = ""
    ark: dict | None = None      # 可选：访客自己的火山方舟 Key / 模型（{"api_key","base_url","image_model","video_model"}）


class RenderIn(BaseModel):
    """老 /api/render 的扁平配方体（兼容别名用）。"""
    name: str = "my_cut"
    title: str = "我的拼片"
    modules: list
    transitions: list = []
    transition: float = 0.4
    fade_in: float = 0.5
    fade_out: float = 0.6
    crf: int = 17
    params: list = []


class AiIn(BaseModel):
    """老 /api/ai/clip 的体（兼容别名用）。"""
    prompt: str
    motion: str = ""
    ark: dict | None = None


def _create_assemble(recipe_in: dict) -> dict:
    """校验 recipe → 建 assemble 任务 → 入队 → 返回 job。"""
    reg = json.loads((FILM / "modules.json").read_text(encoding="utf-8"))
    known = reg.get("modules", {})
    mods = [str(m) for m in (recipe_in.get("modules") or [])]
    if not mods:
        raise HTTPException(400, "拼片器是空的：至少加一个模块")
    bad = [m for m in mods if m not in known]
    if bad:
        raise HTTPException(400, "未知模块：%s" % ", ".join(bad[:5]))
    if len(mods) > 24:
        raise HTTPException(400, "模块太多（最多 24 个）")
    missing = [m for m in mods if not (OUT / known[m]["file"]).exists()]
    if missing:
        raise HTTPException(400, "模块视频文件不存在：%s" % ", ".join(missing[:5]))
    jid = time.strftime("%m%d%H%M%S") + "-" + uuid.uuid4().hex[:4]
    recipe = {
        "name": "cut_" + jid, "title": recipe_in.get("title") or "我的拼片 · PARTICLE EMERGENCE",
        "modules": mods,
        "transitions": [str(t) for t in list(recipe_in.get("transitions") or [])[:max(0, len(mods) - 1)]],
        "transition": float(recipe_in.get("transition", 0.4)),
        "fade_in": float(recipe_in.get("fade_in", 0.5)),
        "fade_out": float(recipe_in.get("fade_out", 0.6)),
        "crf": int(recipe_in.get("crf", 17)),
        "params": list(recipe_in.get("params") or []),
    }
    job = {"id": jid, "type": "assemble", "created": time.time(),
           "created_at": datetime.now().strftime("%H:%M:%S"), "title": recipe["title"],
           "recipe": recipe, "status": "queued", "stage": "排队中", "log": [],
           "url": None, "error": None, "elapsed": None, "started": None, "ended": None}
    JOBS[jid] = job
    ORDER.append(jid)
    _ensure_worker()
    with _cond:
        _cond.notify()
    return job


def _create_ai(prompt: str, motion: str = "", ark: dict | None = None) -> dict:
    """校验 → 建 ai 任务 → 起线程 → 返回 job。

    ark：可选，访客自带的火山方舟配置（api_key / base_url / image_model / video_model）。
    带了就用访客的 Key（不要求项目 .env 有默认 Key）；任务表对外返回时不含 ark。
    """
    if not (prompt or "").strip():
        raise HTTPException(400, "prompt 不能为空")
    own_key = (str(ark.get("api_key") or "").strip() if isinstance(ark, dict) else "")
    if own_key:
        base = str(ark.get("base_url") or "").strip()
        if base and not re.match(r"^https?://", base, re.I):
            raise HTTPException(400, "ARK 接口地址要以 http:// 或 https:// 开头")
    if not own_key and not settings.has("ARK_API_KEY"):
        raise HTTPException(503, "没有可用的 ARK Key：在制作界面「AI 设置」里填你自己的，或在 粒子涌现/.env 配 ARK_API_KEY")
    for j in JOBS.values():
        if j["type"] == "ai" and j["status"] in ("queued", "running"):
            raise HTTPException(429, "已有一条 AI 生成任务在跑，等它结束再试")
    jid = "ai" + time.strftime("%m%d%H%M%S") + uuid.uuid4().hex[:3]
    job = {"id": jid, "type": "ai", "created": time.time(),
           "created_at": datetime.now().strftime("%H:%M:%S"), "title": "AI · " + (prompt.strip()[:20]),
           "prompt": prompt.strip(), "status": "running", "stage": "排队中",
           "started": time.time(), "log": [], "url": None, "error": None, "elapsed": None,
           "module": None, "ark": (dict(ark) if own_key else None),
           "cost_note": ("使用访客自带的 ARK Key 计费（参考约 ¥2.6 / 条）" if own_key
                         else "约 ¥2.6（Seedream 0.20 + Seedance 4s×0.60）")}
    JOBS[jid] = job
    threading.Thread(target=_ai_run, args=(job, prompt, motion), daemon=True).start()
    return job


@app.post("/api/jobs")
def submit_job(body: JobIn):
    """统一提交：type=assemble 传 recipe；type=ai 传 prompt（/ motion）。"""
    t = (body.type or "assemble").strip().lower()
    if t == "assemble":
        if not body.recipe:
            raise HTTPException(400, "assemble 需要 recipe")
        return _public_job(_create_assemble(body.recipe))
    if t == "ai":
        return _public_job(_create_ai(body.prompt, body.motion, body.ark))
    raise HTTPException(400, "未知任务类型：%s（可选 assemble / ai）" % body.type)


@app.get("/api/jobs")
def list_jobs(type: str = "", limit: int = 30):
    """任务列表：assemble / ai 统一放这里，可 ?type=assemble|ai 过滤。"""
    arr = sorted(JOBS.values(), key=lambda j: j["created"], reverse=True)
    if type:
        arr = [j for j in arr if j["type"] == type]
    return {"jobs": [_public_job(j) for j in arr[:max(1, min(limit, 100))]]}


@app.get("/api/jobs/{jid}")
def get_job(jid: str):
    """单个任务最新状态（两种类型同一路径）。"""
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404, "没有这个任务")
    return _public_job(j)


@app.delete("/api/jobs/{jid}")
def cancel_job(jid: str):
    """取消任意类型任务：排队中的直接标记；assemble 运行中杀子进程；ai 标记（线程下个检查点退出）。"""
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404, "没有这个任务")
    if j["status"] in ("done", "failed"):
        return _public_job(j)
    j["status"] = "cancelled"
    j["stage"] = "已取消"
    p = j.get("_proc")
    if p is not None:
        try:
            p.kill()
        except Exception:  # noqa: BLE001
            pass
    return _public_job(j)


# ---------------------------------------------------------------- 兼容别名（内部走同一套）
@app.post("/api/render")
def render_alias(body: RenderIn):
    """老接口：扁平 recipe → 等价 POST /api/jobs {type:"assemble"}。"""
    return _public_job(_create_assemble(body.model_dump()))


@app.post("/api/ai/clip")
def ai_clip_alias(body: AiIn):
    """老接口：等价 POST /api/jobs {type:"ai"}。"""
    return _public_job(_create_ai(body.prompt, body.motion, body.ark))


@app.get("/api/ai/jobs/{jid}")
def ai_job_alias(jid: str):
    """老接口：等价 GET /api/jobs/{id}。"""
    return get_job(jid)


# ---------------------------------------------------------------- 元信息 / 素材
def _ai_module_list():
    out = []
    try:
        reg = json.loads((FILM / "modules.json").read_text(encoding="utf-8"))
        for mid, m in reg.get("modules", {}).items():
            if mid.startswith("ai_") and (OUT / m.get("file", "")).exists():
                out.append({"id": mid, "title": m.get("title", mid), "kind": "AI",
                            "kindLabel": "AI 生成", "dur": 4.0, "file": m.get("file"),
                            "poster": "", "particles": None})
    except Exception:  # noqa: BLE001
        pass
    return out


@app.get("/api/modules")
def modules():
    """素材库里的 AI 生成镜头（前端模块 shape 的数组）。"""
    return {"modules": _ai_module_list()}


@app.get("/api/ai/modules")
def ai_modules_alias():
    """老接口：等价 GET /api/modules。"""
    return {"modules": _ai_module_list()}


# ---------------------------------------------------------------- 前端数据（统一从后端取）
_DATA_CACHE = {"sig": None, "data": None}


def _sync_frontend_data():
    """调用 web/scripts/sync-data.mjs 重算数据（模块 / 配方 / 统计）；素材有变化时才需要重算。"""
    web = ROOT / "web"
    node = shutil.which("node") or r"C:\Users\ASUS\.ai-manager\runtimes\node\24.22.0\node.exe"
    try:
        r = subprocess.run([node, str(web / "scripts" / "sync-data.mjs")], cwd=str(web),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if r.returncode != 0:
            print("[sync-data]", (r.stderr or "")[-500:])
    except Exception as exc:  # noqa: BLE001
        print("[sync-data]", repr(exc))
    try:
        return json.loads((web / "src" / "data.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


@app.get("/api/data")
def frontend_data():
    """前端所有数据（模块 / 配方 / 统计 / 最近渲染）。素材没变化就返回缓存。"""
    reg_t = (FILM / "modules.json").stat().st_mtime if (FILM / "modules.json").exists() else 0
    rec_t = (FILM / "recipes.json").stat().st_mtime if (FILM / "recipes.json").exists() else 0
    outs = sorted(OUT.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
    out_sig = (len(outs), round(outs[-1].stat().st_mtime, 2) if outs else 0)
    sig = (round(reg_t, 2), round(rec_t, 2), out_sig)
    if _DATA_CACHE["sig"] != sig or _DATA_CACHE["data"] is None:
        d = _sync_frontend_data()
        if d:
            web = ROOT / "web"
            node = shutil.which("node") or r"C:\Users\asus\.ai-manager\runtimes\node\24.22.0\node.exe"
            miss = [m for m in d.get("modules", []) if m.get("poster") and not (DIST / m["poster"]).exists()]
            if miss:                                   # 新素材（AI 生成等）缺封面 → 生成并拷进 dist
                try:
                    subprocess.run([node, str(web / "scripts" / "sync-data.mjs"), "--posters"], cwd=str(web),
                                   capture_output=True, timeout=180)
                except Exception:  # noqa: BLE001
                    pass
                pub = web / "public" / "posters"
                if pub.exists() and (DIST / "posters").exists():
                    for f in pub.glob("*.jpg"):
                        tgt = DIST / "posters" / f.name
                        if not tgt.exists() or tgt.stat().st_mtime < f.stat().st_mtime:
                            shutil.copy2(f, tgt)
        _DATA_CACHE["data"] = d
        _DATA_CACHE["sig"] = sig
    data = json.loads(json.dumps(_DATA_CACHE["data"]))   # deep copy，避免外部修改缓存
    # 最近渲染：统一任务表里 done 的 assemble + 磁盘上遗留的 cut_*.mp4
    recent = []
    for j in sorted(JOBS.values(), key=lambda j: j["created"], reverse=True):
        if j.get("type") == "assemble" and j["status"] == "done" and j.get("url"):
            recent.append({"id": j["id"], "title": j.get("title") or j["id"], "url": j["url"],
                           "size_mb": j.get("size_mb"), "elapsed": j.get("elapsed"),
                           "created": int(j["created"])})
    seen = {r["id"] for r in recent}
    for p in outs:
        if p.name.startswith("cut_") and p.name[:-4] not in seen:
            recent.append({"id": p.name[:-4], "title": p.name[:-4], "url": "/media/" + p.name,
                           "size_mb": round(p.stat().st_size / 1048576, 1), "elapsed": None,
                           "created": int(p.stat().st_mtime)})
    recent.sort(key=lambda r: r["created"], reverse=True)
    data["recent"] = recent[:8]
    data["backend"] = True
    return data


# ---------------------------------------------------------------- AI 助手（DeepSeek，接入制作界面）
class AssistantIn(BaseModel):
    """制作助手：message 用户这句话；history 之前的对话 [{role, content}]；recipe 当前时间线配方；
    llm 可选 = 访客自己的对话 AI（{"api_key","base_url","model"}，OpenAI 兼容接口）。"""
    message: str
    history: list = []
    recipe: dict | None = None
    llm: dict | None = None


ASSIST_TRANSITIONS = ["fade", "fadeblack", "dissolve", "smoothleft", "smoothright",
                      "circleopen", "circleclose", "radial", "wipeleft", "wiperight", "pixelize"]


def _assistant_system_prompt(modules, transitions):
    """给 DeepSeek 的说明书：素材库 + 配方 schema + 输出格式。"""
    lines = []
    for m in modules:
        tags = "/".join(m.get("tags") or [])[:40]
        desc = (m.get("desc") or "").replace("\n", " ")[:70]
        lines.append("- %s | %s | %s | %.1fs | %s%s" % (
            m.get("id"), m.get("title"), m.get("kindLabel") or m.get("kind") or "",
            float(m.get("dur") or 0), tags, (" | " + desc) if desc else ""))
    lib = "\n".join(lines) or "（空）"
    kinds = [str(m.get("kind") or "") for m in modules]
    n_all = len(modules)
    n_3d, n_2d, n_card, n_ai = kinds.count("3D"), kinds.count("2D"), kinds.count("card"), kinds.count("AI")
    lib_head = ("素材库共 %d 个镜头：3D 粒子 %d 个、2D 粒子/像素 %d 个、片头/片尾卡 %d 个、AI 生成 %d 个。"
                "谈素材库时以这里的数量和下面列表为准，不要自己重新数或编造 id。\n" % (n_all, n_3d, n_2d, n_card, n_ai))
    return (
        "你是「粒子涌现」网站制作界面的 AI 助手，负责把素材库里的粒子镜头拼成一条成片，"
        "或者按用户的话修改当前时间线（增删镜头、裁剪、变速、逐段转场、时长、标题）。\n"
        "你每次只输出一个 JSON 对象（不要 markdown、不要代码围栏），结构：\n"
        '{"reply": "给用户的中文回复（1-3 句，说清楚你改了什么、现在大概多长）",'
        ' "recipe": {完整的新配方，仅当需要改时间线时给出},'
        ' "ai_clip": {"prompt": "画面描述", "motion": "运动/镜头描述"}（可选，仅当用户想要的镜头素材库里没有、需要 AI 新生成时）,'
        ' "render": true/false（可选，仅当用户明确要求「出片 / 渲染 / 提交渲染 / 直接生成成片」时为 true；默认省略）}\n\n'
        "【配方 recipe 字段】\n"
        "- title: 作品标题（中文，简短）\n"
        "- modules: 镜头 id 数组（按播放顺序，可重复）；id 只能从下面素材库里选，不要编造\n"
        "- transitions: 长度 = modules.length-1；每项只能是：" + ", ".join(transitions) + "\n"
        "- transition: 相邻镜头转场时长（秒，0-1.5，常规 0.3-0.8）\n"
        "- fade_in / fade_out: 片头淡入 / 片尾淡出（秒，0-3）\n"
        "- crf: 画质 12-26（越小越清晰、文件越大；常规 17-20）\n"
        "- params: 与 modules 等长的数组，每项 {\"start\": 起点秒, \"end\": 终点秒或 null(到结尾), \"speed\": 0.25-4}；"
        "不裁剪不变速写 {\"start\":0,\"end\":null,\"speed\":1}\n\n"
        "【重要规则】\n"
        "1. 用户要配片/改片时必须给出完整 recipe（所有镜头 + 全部 params + transitions），并基于「当前时间线」做最小必要修改；"
        "只有用户说清空/重来才从零开始。\n"
        "2. 单个镜头有效时长 = (end - start) / speed；总时长 ≈ 各镜头有效时长之和 - (镜头数-1) × transition。"
        "请用素材库给出的时长估算，让总时长接近用户要求。硬性要求：reply 里禁止写总时长/整体时长/成片约多少秒（你不需要算，界面会自动显示实际总时长），只说你做了哪些调整（如提速到 1.25 倍、片尾裁到 1.8 秒、转场换成 dissolve）。\n"
        "3. 用户说「节奏快一点」→ 提高 speed（如 1.25~2）或缩短 end；「慢一点」→ 降速或延长 end；"
        "「换个转场/柔和一点」→ 改 transitions（fade/dissolve 较柔和）；「加片头/片尾」→ 首尾加 card_title / card_end。\n"
        "4. 素材库里没有用户想要的画面时：reply 里说明，并给 ai_clip（prompt 用中文详细描述画面，motion 描述运动和镜头）；"
        "此时 recipe 里不要包含这个新镜头（前端会显示一个按钮，用户点了才生成并扣费约 ¥2.6）；如果素材库里已有合适的镜头，就直接用现有镜头或先问用户，不要给 ai_clip。\n"
        "5. 用户只是提问/要建议/问某个素材有没有时（如「有什么镜头」「有没有鲸鱼」「怎么调时长」「现在时间线有什么问题」），"
        "不要改时间线：省略 recipe，reply 用中文回答，可引用素材库和当前时间线；等用户明确说「加上/插进去/换掉/改一下」再改。"
        "给了 recipe 就一定会被自动应用，所以不要一边问「要不要加」一边给 recipe。\n"
        "6. reply 保持简洁，不要复述整段 JSON；用纯文本，不要 markdown（不要 ** 加粗、# 标题、代码围栏），列表用「- 」开头即可。\n"
        "7. 用户说「直接出片 / 渲染 / 提交渲染 / 出成片 / 导出成片」时：如果还要改时间线，就先给完整 recipe，再把 render 设为 true——"
        "前端会自动应用并提交拼片渲染（渲染面板显示进度和成片）；不需要改时间线时可以不给 recipe、只 render=true 提交当前时间线。"
        "用户没让出片就不要设 render；reply 可以说「已提交渲染，结果在渲染面板看」，但不要自己编造成片文件名。\n\n"
        "【素材库】" + lib_head + "每行：id | 标题 | 类型 | 时长 | 标签 | 简介\n" + lib + "\n"
    )


def _assistant_num(v, d, lo, hi):
    try:
        x = float(v)
    except Exception:
        return d
    if x != x or x in (float("inf"), float("-inf")):
        return d
    return max(lo, min(hi, x))


def _assistant_clean_recipe(recipe, modules, transitions):
    """把 AI 给的 recipe 收敛成后端能吃的干净配方。返回 (clean|None, note)。"""
    if not isinstance(recipe, dict):
        return None, "AI 没给出配方"
    ids = []
    for m in (recipe.get("modules") or []):
        if isinstance(m, str):
            ids.append(m)
        elif isinstance(m, dict) and m.get("id"):
            ids.append(str(m["id"]))
    if not ids:
        return None, "AI 给的配方里没有镜头"
    bad = [i for i in ids if i not in modules]
    if bad:
        return None, "AI 方案里有未知模块：" + "、".join(bad)
    n = len(ids)
    trs = recipe.get("transitions") if isinstance(recipe.get("transitions"), list) else []
    trans = [(trs[i] if i < len(trs) and trs[i] in transitions else "fade") for i in range(max(0, n - 1))]
    pin = recipe.get("params") if isinstance(recipe.get("params"), list) else []
    params = []
    for i, mid in enumerate(ids):
        src = float(modules[mid].get("dur") or 0)
        p = pin[i] if i < len(pin) and isinstance(pin[i], dict) else {}
        st = _assistant_num(p.get("start", 0), 0, 0, max(0.0, src - 0.05))
        end_raw = p.get("end")
        en = src if end_raw in (None, "") else _assistant_num(end_raw, src, 0, src)
        if en <= st:
            en = src
        if en <= st:
            st, en = 0.0, src
        sp = _assistant_num(p.get("speed", 1), 1, 0.25, 4)
        params.append({"start": round(st, 3), "end": round(en, 3), "speed": round(sp, 3)})
    title = recipe.get("title")
    title = title.strip()[:60] if isinstance(title, str) and title.strip() else "我的拼片 · PARTICLE EMERGENCE"
    clean = {
        "name": "my_cut", "title": title, "modules": ids, "transitions": trans,
        "transition": round(_assistant_num(recipe.get("transition", 0.4), 0.4, 0, 1.5), 3),
        "fade_in": round(_assistant_num(recipe.get("fade_in", 0.5), 0.5, 0, 3), 3),
        "fade_out": round(_assistant_num(recipe.get("fade_out", 0.6), 0.6, 0, 3), 3),
        "crf": int(round(_assistant_num(recipe.get("crf", 17), 17, 12, 26))),
        "params": params,
    }
    return clean, ""


def _extract_json_obj(text):
    """从模型回复里拽出第一个 JSON 对象（兼容 ```json 围栏 / 前后废话）。"""
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        return json.loads(s)
    except Exception:
        pass
    i, j = s.find("{"), s.rfind("}")
    if i != -1 and j > i:
        try:
            return json.loads(s[i:j + 1])
        except Exception:
            return None
    return None


def _llm_chat(messages, timeout=120, json_mode=True, llm=None):
    """调对话 AI（OpenAI 兼容 /chat/completions）；默认要 JSON 输出。

    llm 传了 {api_key, base_url, model} 就用访客自己的；没传就用项目 `.env` 的
    LLM_API_KEY / LLM_BASE_URL / LLM_MODEL（默认 DeepSeek）。
    """
    llm = llm if isinstance(llm, dict) else {}
    own_key = str(llm.get("api_key") or "").strip()
    if own_key:
        key = own_key
        base = (str(llm.get("base_url") or "").strip() or settings.cfg("LLM_BASE_URL")).rstrip("/")
        model = str(llm.get("model") or "").strip() or settings.cfg("LLM_MODEL")
    else:
        key = settings.get("LLM_API_KEY", "").strip()
        base = settings.cfg("LLM_BASE_URL").rstrip("/")
        model = settings.cfg("LLM_MODEL")
        if not key:
            raise HTTPException(status_code=503, detail="没有可用的对话 AI Key：在制作界面「AI 设置」里填你自己的，或在 粒子涌现/.env 配 LLM_API_KEY")
    if not re.match(r"^https?://", base, re.I):
        raise HTTPException(status_code=400, detail="对话 AI 的接口地址要以 http:// 或 https:// 开头（在「AI 设置」里改）")
    try:
        return ai_client.chat_completion(messages, api_key=key, base_url=base, model=model, timeout=timeout, json_mode=json_mode)
    except ai_client.ProviderError as exc:
        if json_mode and exc.status == 400:
            return ai_client.chat_completion(messages, api_key=key, base_url=base, model=model, timeout=timeout, json_mode=False)
        raise


@app.post("/api/assistant")
def assistant(body: AssistantIn):
    """制作助手（DeepSeek）：读当前时间线 + 素材库 → 回复文字，必要时给出新配方 / AI 镜头提议。"""
    msg = (body.message or "").strip()
    if not msg:
        raise HTTPException(status_code=400, detail="message 不能为空")
    data = frontend_data()
    mods = {m["id"]: m for m in (data.get("modules") or []) if m.get("id")}
    trs = [t for t in (data.get("transitions") or ASSIST_TRANSITIONS) if isinstance(t, str)]
    if not trs:
        trs = ASSIST_TRANSITIONS
    history = []
    for h in (body.history or [])[-12:]:
        if isinstance(h, dict) and h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str):
            history.append({"role": h["role"], "content": h["content"][:2000]})
    cur = body.recipe if isinstance(body.recipe, dict) else {}
    cur_txt = json.dumps(cur, ensure_ascii=False)
    messages = [{"role": "system", "content": _assistant_system_prompt(list(mods.values()), trs)}]
    messages += history
    messages.append({"role": "user", "content": "【当前时间线 recipe】\n" + cur_txt[:6000] + "\n\n【用户说】\n" + msg[:2000]})
    t0 = time.time()
    own_llm = body.llm if isinstance(body.llm, dict) and str(body.llm.get("api_key") or "").strip() else None
    try:
        resp = _llm_chat(messages, llm=own_llm)
    except HTTPException:
        raise
    except ai_client.ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:400]) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail="对话 AI 调用失败：%s" % str(exc)[:200])
    content = (((resp.get("choices") or [{}])[0].get("message") or {}).get("content")) or ""
    if not content.strip():
        # 偶尔模型会返回空 content：立刻用普通文本模式重试一次
        try:
            resp2 = _llm_chat(messages, json_mode=False, llm=own_llm)
            content = (((resp2.get("choices") or [{}])[0].get("message") or {}).get("content")) or ""
            if content.strip():
                resp = resp2
        except Exception:  # noqa: BLE001
            pass
    obj = _extract_json_obj(content)
    if not isinstance(obj, dict):
        obj = {"reply": content.strip()[:2000] or "（AI 这次没有返回内容，请再说一次）"}
    reply = obj.get("reply")
    reply = reply.strip() if isinstance(reply, str) and reply.strip() else "（AI 没有回复）"
    note = ""
    out_recipe = None
    if obj.get("recipe") is not None:
        out_recipe, note = _assistant_clean_recipe(obj.get("recipe"), mods, trs)
        if out_recipe is None:
            reply += "\n（" + note + "，未应用）"
        else:
            # 时长由后端按公式算准（模型自己算容易错），以这行/界面显示为准
            tot = sum((p["end"] - p["start"]) / p["speed"] for p in out_recipe["params"])
            tot -= max(0, len(out_recipe["modules"]) - 1) * out_recipe["transition"]
            reply += "\n实际总时长 %.1f 秒（%d 个镜头）。" % (max(0.0, tot), len(out_recipe["modules"]))
    ai_clip = None
    ac = obj.get("ai_clip")
    if isinstance(ac, dict) and isinstance(ac.get("prompt"), str) and ac["prompt"].strip():
        ai_clip = {"prompt": ac["prompt"].strip()[:1200],
                   "motion": ac.get("motion").strip()[:400] if isinstance(ac.get("motion"), str) else ""}
    # 用户明确让它出片时，前端会自动提交拼片渲染（render=true）；没有可渲染的镜头时忽略
    want_render = bool(obj.get("render"))
    if want_render and not out_recipe and not (cur.get("modules") if isinstance(cur, dict) else None):
        want_render = False
    return {"reply": reply, "recipe": out_recipe, "ai_clip": ai_clip, "render": want_render, "note": note,
            "model": resp.get("model") or "deepseek", "elapsed": round(time.time() - t0, 1),
            "usage": resp.get("usage") or {}}


@app.get("/api/health")
def health():
    """后端在线？模块数 / 活跃任务数。"""
    try:
        reg = json.loads((FILM / "modules.json").read_text(encoding="utf-8"))
        n = len(reg.get("modules", {}))
    except Exception:  # noqa: BLE001
        n = 0
    active = sum(1 for j in JOBS.values() if j["status"] in ("queued", "running"))
    return {"ok": True, "modules": n, "jobs_dir": str(JOBS_DIR), "active_jobs": active}


@app.get("/api/meta")
def meta():
    """模块 / 配方 / 尺寸（读 film 目录的源数据，不走前端打包时的 data.json）。"""
    reg = json.loads((FILM / "modules.json").read_text(encoding="utf-8"))
    try:
        recipes = json.loads((FILM / "recipes.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        recipes = {"recipes": {}}
    return {"width": reg.get("width"), "height": reg.get("height"), "fps": reg.get("fps"),
            "modules": reg.get("modules", {}), "recipes": recipes.get("recipes", {})}


# ================================================================ /media（Range 206）
MIME = {".mp4": "video/mp4", ".webm": "video/webm", ".gif": "image/gif", ".png": "image/png",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".json": "application/json"}


@app.get("/media/{rel:path}")
def media(rel: str, request: Request):
    """直接服务 out/ 里的素材：支持 Range（视频可拖进度条 seek）。"""
    base = OUT.resolve()
    file = (base / rel).resolve()
    if base != file.parent and base not in file.parents:
        raise HTTPException(404, "no")
    if not file.is_file():
        raise HTTPException(404, "no")
    size = file.stat().st_size
    m = re.match(r"bytes=(\d*)-(\d*)", request.headers.get("range") or "")
    start, end, status = 0, size - 1, 200
    if m and (m.group(1) or m.group(2)):
        if m.group(1):
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else size - 1
        else:                                       # bytes=-N：最后 N 字节
            start = max(0, size - int(m.group(2)))
        if start > end or start >= size:
            return JSONResponse({"detail": "range not satisfiable"}, status_code=416,
                                headers={"Content-Range": "bytes */%d" % size})
        end = min(end, size - 1)
        status = 206
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Type": MIME.get(file.suffix.lower(), "application/octet-stream"),
        "Content-Length": str(end - start + 1),
        "Cache-Control": "public, max-age=3600",
    }
    if status == 206:
        headers["Content-Range"] = "bytes %d-%d/%d" % (start, end, size)

    def iterfile():
        with open(file, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                left -= len(chunk)
                yield chunk

    return StreamingResponse(iterfile(), status_code=status, headers=headers)


# ================================================================ 静态前端（web/dist）
if DIST.exists():
    app.mount("/", StaticFiles(directory=str(DIST), html=True), name="web")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8787, log_level="info")
