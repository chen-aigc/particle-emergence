# 粒子涌现 · 后端（FastAPI）

给纯静态前端补的最小可用后端：**拼片器真的能提交渲染任务**。

## 启动

```powershell
cd D:\deepseek文件区\粒子涌现
D:\deepseek文件区\粒子涌现\.venv\Scripts\python.exe -X utf8 -m uvicorn server.app:app --host 127.0.0.1 --port 8787
```

- 打开 http://127.0.0.1:8787/ —— 后端同时托管 `web/dist` 前端（先 `cd web && npm run build`）
- 也可以继续用 vite preview（4173）/ dev（5173）：`web/vite.config.js` 已把 `/api` 代理到 `127.0.0.1:8787`
- 依赖：fastapi / uvicorn / pydantic（见项目根 `requirements.txt`；项目自己的 `.venv` 里已有）。另外拼片用的 ffmpeg / ffprobe 与 `prep/assemble_film.py` 同口径（PATH 或 WinGet 的 Gyan.FFmpeg）

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 在线？模块数 / 活跃任务数 |
| GET | `/api/meta` | 模块 / 配方（读 `film/modules.json`、`recipes.json`） |
| POST | `/api/render` | 提交 builder 的配方 JSON → 校验 → 入队 → 返回 job |
| GET | `/api/jobs` | 最近 30 条任务 |
| GET | `/api/jobs/{id}` | 单个任务：status / stage / elapsed / log 尾 / url |
| DELETE | `/api/jobs/{id}` | 取消（排队中直接标记；运行中 kill 子进程） |
| GET | `/media/{path}` | `out/` 下素材，支持 Range 206 |

`POST /api/render` 的 body 就是前端 `recipeObj`：

```json
{"name":"my_cut","title":"拼片示例","modules":["card_title","tree3d_turntable","card_end"],
 "transitions":["fade","fade"],"transition":0.4,"fade_in":0.5,"fade_out":0.6,"crf":17}
```

## 工作方式

- 单 worker 线程串行处理队列（1080p xfade ffmpeg 同时跑两个只会互相拖慢）
- 每个任务把配方写到 `server/jobs/<id>.json`，输出 `out/cut_<id>.mp4`（`--no-gif --no-sheet`，快）
- 任务状态在内存里（`JOBS` dict）；服务重启后历史任务列表会清空，成片文件仍在 `out/`
- 实测：`final_3d` 预设（21.8s，7 模块）→ 16.9s 出片 84.3 MB；短测 3 模块 9.4s → 7.8s / 5.2 MB
- 前端 `BuilderSection.vue` 的「▶ 提交后端渲染」按钮：POST → 每秒轮询 → 显示状态/日志尾 → 完成后直接在页面里放 `<video>` 成片

## AI 生成镜头（2026-12-26 加；当前由本仓库 `server/ai.py` 直连）

制作界面右栏顶部输入一句画面描述 → 点「AI 生成」：
1. 豆包 Seedream 文生图（`server/ai.py` 直连火山方舟 `images/generations`；默认读本仓库根目录 `.env` 的 `ARK_API_KEY`）→ out/ai_<id>_first.png（landscape 1920x1080）
2. 即梦 Seedance 图生视频（`server/ai.py` 直连 `contents/generations/tasks` 并轮询下载；时长/分辨率/模型读本仓库 `.env`）→ out/ai_<id>.mp4
3. 自动写入 film/modules.json 成模块 ai_<id>（kind=AI 生成），前端素材库/时间线立即可用（需拼片时 assemble_film 也认得）

- POST /api/ai/clip {prompt, motion?} → 返回 ai job；GET /api/ai/jobs/{id} 轮询；GET /api/ai/modules 之前生成过的
- 单条成本约 ¥2.6（Seedream 0.20 + Seedance 4s×0.60）；同一时间只允许一条 AI 任务
- 实测："一条发光的蓝色鲸鱼在星海中缓缓游动…" → 56.8s → out/ai_ai1226165128ead.mp4（6 MB）
- 注意：AI 镜头的 kind 是「AI 生成」，首页的 filters（data.json 打包时生成）里暂时归到「全部」，不会出现在 3D/2D 分类里

## 统一接口（2026-12-26）

渲染拼片 与 AI 生成镜头 现在走同一套任务接口（JOBS 一张表，	ype 区分）：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/jobs | {"type":"assemble","recipe":{...}} 或 {"type":"ai","prompt":"...","motion":"..."} |
| GET | /api/jobs?type=&limit= | 两种任务统一列表（新的在前） |
| GET | /api/jobs/{id} | 任意类型任务状态 |
| DELETE | /api/jobs/{id} | 取消任意类型 |
| GET | /api/modules | 素材库：AI 生成过的镜头（前端模块 shape） |
| GET | /api/meta | 模块 / 配方注册表 |

老的 /api/render、/api/ai/clip、/api/ai/jobs/{id}、/api/ai/modules 保留为**兼容别名**（内部调同一套 _create_assemble / _create_ai），前端已全部改用统一接口。

## 完全打通：前端数据也走后端（2026-12-26）

- 新增 GET /api/data：调 web/scripts/sync-data.mjs 重算（按 modules.json / recipes.json / out 的最大 mtime 缓存），返回完整前端数据 + 
ecent（最近渲染：JOBS 里 done 的 assemble + 磁盘上遗留 cut_*.mp4）。新素材（AI 生成镜头）缺封面时自动 --posters 并把新海报拷到 web/dist/posters/。
- 前端 web/src/api.js：ppData（reactive）+ loadData() / 
efreshData()；后端在线时以 /api/data 为准，离线时退回打包时的 data.json。
- App.vue 启动时 loadData()；HeroSection 统计/ModuleGallery 模块/RecipeSection 配方/BuilderSection/MakerPage 全部改为读 ppData（数组 splice 原地更新，响应式）。
- 渲染或 AI 生成完成后前端 
efreshData() → 素材库、首页模块库、最近渲染都实时更新，不用 rebuild。
- RecipeSection 新增「最近渲染」条：点击成片可在页内预览。
- sync-data.mjs 的 kind 归一化支持 AI 生成 → kind=AI、kindLabel=AI 生成、色 #a9c7d6。
- 实测：/api/data → modules 18 / recipes 3 / recent 4（首调 10s 生成海报，之后命中缓存 122ms）。


## AI 助手：把 DeepSeek 接进制作界面（2026-12-26 晚）

制作界面顶部新增「AI 助手（DeepSeek）」：说一句话就能改时间线，也能提问。

- 接口：`POST /api/assistant`，请求 `{ "message": "...", "history": [{"role":"user|assistant","content":"..."}], "recipe": 当前时间线配方 }`
- 返回：`{ "reply": "中文回复", "recipe": 新配方或 null, "ai_clip": {"prompt","motion"} 或 null, "note": "...", "model": "...", "elapsed": 1.2, "usage": {...} }`
- 模型走本仓库根目录 `.env`（`server/settings.py` 读取，优先级：环境变量 > `.env` > 默认值）：`LLM_API_KEY` / `LLM_BASE_URL`（api.deepseek.com/v1）/ `LLM_MODEL`（deepseek-chat，实际返回 deepseek-flash），`server/ai.py` 用标准库 urllib 直连 OpenAI 兼容接口，单次约 1–2 秒；JSON 模式（`response_format: json_object`），不支持时自动退回普通模式并抠 JSON；空回复自动用普通文本模式重试一次
- 系统提示词里带了：素材库全量列表（id / 标题 / 类型 / 时长 / 标签 / 简介 + 各类数量）、配方 schema、全部转场名、当前时间线；后端用 `_assistant_clean_recipe` 兜底：校验未知模块、转场不在白名单时回落 fade、裁剪/速度/转场/淡入淡出/CRF 全部夹到合法范围，并按公式算准实际总时长追加到回复末尾
- AI 给 `recipe` → 前端自动应用到时间线（等价于手改配方 JSON，可再手动改/撤销）；给 `ai_clip` → 前端只显示「生成这条 AI 镜头（约 ¥2.6）」按钮，点击后才走 `/api/jobs {type:"ai"}`
- 行为约定（提示词）：用户只是问/确认素材时不动时间线；明确说「加上/插到…/换掉/改一下」才给 recipe；素材库已有合适镜头时优先用现有镜头
- 实测：快捷指令配出 4 镜头 10.7s 并自动应用；提问不改时间线；「插到星海和文字之间，转场用 fade」→ 5 镜头 14.2s；「保持镜头不变，整体加快」→ 12.4s（三段 1.25×、片头片尾原速）


## 自带 AI：其他人可以用自己的 Key 执行（BYOK，2026-12-26 晚）

制作界面「AI 设置」按钮（AI 助手标题栏右侧）展开设置面板，访客可以填自己的：

- **对话 AI（制作助手）**：Base URL / 模型 / API Key —— 任何 OpenAI 兼容的 `/chat/completions` 都行（DeepSeek、通义千问、Kimi、智谱、本地 Ollama…）；界面提供 5 个快速填地址/模型按钮
- **AI 镜头生成（火山方舟）**：ARK API Key / Base URL / 图片模型 / 视频模型（Seedream 文生图 + Seedance 图生视频）
- 保存位置：只存**访客自己的浏览器** localStorage `pe-ai-v1`；改动自动保存；「清空自带 Key」一键改用后端默认
- 不带 Key = 用后端本仓库 `.env` 默认（由 `server/settings.py` 读取）；带了自己的 Key 时请求里带上：

接口变化（都向后兼容，旧调用不传新字段即可）：

| 接口 | 新增可选字段 | 说明 |
|---|---|---|
| `POST /api/assistant` | `llm: {api_key, base_url, model}` | 用访客自己的对话 AI；后端 `_llm_chat` 直接调它（不再要求 manju），Base URL 必须是 http/https |
| `POST /api/jobs {type:"ai"}`（及 `/api/ai/clip`） | `ark: {api_key, base_url, image_model, video_model}` | 用访客自己的火山方舟 Key/模型；`_ai_run` 直接调用 `server/ai.py` 的 `generate_image`/`generate_video`（访客 `ark` 优先，否则本仓库 `.env`；AI 任务同一时间只跑一条） |

安全处理：

- `_public_job` 过滤 `ark` / `llm`，`GET /api/jobs`、`POST` 返回、任务历史里都不会回传 Key
- Key 只在内存里用于当次请求/任务，不写 `server/jobs/*.json`、不写日志（AI 任务日志只写「使用访客自带的 ARK Key（地址）」）
- 自带 Key 的 AI 镜头任务 `cost_note` 改为「使用访客自带的 ARK Key 计费（参考约 ¥2.6 / 条）」
- 若后端默认没配 Key：对话/镜头都会提示在制作界面「AI 设置」中填写自定义 Key，不再直接失败

实测：

- 自带真实 Key 调 `/api/assistant` → 200 正常回复；自带无效 Key → 502（`对话 AI 接口报错 401`，证明用的是访客 Key 而不是默认 Key）；非法 Base URL → 400
- 不带 `llm` → 默认 Key 仍正常回答（18 个镜头）
- 自带无效 ARK Key 提交 AI 镜头 → 任务 failed 于豆包 HTTP 401，响应/任务列表都没有 `ark` 字段，日志写着「使用访客自带的 ARK Key」；任务结束后 manju 配置已恢复（`config restored: True`）——这是独立化前的历史验证记录（当时临时覆盖 manju 配置），当前实现已改为 `server/ai.py` 直连，不再有 manju 配置覆盖
- 前端（无头 Edge 真实操作）：填 Key → 请求带 `llm`（长度/地址/模型正确）→ 401 显示在对话里；清空 → 请求不带 `llm` → 正常回答；填 ARK Key → 「AI 生成镜头」文案切到「自带 ARK Key / 使用自定义 Key 计费」

限制：AI 镜头仍走火山方舟模型族（Seedream/Seedance，`server/ai.py` 直连）；换别家视频模型（Kling、Runway…）要另接。公网部署时建议 HTTPS，并给 `base_url` 做白名单/禁内网地址，避免被当成 SSRF 跳板。


## 独立化：不再依赖 manju（2026-12-26 晚）

`server/app.py` 已重写为**完全自包含**（本文件前面提到 manju 的地方均为历史记录）：

- **配置**：`server/settings.py` 读项目根目录 `粒子涌现/.env`（优先级：进程环境变量 > `.env` > 代码默认值）。键：`LLM_API_KEY / LLM_BASE_URL / LLM_MODEL`（对话 AI，任意 OpenAI 兼容）、`ARK_API_KEY / ARK_BASE_URL / ARK_IMAGE_MODEL / ARK_IMAGE_SIZE / ARK_VIDEO_MODEL / ARK_VIDEO_DURATION / ARK_VIDEO_RESOLUTION / ARK_AUDIO`（火山方舟）。`.env` 已从 manju 一次性迁好当前 Key；`.env.example` 是可提交的示例
- **AI 客户端**：新增 `server/ai.py`（只用 Python 标准库 `urllib`，无第三方 SDK）：
  - `chat_completion()` → `POST {base}/chat/completions`（JSON 模式；400 时回退普通模式）
  - `generate_image()` → `POST {base}/images/generations`（Seedream，url / b64_json，`watermark` 不被支持时自动去掉重试）
  - `generate_video()` → `POST {base}/contents/generations/tasks` → 轮询 → 下载 mp4（Seedance，首帧 data URL，4–15s，720p/1080p，可选音频）
  - 错误统一 `ProviderError`（带 HTTP 码 / 返回片段），下载先写 `.part` 再改名
- **app.py**：删掉 `MANJU_SRC` / `_load_manju` / manju 插件调用与配置临时覆盖；`_ai_run` 直接调 `ai_client.generate_image/generate_video`（访客自带 `ark` 优先，否则 `.env`）；`_llm_chat` 直接调 `ai_client.chat_completion`（访客自带 `llm` 优先，否则 `.env`）；任务照旧写 `film/modules.json`、`job["module"]`、`job["url"]`，并补了 `job["size_mb"]`；`ai` 模块 `dur` 跟随实际生成秒数
- **运行环境**：项目自带 `.venv`（`requirements.txt`：fastapi / uvicorn / numpy / Pillow / scipy / opencv-python / markdown；torch、torchvision 列为可选），后端用 `.venv\Scripts\python.exe -X utf8 -m uvicorn server.app:app --host 127.0.0.1 --port 8787` 启动；根目录有 `start.bat` / `start.ps1` 一键启动
- **验证**（在**没有 manju**的 `粒子涌现/.venv` 里跑）：
  - `import manju` → `ModuleNotFoundError`（确认环境里没有它）
  - `/api/health` 200、`/api/data` 正常
  - `/api/assistant` 默认（读 `.env`）→ 200，正常答出素材数量；自带无效 `llm` → 502 `对话 AI 接口报错 401`；非法 Base URL → 400
  - AI 镜头自带无效 `ark` → 任务 failed 于 `Seedream 文生图 接口报错 401`，日志「AI 服务：火山方舟 …（访客自带 Key）」，响应无 `ark`
  - AI 镜头真实生成（默认 `.env`）→ **done 54.1s**，`out/ai_ai122617590468b.mp4` 6.15 MB，`film/modules.json` 注册新模块，日志「（.env 默认 Key）」


## AI 助手「直接运行」：改时间线 + 自动出片（2026-12-26 深夜）

AI 助手不是只会回答：它返回结构化动作，由前端直接执行。

- **改时间线（自动应用）**：返回 `recipe` → 前端立刻应用（增删镜头 / 顺序 / 裁剪 / 变速 / 逐段转场 / 标题 / 参数），消息下显示「已应用 · 再应用一次」+ 实际镜头数与总时长
- **直接出片（新加）**：用户明确说「直接出片 / 渲染 / 提交渲染 / 出成片 / 导出成片」时，助手把 `render` 设为 `true`（可同时给 `recipe`）；前端应用配方后**自动 `POST /api/jobs {type:"assemble"}`** 提交拼片渲染，渲染面板显示进度与成片，完成后预览区自动切到成片。不需要改时间线时只 `render:true` 提交当前时间线
- **AI 镜头**：素材库没有的画面 → 返回 `ai_clip{prompt, motion}` → 前端只显示「生成这条 AI 镜头（约 ¥2.6）」按钮，**用户点了才扣费生成**（避免自动花钱）；生成完自动进素材库 + 时间线
- 不做的：不会执行任意命令 / 不改 `.env` / 不自己触发离线粒子重渲（`prep/gen_*.py` + `particles.exe`）；没让出片时 `render` 一定为 false

接口返回新增字段：`{"reply", "recipe", "ai_clip", "render", "note", "model", "elapsed", "usage"}`；`render` 只有在用户明确要求出片且时间线非空时才为 true。

实测：

- API：`"把片尾裁短一点（到 1.8 秒），转场换成 fade"` → render=false；`"把片尾裁短一点，然后直接出片"` → render=true + recipe；`"把当前时间线直接提交渲染"` → render=true、recipe=null；`"素材库一共有多少个镜头？"` → render=false
- 前端（无头 Edge 真实操作）：`"配一条 6 秒左右的短片：片头 + 文字 + 片尾，转场用 fade，然后直接出片"` → 自动应用 3 镜头 7.4s → 自动提交渲染 → **6.1s 出片**（6.45 MB）→ 预览区「后端成片 · 1226180955-61f5」，消息显示「… · 已提交渲染」；随后提问「素材库共多少个镜头」→ 正常回答 19 个，任务数仍是 1（没有触发出片）
