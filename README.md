# 粒子涌现（Particle Emergence）

> 本地跑的粒子化短片项目：视频/程序化图形 → 千万到 5 亿粒子 → 涌现 / 3D 控制 → 输出成片。
> 方案见 `粒子涌现_方案_v0.4.md`；本文件记录**进度 + 怎么跑**。

[![CI](https://github.com/chen-aigc/particle-emergence/actions/workflows/ci.yml/badge.svg)](https://github.com/chen-aigc/particle-emergence/actions/workflows/ci.yml)

![首页](docs/screenshots/hero.jpg)

## 这是什么

粒子涌现 = 两件事：

1. **离线粒子管线**：Python 造点云 → C++ 多线程渲染器（`render/particle_render.exe`）→ Go 编排（`orchestrator/particles.exe`，分帧 / 断点续渲）→ ffmpeg 编码 → 注册素材库。已产出 20+ 个镜头：5000 万光粒子树、1 亿 / 2 亿 / 5 亿星海大爆炸、3D 立体字、蝴蝶、NGC 1300、银河系、AI 鲸鱼光流驱动粒子化、3D 鲸鱼娘街舞（71 骨重定向 + 1 亿粒子 LBS）等。
2. **网页制作界面**：Vue 3 单页（首页 / 制作界面 `#/maker`）+ FastAPI 本地后端（`127.0.0.1:8787`）。素材库、时间线裁剪、11 种转场、配方 JSON 实时编辑、预览、渲染队列与任务历史；内建 **AI 助手**（自然语言改时间线 / 直接出片）与 **AI 生成镜头**（Seedream 文生图 + Seedance 图生视频，支持访客自带 Key）。

**关键数字**：22 个素材模块（3D 11 / 2D 7 / 片头片尾 2 / AI 2）+ 3 条成片配方 · 单镜 2000 万–5 亿粒子 · 输出 1920×1080 / 30 fps / H.264 · 后端单进程（拼片串行、AI 镜头独占）· AI 镜头约 ¥2.6 / 条、约 1 分钟 · 制作助手约 1–2 s / 次 · 前端 Vue 3.5 + Vite 6，后端 AI 调用 urllib 直连（无第三方 SDK）。

## 演示

| 制作界面 | 鲸鱼粒子（尘云 → 汇聚 → 成形） |
|---|---|
| ![制作界面](docs/screenshots/maker.jpg) | ![鲸鱼粒子四时间点](docs/screenshots/whale_montage.jpg) |

演示短片（720p 轻量版，可直接下载看）：

- [鲸鱼 · 星海粒子版（1600 万粒，原视频稠密光流逐帧驱动）](docs/demo/whale_particle_720p.mp4)
- [鲸鱼娘 · 3D 投影贴图 7× 粒子街舞](docs/demo/whale_dance_projtex_7x_720p.mp4)
- [鲸鱼娘 · 即梦 7× 粒子街舞（合拢片头）](docs/demo/whale_dance_jimeng_gather_720p.mp4)

原 AI 视频 vs 粒子版对照：

![原视频 vs 粒子版](docs/screenshots/whale_source_vs_particle.jpg)

## 系统架构

![系统架构](docs/architecture.png)

> ① 浏览器 Vue 3 前端 → ② FastAPI 本地后端（`/api/data`、`/api/jobs`、`/api/assistant`、`/media`）→ 执行单元（拼片 worker → `prep/assemble_film.py` + ffmpeg；AI 镜头线程 → Seedream + Seedance；制作助手 → 对话 AI）→ ③ 外部服务（DeepSeek / 火山方舟；密钥在自己的 `.env` 或访客「AI 设置」）→ ④ 数据与产物（`out/`、`film/`、`sync-data.mjs`、任务记录）→ ⑤ 离线粒子管线。
> 可编辑源：`docs/architecture.html`（2000×1600，PNG 为 2× 4000×3200）；公式说明见 `粒子涌现_公式说明.md`（网页版 `web/public/docs/formula.html`）。

## 这个仓库里有什么 / 没有什么

- **有**：全部源码（后端 `server/`、前端 `web/src/` 与构建产物 `web/dist/`、粒子生成与渲染脚本 `prep/`、C++ 渲染器 `render/` + 已编译 exe、Go 编排 `orchestrator/`）、素材注册表 `film/`、文档与截图（`docs/`）、方案文档、开发日志（本 README 下半部分）。
- **没有**（本地产物，体积大或含密钥，被 `.gitignore` 忽略）：`.env`（密钥）、`.venv/`、`web/node_modules/`、`out/`（成片与素材视频、封面）、`shots/`（点云 `.bin`，最大 8.85 GB）、`work/`（实验中间件）、`server/jobs/*.json`。
- 因此刚 clone 下来时素材库是空的（`film/modules.json` 指向的 mp4 在 `out/` 里）；界面与拼片器能启动，补上 `out/`（或重跑 `prep/gen_*.py` + `orchestrator/particles.exe render --shot <name>` 重新生成）后 `cd web; npm run sync` 即可看到完整 22 个素材。
- README 里 `D:\deepseek文件区\粒子涌现\...` 是本机路径，按实际目录替换。

---

## 独立项目 · 快速开始（不依赖 manju / 漫剧，2026-12-26）

> 从这一版起，`粒子涌现/` 是**完全独立的项目**：自己带 `.env`、自己的 `.venv`、自己的 AI 客户端
> （`server/ai.py`，只用 Python 标准库直连 DeepSeek / 火山方舟），不再 import manju、不再读 manju 的 `.env` 或插件。
> 旧的 `manju` 只在历史记录里作为素材来源被提到，运行时不需要它。

**环境与依赖（一次性）**

```powershell
cd "D:\deepseek文件区\粒子涌现"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**配置 AI（可选）**：复制 `.env.example` 为 `.env` 填 Key；不填也能跑界面和拼片，访客可在制作界面「AI 设置」里填自己的 Key。

- 对话 AI（制作助手）：任意 OpenAI 兼容接口 —— `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`（默认 DeepSeek：`https://api.deepseek.com/v1` + `deepseek-chat`）
- AI 镜头：火山方舟 —— `ARK_API_KEY` / `ARK_BASE_URL` / `ARK_IMAGE_MODEL` / `ARK_VIDEO_MODEL` / `ARK_VIDEO_DURATION` / `ARK_VIDEO_RESOLUTION`（Seedream 文生图 + Seedance 图生视频）
- 实测用模型：`doubao-seedream-5-5-261028` + `doubao-seedance-2-5-flash-261115`（720p / 4s）

**启动**（两种都行）

```powershell
.\start.ps1            # 或双击 start.bat → 打开 http://127.0.0.1:8787/
# 等价于：
.\.venv\Scripts\python.exe -X utf8 -m uvicorn server.app:app --host 127.0.0.1 --port 8787
```

前端改完重新构建：`cd web; npm install; npm run build`（Node 20+；构建产物 `web/dist` 由后端同源托管）。
只想改数据 / 素材：`cd web; npm run sync`（读 `film/` + `out/` 生成 `web/src/data.json`）。

**新增的独立化文件**

| 文件 | 作用 |
|---|---|
| `server/settings.py` | 读项目根目录 `.env`（环境变量 > .env > 默认值） |
| `server/ai.py` | 自带 AI 客户端：对话（OpenAI 兼容）/ Seedream 文生图 / Seedance 图生视频，全部 urllib 直连 |
| `.env` / `.env.example` | 本项目的 AI Key / 模型配置（`.env` 已在 `.gitignore` 里） |
| `requirements.txt` | 独立环境依赖（后端 fastapi/uvicorn；管线 numpy/Pillow/scipy/opencv；可选 torch） |
| `.venv/` | 项目自己的 Python 环境（不共用 manju 的） |
| `start.bat` / `start.ps1` | 一键启动后端 + 打开浏览器 |
| `.gitignore` | 忽略 `.env`、`.venv`、`node_modules`、`out/` 等 |

> 离线粒子渲染的可执行文件（`render/particle_render.exe`、`orchestrator/particles.exe`）与 `prep/*.py` 本来就在本项目内；
> 只有少数「重新生成点云」的脚本需要额外可选依赖（torch / torchvision / `D:\tmp\MiDaS` 权重）。

---

## 开发日志（2026-12-19 起：进度 + 怎么跑）

---

## 独立项目 · 快速开始（不依赖 manju / 漫剧，2026-12-26）

> 从这一版起，`粒子涌现/` 是**完全独立的项目**：自己带 `.env`、自己的 `.venv`、自己的 AI 客户端
> （`server/ai.py`，只用 Python 标准库直连 DeepSeek / 火山方舟），不再 import manju、不再读 manju 的 `.env` 或插件。
> 旧的 `manju` 只在历史记录里作为素材来源被提到，运行时不需要它。

**环境与依赖（一次性）**

```powershell
cd "D:\deepseek文件区\粒子涌现"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**配置 AI（可选）**：复制 `.env.example` 为 `.env` 填 Key；不填也能跑界面和拼片，访客可在制作界面「AI 设置」里填自己的 Key。

- 对话 AI（制作助手）：任意 OpenAI 兼容接口 —— `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`（默认 DeepSeek：`https://api.deepseek.com/v1` + `deepseek-chat`）
- AI 镜头：火山方舟 —— `ARK_API_KEY` / `ARK_BASE_URL` / `ARK_IMAGE_MODEL` / `ARK_VIDEO_MODEL` / `ARK_VIDEO_DURATION` / `ARK_VIDEO_RESOLUTION`（Seedream 文生图 + Seedance 图生视频）
- 实测用模型：`doubao-seedream-5-5-261028` + `doubao-seedance-2-5-flash-261115`（720p / 4s）

**启动**（两种都行）

```powershell
.\start.ps1            # 或双击 start.bat → 打开 http://127.0.0.1:8787/
# 等价于：
.\.venv\Scripts\python.exe -X utf8 -m uvicorn server.app:app --host 127.0.0.1 --port 8787
```

前端改完重新构建：`cd web; npm install; npm run build`（Node 20+；构建产物 `web/dist` 由后端同源托管）。
只想改数据 / 素材：`cd web; npm run sync`（读 `film/` + `out/` 生成 `web/src/data.json`）。

**新增的独立化文件**

| 文件 | 作用 |
|---|---|
| `server/settings.py` | 读项目根目录 `.env`（环境变量 > .env > 默认值） |
| `server/ai.py` | 自带 AI 客户端：对话（OpenAI 兼容）/ Seedream 文生图 / Seedance 图生视频，全部 urllib 直连 |
| `.env` / `.env.example` | 本项目的 AI Key / 模型配置（`.env` 已在 `.gitignore` 里） |
| `requirements.txt` | 独立环境依赖（后端 fastapi/uvicorn；管线 numpy/Pillow/scipy/opencv；可选 torch） |
| `.venv/` | 项目自己的 Python 环境（不共用 manju 的） |
| `start.bat` / `start.ps1` | 一键启动后端 + 打开浏览器 |
| `.gitignore` | 忽略 `.env`、`.venv`、`node_modules`、`out/` 等 |

> 离线粒子渲染的可执行文件（`render/particle_render.exe`、`orchestrator/particles.exe`）与 `prep/*.py` 本来就在本项目内；
> 只有少数「重新生成点云」的脚本需要额外可选依赖（torch / torchvision / `D:\tmp\MiDaS` 权重）。

## 持续集成（CI）

`.github/workflows/ci.yml` 在 push / PR 到 `main` 时运行 4 个作业，**全部不需要 GPU、`out/` 素材或 API Key**（真实拼片用合成小片段，作业内安装 ffmpeg）：

| 作业 | 做什么 |
|---|---|
| `python` | `compileall` 检查 `server/`、`prep/`、`web/scripts/` 语法；安装 fastapi + uvicorn + pillow + numpy + scipy 后运行 `tests/smoke_backend.py`（启动临时 uvicorn，校验 `/api/health`、`/api/meta`）、`tests/test_backend.py`（只读接口、参数校验、任务创建/取消、assistant 解析、/api/data 缓存等 22 条标准库 unittest）、`tests/test_prep.py`（拼片器 load_json/probe/tool/print_list/make_sheet/main 错误分支 8 条）、`tests/test_dragon.py`（动作插值/注册表、配色、PTC1 读写、骨架蒙皮 9 条）与 `tests/test_dragon_more.py`（clouds/sampling/post/render/rig_auto/cli 20 条，全部合成数据 + mock）；安装 ffmpeg 后运行 `tests/test_ffmpeg_integration.py`（合成两段 1 秒小视频真实拼片，校验成片/时间线/转场/参数校验 4 条） |
| `web` | `cd web && npm ci && npm run build`（Vue 3 + Vite，Node 20），检查 `dist/index.html` |
| `go` | `cd orchestrator && go build ./... && go vet ./... && go test ./...`（`main_test.go`：manifest 解析/默认 fps、分镜路径、tail/max/ensureDir/which） |
| `cpp` | `g++ -O3 -std=c++17 -pthread -o particle_render_ci render/particle_render.cpp`；再运行 `tests/test_renderer.py`（合成 500 粒 PTC1 小点云渲一帧，校验 PPM 输出，并比较普通加载与 `--mmap 1` 输出一致） |

本地等价检查（Windows PowerShell）：

```powershell
.venv\Scripts\python.exe -m compileall -q server prep web/scripts
.venv\Scripts\python.exe tests\smoke_backend.py
.venv\Scripts\python.exe tests\test_backend.py
.venv\Scripts\python.exe tests\test_prep.py
.venv\Scripts\python.exe tests\test_dragon.py
.venv\Scripts\python.exe tests\test_dragon_more.py
.venv\Scripts\python.exe tests\test_ffmpeg_integration.py
cd web; npm ci; npm run build; cd ..
cd orchestrator; go build -o $env:TEMP\particles_ci.exe .; go vet ./...; go test ./...; cd ..  # -o 防止覆盖已跟踪的 particles.exe
g++ -O3 -std=c++17 -pthread -o $env:TEMP\particle_render_ci.exe render\particle_render.cpp
.venv\Scripts\python.exe tests\test_renderer.py          # 用已跟踪的 render\particle_render.exe
```

**验证记录**

- 2027-01-02 本机：`compileall`、`tests\smoke_backend.py`（22 模块 / 3 配方 / 1920×1080@30）、`tests\test_backend.py`（**22 passed**，只读接口/参数校验/任务创建取消/assistant 解析/`/api/data` 缓存）、`tests\test_prep.py`（**8 passed**，拼片器 `load_json`/`probe`/`tool`/`print_list`/`make_sheet`/`main`）、`tests\test_dragon.py`（**9 passed**，dragon 动作插值/注册表、配色、PTC1 读写、骨架蒙皮）、`tests\test_dragon_more.py`（**20 passed**，clouds 飞行帧+尾迹、sampling 采样与质感预设、post 调色/星空、render 逐帧流程与失败分支、rig_auto 绑定辅助与合成管状网格、cli 参数与分发）、`tests\test_ffmpeg_integration.py`（**4 passed**，ffmpeg 9.0.2 真实合成两段 1 秒小视频拼片，校验成片 320×180@30、时长约 1.6 秒与 `_timeline.json`）、`tests\test_renderer.py`（**2 passed**，Windows 渲染器普通加载/`--mmap 1` 输出一致）、`npm ci && npm run build`、`go build` / `go vet`、`go test ./...`（**ok**，4 组测试）、本机 g++ 编译均通过。
- 2027-01-02 GitHub Actions（run `53310492245`）：`python` / `web` / `go` / `cpp` **4/4 success**。
- CI 范围说明：真实素材库整片渲染（需 `out/` 大体积素材）、AI 接口与前端交互 E2E 此前已实测通过（见下文日志与 `web/README.md`），不属于待办；CI 用合成小片段、mock 与只读接口覆盖可离线部分。`dragon/` 源码已随仓库入库，两条 dragon 测试在 CI 中实际运行；Linux 的 POSIX `mmap` 分支在 CI 的 cpp 作业里随渲染器样例测试实际运行（限制见 `web/README.md`、`server/README.md`）。

---

---

## 当前进度：M0 跑通 ✅（2026-12-19）

**做了什么**：Python 生成 **5000 万粒子**的「光粒子树」目标点云 → C++ 渲染器渲出 1080p 单帧 → 实测耗时。

| 指标 | 实测 |
|---|---|
| 粒子数 | **50,000,000**（光丝 39M / 金珠 4M / 飘雪 5M / 装饰球 1.25M / 树体 0.5M / 顶星 0.25M） |
| 输出 | 1920×1080 PNG（`out/tree_M0.png`） |
| 生成 | 11.4 s（Python，含写 906 MB 的 `target.bin`） |
| 单帧渲染 | **1.22 s**（16 线程：load 0.29 + render 0.78 + reduce/bloom/tonemap 0.07） |
| 推算 15s 成片 | 450 帧 × 1.22s ≈ **9 分钟** + ffmpeg 合片（还没含运动更新） |
| 本机 | RTX 3060 Laptop 6GB（未用 CUDA）· 16 逻辑核 · 15.2 GB 内存 · g++ 16.2 |

> 结论：**5000 万粒子 / 1080p 离线渲染在本机可行**（CPU 16 线程就够快）；后面加运动/状态机后再看是否要 CUDA。

![M0 成图](docs/screenshots/tree_M0.jpg)

（当前画面：10 层裙摆光丝 + 红/金装饰球 + 金珠螺旋灯串 + 四芒顶星 + 飘雪。还是静态，没有涌现动画。）

---

## 目录

```
粒子涌现/
├─ prep/gen_tree.py          光粒子树目标点云生成器（Python + numpy）
├─ render/particle_render.cpp 粒子渲染器（C++17 + std::thread；读 PTC1）
├─ render/particle_render.exe 编译产物（103 KB）
├─ shots/tree/target.bin     5000 万粒子目标点云（906 MB）
├─ shots/tree/target.json    粒子分组 / 相机参数
├─ out/tree_M0.png            M0 成图（1920×1080）
├─ out/tree_M0.ppm            原始 PPM（5.9 MB）
└─ 粒子涌现_方案_v0.{1..4}.md/.docx/.pdf   方案 v0.1~v0.4
```

## 数据格式 PTC1（Python 写，C++ 读）

```
头 24 字节:  magic "PTC1" | u32 version=1 | u32 n | u32 r0 r1 r2
然后:        pos   f32[n][3]   (~600 MB @50M)
             color u8 [n][3]   (~150 MB)
             size  f32[n]       (~200 MB)   每颗粒子 1~3 px 的尺寸（>1.45 走高斯核，否则双线性 splat）
```
总大小 = 24 + 19×n → 50M = 950,000,024 字节。

## 怎么跑（本机）

```powershell
$env:Path = "D:\_tools\msys64\ucrt64\bin;$env:Path"
cd D:\deepseek文件区\粒子涌现

# 1) 生成目标点云（5000 万粒子，约 11s，906MB）
python prep\gen_tree.py --particles 50000000 --out shots\tree\target.bin

# 2) 编译渲染器（改过 cpp 才需要）
g++ -O3 -std=c++17 -o render\particle_render.exe render\particle_render.cpp

# 3) 渲一帧 1080p
render\particle_render.exe --input shots\tree\target.bin --out out\tree_M0.ppm ^
  --width 1920 --height 1080 --dist 3.6 --fov 24 --exposure 0.009 --bloom 0.05

# 4) PPM → PNG（Pillow）
python -c "from PIL import Image; Image.open(r'out\tree_M0.ppm').save(r'out\tree_M0.png')"
```

**关键参数**：`--exposure 0.009`（5000 万下必须压很低，否则一片白）、`--bloom 0.05`（再大背景会发灰）、
`--dist 3.6 --fov 24`（树的构图）、`--yaw/--pitch`（转相机，看 3D）、`--threads`（默认全部核）。

> **历史阶段说明（2027-01-02 补注）**：下面「已知问题」「下一步（M1）」是 2026-12-19 M0 阶段写下的待办，**不是当前状态**；其中「还不会动」「无 Go 调度」、星海/文字/人物/风景、16.5s 成片等均已在后续 M1 完成（见下文「M1 动画完成…」「Go 调度器…」及后续日志）。

## 已知问题（下一步改）

| 问题 | 现状 | 下一步 |
|---|---|---|
| 背景发灰 | bloom 把树的亮部扩散到整屏；`bloom 0.05` 时好很多，但仍有一点 | 提高 bloom 阈值 / 减半径；或改成只在树上做辉光 |
| 树的「丝」被 5000 万密度糊住 | 中轴亮成一片白；边缘能看到层 | 把光丝拆「暗底 88% + 闪点 12%」（已做）；可再拆亮/暗两层或分帧闪烁 |
| 还不会动 | 只有静态 target | **M1**：状态机 scatter→target→drift + 相机旋转 + 粒子 delay 涌现 |
| 装饰球像光斑 | 现在是大点高斯 + 渐变 | M2 再接球体贴图（高光/边缘光） |
| 无 Go 调度 | 手动跑 Python + C++ | M1 后接 `orchestrator`（分帧 / 断点 / 进度 / ffmpeg 合片） |

## 下一步（M1）

1. C++ 加时间参数 `--t`（0→1）：每粒子 delay + easing 从「随机球/噪声」移到 target；相机加 yaw 慢转 → 渲 3~4s 出第一段成片。
2. 跑 12fps 预览 → 调参数 → 30fps 出片。
3. 之后再做：星海漩涡 / 文字 / 人物 / 风景 → Go 调度串 5 段 → 16s 成片。

---

## 1 亿粒子测试（2026-12-19 追加）

用户反馈「50M 那个太假，上亿试试」→ 把目标点云扩到 **1 亿**，并顺手调了真实感。

| 项 | 50M（首版） | **100M（v3）** |
|---|---|---|
| 粒子 | 50,000,000 | **100,000,000** |
| 分组 | 光丝 39M / 金珠 4M / 雪 5M / 球 1.25M / 树体 0.5M / 星 0.25M | 光丝 87.2M / 金珠 8M / 球 3M / 星 0.7M / 树体 0.5M / 雪 0.6M |
| 生成 | 11.4 s · 906 MB | **26.7 s · 1,812 MB** |
| 单帧渲染 | 1.22 s | **1.75~1.93 s**（load 0.68 + render ~1.0 + 后处理 0.07） |
| 15s 成片（450 帧） | ~9 分钟 | **~14 分钟** |
| 成图 | out/tree_M0.png | out/tree_100m_M0.png（另 _bright 版） |

**v2/v3 改了什么（针对「假」）**：
- 有机轮廓：半径按方位角做低频调制（3/7/13 次谐波）→ 不再是标准圆锥
- 枝条更长更杂 + 摆动；光丝从「整条白线」改成「暗底 98.5% + 1.5% 亮闪点」
- 装饰球：球面漫反射 + 高光点（半程向量^42）+ 更大；顶星改尖（|cos2φ|^9）
- 飘雪从 6% 降到 0.6%（灰雾主要来源）；bloom 阈值改成「曝光后判断」→ 背景更黑

**还假的地方（下一步调）**：
1. 枝条还是规则的 10 层裙摆，缺少真实松枝的不规则分叉 → 加「次生小枝 / 针叶簇」
2. 装饰球仍是模糊光斑，缺球体高光 / 边缘反射 → 球面网格 + 法线着色（或换 sprite）
3. 光丝像绒毛不像针叶/灯丝 → 考虑用「亮点 + 短线」而非连续丝
4. 没有运动（闪烁 / 摇曳 / 相机旋转 / 涌现）——最影响「真」的可能还是动起来
5. 参考图的光晕/散景（bokeh）当前仅使用简单 bloom

### v4：加「发光粒子 + 下面的分层」（2026-12-19）

- **发光点**：新增 120 万颗大发光点（暖白 62% / 冷白 20% / 金 18%，size 1.6~5.1px 高斯核）→ 树上的灯点/星点
- **层底缘亮边（rim）**：每层底边加 300 万颗更亮的粒子 → 10 层「裙摆」的分层一眼可见
- 光丝再压暗（0.02~0.085），层间起点半径留 8% 缝 → 层与层之间能看出来
- 实测：100M、1080p 单帧 **2.35 s**（load 0.59 + render 1.63 + 后处理 0.06）；点云 1.81 GB
- 成图：out/tree_100m_v4.png（exposure 0.007 / bloom 0.10 / thresh 0.3）
- 注意：rim 在底部的投影是一圈椭圆光环，远看有点像「底座」——后续可让 rim 只亮 50%~70% 弧段或加噪声打散
- 下一步仍是：动画（闪烁/摇曳/相机/涌现）+ 次生枝

### v5：继续调（2026-12-19 深夜）

- 层缘亮边改「弧段 + 散开」：gate = 0.35 + 0.65*sin(3θ + tier*1.7)，径向 ±6%、纵向 ±1cm、随机熄灭 → 不再是一整圈「底座」
- 装饰球加 **边缘暗（n·v 视角因子）+ 更集中的高光（^60）** → 像红球/金球而不是 bokeh 圆环
- 成图：out/tree_100m_v5.png（exposure 0.007 / bloom 0.09 / thresh 0.3）
- 100M 单帧 ~2.3s（与 v4 一致）
- 仍可继续：加「次生枝 / 针叶簇」、加闪烁/摇曳、DOF、散景雪

### v6（参考「金色闪光圣诞树」）：暖金 + 五角星 + 金缎带 + 蓝青散景 + 雪 + 倒影 —— 卡在「1 亿 vs 颗粒感」

按用户给的参考图（暖金碎闪树、金色缎带、五角星、蓝青散景雪、地面反光）新写了 prep/gen_tree_warm.py（100M 配额：针叶 81.5M / 金缎带 6M / 闪点 2.5M / 五角星 0.6M / 小饰球 0.4M / 倒影 6M / 地光 1M / 雪 2M / 背景 180）。

- 5M 预览（out/tree_warm_preview_5m.png）：**碎金闪光的感觉对了** —— 星、雪、蓝青散景、金色颗粒都在。
- 但 **100M 时颗粒被密度压平**：树占 ~19 万像素 → 每像素 ~400 粒，加性叠加后颜色被削平、糊成白锥；雪/散景也一起灰屏。
- 试了多组 exposure（0.0012~0.3）、分组亮度配平、bloom 阈值 —— 100M 仍然不如 5M 的颗粒感。
- 结论：**「1 亿」和「碎闪颗粒感」在 1080p 下是矛盾的**（参考图那种碎金效果实际对应几百万~千万级可见粒子）。三条路：
  1. 这类「碎闪」镜头用 1000~3000 万（甚至 500 万）—— 颗粒感最好；
  2. 1 亿保留，但**分两遍曝光**（暗底层 + 闪点层分别渲，再合成）→ 需要渲染器支持分层输出；
  3. 1 亿只作为底层「烟尘/星云」，上面叠 1000 万亮闪点（合成）。
- 下一步待用户定。

---

## M1 动画完成：光粒子树「涌现」3.5s 1080p 30fps ✅（2026-12-20 凌晨）

按用户定的「① + ③」：**碎闪树用 500 万粒子（不上亿）**，上亿留给后面的星海/文字。
（v6 暖金版 × 5M：金闪颗粒 + 五角星 + 金缎带 + 蓝青散景 + 飘雪 + 地面倒影）

**渲染器新参数（--anim）**：
- --t 0..1 时间；--scatter 1.15 起始「尘埃云」半径；--twinkle 0.3 闪烁幅度
- --yaw/--pitch/--dist → --yaw1/--pitch1/--dist1：相机 smoothstep 缓动（0→6°、-1.5°、3.8→3.45）
- 每粒子的起始位置 / delay / 闪烁相位由粒子下标哈希得到（确定性，逐帧一致，无需改 PTC1 格式）
- 涌现：delay = 0.30·(高度) + 0.25·rand；0.35 的时长 ease-out 会聚；先底后顶 → 与「长出树」一致

**成片**：out/tree_warm_emerge.mp4 — 1920×1080 · 30fps · 3.5s · 105 帧 · H.264 · 7.9 MB（19 Mbps）
预览 gif：out/tree_warm_emerge_preview.gif（480px · 15fps）
关键帧：out/tree_warm_emerge_t25/t55/t100.png

**耗时**：105 帧 × ~0.36s = 38.1s 渲染 + ffmpeg 4s → 总 42.2s（5M 粒子，单线程程序多线程渲染 16 核）
脚本：prep/render_anim.py --seconds 3.5 --fps 30（逐帧调 C++ + ffmpeg 合片 + 关键帧）

**下一段**：把这段接到 Go 调度（orchestrator），然后做 星海漩涡（图标 atlas + 旋臂）/ 文字 / 人物 / 风景。

---

## M1 续：Go 调度器 + 星海漩涡 + 文字（2026-12-20 凌晨）

### Go 调度器 orchestrator/main.go → particles.exe
- particles render --shot tree / particles build / particles status
- 读 shots/manifest.json（每个镜头的点云、帧数、渲染参数）→ 帧任务丢进 worker 池（默认 4 进程 × 4 线程）
- **断点续渲**：已有帧跳过（--force 才重渲）；单帧失败重试 1 次；全部完成后 ffmpeg 编码 mp4；build 再按清单顺序 concat
- tree（105 帧）：4×4 并发 → **20.8s**（单进程时 38s）→ 编码后 out/tree.mp4
- galaxy（120 帧）：**61.9s** → out/galaxy.mp4
- text（90 帧）：**119.0s**（文字是 15M 密集小点，单帧更慢）→ out/text.mp4

### 星海漩涡（第 2 段，prep/gen_galaxy.py，20M 粒子）
- 3 条对数螺旋旋臂（θ = arm + 2.35·ln(r/r_min)）+ 亮核 + 260 段流光弧 + 亮星（4 芒）+ **约 3300 个图标**（心/星/气泡/播放/加号，各 150 粒）+ 散景 + 背景星
- 盘面在 XZ，相机 pitch -42° 俯视成椭圆；动画：尘云→旋臂（delay 随机 0.45）+ 相机 yaw 0→8°、pitch -42→-38、dist 4.0→3.85
- 4.0s / 120 帧；out/galaxy.mp4（13.9 MB）；静帧 out/galaxy_frame.png

### 文字（第 3 段，prep/gen_text.py，15M 粒子）
- PIL 用微软雅黑粗体画「粒子涌现」+ 细线 + PARTICLE EMERGENCE → mask 采样 → 世界坐标（dist=3.6 对齐）
- 主体 84%（暖白→金渐变）+ 光晕 10%（blur22 采样）+ 闪点 2.5% + 背景星尘
- 动画：尘云→字（随机顺序）+ 微转 yaw 0→1.5° + 闪烁
- 3.0s / 90 帧；out/text.mp4（7.4 MB）；静帧 out/text_frame.png

### 当前成片：out/final.mp4（10.5s，三段拼接）
顺序：**星海漩涡 4.0s → 文字 3.0s → 光粒子树 3.5s**（按 v0.4 计划，等 人物/风景 补上后再排到 16s 完整版）
out/final_preview.gif（420px/12fps，5.1 MB）

### 待做
- 人物（3s）、风景（3s）—— 需要素材（图/视频）→ 抽帧/抠像/深度/采样；或先用程序化占位
- 最终顺序：人物 3s → 星海 4s → 文字 3s → 风景 3s → 光树 3.5s ≈ 16.5s
- 转场（目前硬切）、音效/配乐

---

## 完整 16.5s 成片（5 段）✅（2026-12-20 凌晨，用 11月19日.mp4 补齐 人物/风景）

out/final.mp4 — 1920×1080 · 30fps · **16.5s** · 495 帧 · H.264 · 80.0 MB
顺序（按 v0.4 计划）：**人物 3.0s → 星海 4.0s → 文字 3.0s → 风景 3.0s → 光树 3.5s**

### 素材：C:\Users\ASUS\Desktop\11月19日.mp4（3840×2160 · 60fps · 22.69s · 267MB · AMV）
- 抽帧时间：人物 **0.3s**（黑发少女特写）；风景 **17.5s**（天台剪影 + 云海光柱）
- 先试过 cv2.inpaint 去中央「愛してる」字幕 → 抹痕太重（手/头发被抹花），**决定保留原字幕**（粒子化后是画面的一部分，也贴合主题）
- 裁掉上下黑边 + 底部英文字幕 → 1920×832（贴到 1080p 居中 124..956），上下留黑
- 脚本：prep/prep_video.py（抽帧/裁切可选 inpaint）、prep/gen_from_image.py（图 → PTC1）

### 图 → 粒子（gen_from_image.py，每个镜头 16M 粒子）
- 采样：概率 ∝ 亮度^0.65（亮处密、暗处稀 → 有「粒子感」不纯像照片）
- **颜色反推**：目标显示 T=c^2.2 → 需要 sum·exp = -ln(1-T) → 每粒亮度 b = -ln(1-T)/(count·exp)，exposure 0.25 → 曝光/tonemap/gamma 后大致还原原图（均值 0.628 vs 原图 0.658）
- 深度：亮=远、暗=近（z=±0.08）→ 相机微转有视差；闪点 0.15%×6 粒；光晕/尘埃/散景
- 动画：尘云→画面（随机 delay）+ 相机 yaw 0→3° / pitch 0→-0.8° / dist 3.7→3.55 + 闪烁
- 单帧渲染 ~2.1s（16M）；Go worker 池 90 帧：scenery 134.9s；people 之前同参数渲完
- 成片关键帧：out/people_frame.png（1.6s）、out/scenery_frame.png（11.6s）
- 注意：粒子化后偏「闪粉/雪花噪点」，不是照片级清晰；人物脸部略发白。想更清晰可提到 24M 或降低 exposure/闪点

### 最终清单（shots/manifest.json）
| 顺序 | 镜头 | 秒 | 帧 | 粒子 | 来源 |
|---|---|---|---|---|---|
| 1 | people 人物·愛してる | 3.0 | 90 | 16M | 视频 0.3s 帧 |
| 2 | galaxy 星海漩涡 | 4.0 | 120 | 20M | 程序化 |
| 3 | text 文字·粒子涌现 | 3.0 | 90 | 15M | PIL 文字 mask |
| 4 | scenery 风景·云海剪影 | 3.0 | 90 | 16M | 视频 17.5s 帧 |
| 5 | tree 光粒子树 | 3.5 | 105 | 5M | 程序化暖金 |
| 合计 | | **16.5** | **495** | | out/final.mp4 80MB；out/final_preview.gif 4.8MB |

### 可继续
- 转场（现在全是硬切）、配乐/音效（原视频有 AAC 音轨，可截一段）
- 人物镜头可试试 24M/降低闪点让它更「实」
- 上亿：留给后续更开阔的镜头（星海/文字已用 20M/15M，还没上亿）

---

## 改用管线素材 + 转场（2026-12-20）：人物/风景 换成《断剑月白》水墨卷轴

用户反馈：不用外部动漫视频；改用 **manju 管线生成的素材**。

### 选图（manju 项目 projects\断剑月白\干净样本_镜01-21\分镜图\，1080×1920 竖幅水墨）
- **人物**：shot_09.png 少女肖像（水墨淡彩）
- **风景**：shot_01.png 雪夜归人（灯笼、雪院、门里的人影）

### 新构图：「墨色卷轴」16:9（prep/gen_scroll.py，16M 粒子/镜头）
- 背景：源图 cover 放大 → 高斯模糊 48 → ×0.05 压暗 → 偏冷蓝（0.66,0.76,0.95）铺满 1920×1080
- 前景：源图缩成 562×1000 卷轴居中（y=40），圆角 28 + 羽化 16 → 叠在墨雾上
- 合成 1920×1080 底图 → 按亮度采样 16M 粒子（颜色反推同 gen_from_image，exposure 0.25）
- 深度：亮=远、暗=近；闪点 0.04%、光晕 1%、墨尘 3.5%、bokeh 200
- 动画参数不变：尘云→卷轴、yaw 0→3°、pitch 0→-0.8°、dist 3.7→3.55、twinkle .28
- 重渲：people 90 帧 + scenery 90 帧（scenery 59.9s，4×4 worker）；go build 重拼

### 转场：prep/finish.py
- 4 处 **0.4s 交叉溶解**（ffmpeg xfade）+ 开头淡入 0.45s + 结尾淡出 0.55s
- out/final.mp4 = **14.9s · 447 帧 · 65.7 MB**（转场版，当前成片）
- out/final_hardcut.mp4 = 16.5s · 495 帧 · 82 MB（硬切版备份）
- 新时间轴：people 0–3.0 → galaxy 2.6–6.6 → text 6.2–9.2 → scenery 8.8–11.8 → tree 11.4–14.9

### 备注
- 旧的「视频帧→粒子」方案（prep/prep_video.py、prep/gen_from_image.py）保留在代码里，但当前 manifest 已改用卷轴素材
- 卷轴边缘有一圈因背景模糊带来的「墨晕」光带（blur 取自源图）——现在当作光晕，可再压
- 后续可改：卷轴亮部还略糊/噪点；可加原声音乐；可把「上亿」留给星海/文字更开阔的版本

---

## 「粒子当像素点」：像素网格版（2026-12-20）✅ 已换进成片

用户问「用粒子当成像素点可以实现吗」→ 可以，写了 prep/gen_pixels.py：
**规则网格上 1 颗粒子 = 1 个像素（格子）**，粒子位置不抖动、颜色按像素反推 → 画面立刻变清晰。

| 方案 | 粒子数 | 每格 | 效果 | 点云 | 单帧渲染 |
|---|---|---|---|---|---|
| 随机采样（旧） | 16,000,000 | ~8–10 粒/px 抖动 | 糊、闪粉噪点 | 290 MB | ~2.1s |
| **像素网格 step=2（现用）** | **563,346**（格 518,400 = 960×540 + 闪点/光晕/尘） | 1 粒 / 2×2px 格 | 1px 点阵（LED/刺绣感）清晰 | **10.2 MB** | **0.25s** |
| 像素网格 step=1 | 2,271,370（格 2,073,600） | 1 粒/px | 逐像素，接近原图；需压 bloom（试片过曝） | 41 MB | 0.35s |

- 关键：渲染器对 size≤1.45 的粒子做双线性 1px splat → 网格定位在像素中心时恰好 1 粒 1px；
  亮度反推同前：b = -ln(1-c^2.2)/exposure，**exposure=2.0**（只 1 粒/像素，所以曝光要高）
- 实测：step=2 网格 518,400 粒；加闪点 1,656 + 光晕 25,920 + 尘 17,280 + bokeh 90 = 563,346
- Go 4×4 渲 90 帧：**7.6 秒**（之前 16M 版 60–135 秒）；全 5 段 build + 编码 36.6 秒
- 合成用 gen_pixels.py（复用 gen_scroll 的「墨雾 + 卷轴」构图）：
  --image shot_09.png --step 2 --out shots/people/people_px.bin --tag people
- manifest 已改：people → people_px.bin、scenery → scenery_px.bin，exposure 2.0 / bloom 0.02 / thresh 1.0
- 新成片：out/final.mp4 **14.9s · 447 帧 · 55.4 MB**（xfade 转场版）；inal_hardcut.mp4 16.5s/硬切
- 静帧：out/people_frame.png（t=2.5s）、out/scenery_frame.png（t=10.4s）
- 注意：step=2 时亮部有很多白点（闪点 + 亮格本身）；想更干净可 --sparkle 0 或 step=1 + --bloom 0.01

---

## 单图测试：Q 版角色 sample_1_12.webp → 粒子像素静帧（2026-12-20）

用户给了一张 Q 版喝奶茶少年（1080×2376，灰底）「只拿这个试试，先不用生成视频，先用图片」。

- 脚本：prep/gen_chibi.py；输入 C:\Users\ASUS\Desktop\sample_1_12.webp
- 抠图：底色 (141,131,132)，按色差做软 alpha → bbox 704×845 → 缩到 880 高 → 1920×1080 深蓝底居中
- 粒子像素格 step=2：**93,797 格**（只取 alpha>0.10 的格）；+ 闪点 900 + 暖光晕 2500 + 尘 2500 + bokeh 40 = **99,737 粒子**
- 色：淡彩提饱和 18%；亮度反推 exposure 2.0；bloom 0.02；ambient 0.004,0.008,0.016
- 输出：out/chibi_px.png（1920×1080 静帧）；点云 shots/chibi/chibi_px.bin 1.8MB；渲染 0.18s
- 底图对照：work/chibi_comp.png
- 踩坑：光晕采样先 clip 会全堆到底边成一条亮线 → 改成拒绝采样（只留画面内）

### chibi 静帧「继续改」：3 个变体 + 清理（2026-12-20）
- gen_chibi.py 加参数：--glow --dust --bokeh --sat --char-h；修掉光晕裁剪堆底边亮线（拒绝采样）
- 变体对比 out/chibi_variants.png（960×1722，三段）：
  - **step=3**（47,574 格 · 49k 粒）：粗点阵像 LED/十字绣，但脸糊了
  - **step=2（主图 out/chibi_px.png）**：107,050 格 · 108,650 粒；点阵感 + 清晰度平衡；去掉尘/bokeh、光晕 700、角色放大到 940 高、饱和 +22%
  - **step=1**（428,376 格 · 430,102 粒）：逐像素最清晰，接近原图 + 星光；out/chibi_step1.png / shots/chibi/chibi_step1.bin 7.8MB
- 主图点云 2.0 MB；渲染 0.18s；静帧 1.1 MB

---

## 选定 step=1（逐像素）→ chibi 主图 + 成片人物/风景全部换成 step=1（2026-12-20）

用户看完三档对比：**「对，1 比较好看」**（step=1 逐像素）。

- chibi 静帧：out/chibi_px.png 换成 step=1（430,102 粒子：格 428,376 + 闪点 1,026 + 光晕 700）；点云 shots/chibi/chibi_px.bin 7.8 MB
- 成片也同步换：gen_pixels.py --step 1 --sparkle 0.0004 --glow 3000
  - people → shots/people/people_px1.bin；scenery → shots/scenery/scenery_px1.bin（各 38.9 MB）
  - 每个：格 2,073,600（1920×1080 逐像素）+ 闪点 3,316 + 光晕 3,000 + 尘 69,120 + bokeh 90 = **2,149,126 粒子**
  - manifest：exposure 2.0 / bloom 0.01 / thresh 1.0（step=1 铺满整屏，bloom 必须压到 0.01，否则过曝）
  - 重渲：people + scenery 90 帧各 ~8s；go build 全片 39.6s；prep/finish.py xfade 转场
- 新 out/final.mp4：**14.9s · 447 帧 · 69.0 MB**（转场版）；inal_hardcut.mp4 16.5s / 82.7 MB
- 静帧：out/people_frame.png（2.5s）、out/scenery_frame.png（10.4s）—— 清晰度明显提升，像「水墨画 + 雪光/星点」
- 旧 step=2 的 people_px.bin / scenery_px.bin 已删（需要可 --step 2 重新生成）
- 对比表：out/chibi_variants.png（step=3 / 2 / 1）

---

## 3D 演示：光粒子树 360° 环绕转台（2026-12-20）

用户：「能做一个 3d 的出来吗」「可以不用人物和视频」→ 不动 chibi / 视频素材，直接拿现成的 **3D 点云光树**（warm_5m.bin，5M 粒子，10 层裙摆 + 螺旋金缎带 + 环绕装饰球 + 五角星 + 飘雪）做 360° 环绕。

- 渲染器加 --cam-linear 1（相机线性插值，转台匀速；之前 smoothstep 会两头慢）
- 脚本 prep/render_turntable.py：150 帧 / 30fps / 5.0s，1920×1080
  - 相机：--yaw 0→360（linear）、--pitch -8、--dist 3.85、fov 24
  - 粒子：--scatter 1.15 --gather 0.2 --delay-y 0.10 --delay-rand 0.12 → 前 ~0.5s 从尘云聚成树，之后树保持并转完一圈
  - 全程 --twinkle 0.3；exposure 0.022 / bloom 0.06 / thresh 0.3 / ambient 0.004,0.010,0.016
- 实测：150 帧渲染 **48.5s**（16 线程）+ ffmpeg → 总 55.4s
- 产物：out/tree3d_turntable.mp4（14.5 MB）、out/tree3d_turntable_preview.gif（2.2 MB）
  关键角度静帧：	ree3d_turntable_y000/y120/y240/y360.png
- 说明：这是真 3D 点云（每粒有 xyz），转一圈能看到金缎带绕到背面、层间/球的前后遮挡变化；不是 2D 图加位移

---

## 3D 文字：粒子 3D 字块 + 左右环绕（2026-12-20）

用户「用文字试试」→ 把「粒子涌现 / PARTICLE EMERGENCE」做成真正的 3D 字块（有厚度），相机 ±30° 环绕。

- 生成：prep/gen_text3d.py → shots/text3d/text3d.bin（21.7 MB / **1,196,042 粒**）
  - 字块结构（每块 = 前表面 + 后表面 + 侧壁）：
    - 前表面：mask 逐像素 1 粒（z=+T/2），暖白→金渐变
    - 后表面：逐像素 1 粒（z=-T/2，压暗）
    - 侧壁：mask 边界像素 × 26 层（沿 z，3.2px 一层；T=0.13 world ≈ 84px），按 mask 法线打光（左上来光）+ 前亮后暗
    - 副标题 T=0.06、细线 T=0.05 也各自挤出
  - 字块共 1,182,292 粒 + 闪点 4,200 + 光晕 3,500 + 尘 6,000 + bokeh 50
  - 亮度反推同像素格：b = -ln(1-c^2.2)/2.0（exposure 2.0）
- 动画：prep/render_text3d.py → out/text3d_orbit.mp4（**4.0s · 120 帧 · 1080p · 30fps · 19.8 MB**）
  - 相机 --yaw -30 → +30（cam-linear 线性）、pitch -4、dist 3.9、fov 24
  - 前 ~0.4s 从尘云聚成字（gather .25 / delay-rand .18）+ 全程 twinkle .28
  - 120 帧渲染 24.7s + ffmpeg → 总 29.8s（1.2M 粒子，单帧 ~0.2s）
  - exposure 2.0 / bloom 0.02 / thresh 1.0 / ambient 0.004,0.008,0.016
- 产物：out/text3d_orbit.mp4、out/text3d_orbit_preview.gif、out/text3d_orbit_ym30/y000/yp30.png
- 效果：yaw ±30° 时能看到字块的侧壁厚度（金色 3D 立体字）、副标题与线也有薄厚度；金属感来自侧壁法线打光

---

## 3D 粒子蝴蝶（参考图：蓝紫碎闪 + 青绿脉络 + 白核 + 触角 + HUD 扫描）2026-12-20

用户发来参考图「3D 粒子蝴蝶 + SCAN HUD」→ 全程序化做一个。

### 生成：prep/gen_butterfly.py → shots/butterfly/butterfly.bin（99.3 MB · 5,481,220 粒）
- **翅形**：前翅 / 后翅用样条闭合曲线（控制点）→ PIL 多边形 mask（左右镜像；后翅减去前翅遮挡区）
- **翅面碎闪**：2.8M 粒，随机撒在 mask 内；颜色按半径渐变 青绿(0,0.92,0.70) → 蓝(0.04,0.42,1.0) → 紫(0.42,0.12,1.0) → 淡紫；亮度 lognormal(平均~0.11) + 2.2% 亮闪点；再提饱和 55%
- **翅脉**：11 条（前 6 / 后 5）样条曲线 × 左右 × 24k 粒（青线）
- **轮廓**：翅缘 4×(2 前 2 后) × 90k 粒（细亮线）
- **身体**：胸 520k / 腹 380k / 头 160k + 白核 9k（叠粒发光）→ 青白
- **触角**：2 条曲线 × 32k + 端部小棒 7k
- **光晕** 260k（青蓝，翅后 z=-0.12）/ 尘 260k / bokeh 220
- **3D**：翅膀 z = 0.11·(|x|/0.95)^1.3 + 0.05·y + 前翅 +0.035 / 后翅 -0.015（微微 V 形上翘）；腹部 z 往后收 → 相机环绕有视差/遮挡
- 取景：K×1.27 缩小（避免 ±18° 环绕时切边）

### 渲染：orchestrator particles.exe build --only butterfly
- 4 worker × 4 thread：120 帧 **56.5s**（单帧 ~1.2s；5.48M 粒）
- 相机：--yaw -18→+18（cam-linear）、--pitch -8→-14、--dist 3.95→3.85、fov 24
- 开头 ~0.4s 尘云聚成蝴蝶（gather .25 / delay-rand .18）+ twinkle .28
- 参数：exposure 0.032 / bloom 0.05 / thresh 0.55 / ambient 0.004,0.008,0.016

### HUD：prep/hud_butterfly.py（参考图那层科幻扫描 UI）
- 用 cv2 读帧 → PIL 画 → ffmpeg：右上 SCAN 0→100% 进度条；右侧 P2 前翅 R / P3 后翅 R / P6 后翅 L / P5 头部 + 坐标 + 引线 + 十字准星；四角括号、刻度尺、左下状态；标题 SPECIMEN_07 // LEPIDOPTERA
- 成片：out/butterfly3d.mp4（**4.0s · 120 帧 · 1080p · 30fps · 9.4 MB**）
- 预览：out/butterfly3d_preview.gif；静帧 out/butterfly3d_f1/f2/f3.png
- 另有裸片 out/butterfly.mp4（无 HUD 9.7 MB）
- manifest 里 butterfly 标了 final: false；inish.py 会跳过 → 正片 final 仍是 14.9s 五段

### 蝴蝶 v3（「全部吧」：透亮蓝紫 + 更多白闪 + 网纹 + HUD 动态）2026-12-20
- 翅面：底色亮度 0.11→0.135 再回调 0.11，闪点 2.2%→2.8%，亮闪簇 12k/9k→21k/16k，光晕 260k→420k（更亮更透）
- **网纹**：新增 ①c 网格 51 万粒：绕翅根极坐标 —— 16 圈弧线（半径每 0.05 world 一圈）× 30 条射线，线宽 0.0028，亮度 0.06~0.20（青蓝细线，叠在翅面 z+0.01）
- 粒子总数 **5,877,855**（翅面 2.8M + 网纹 ~0.40M + 翅脉 528k + 轮廓 720k + 身体 1.06M + 触角 78k + 光晕 420k + 尘 260k + bokeh 220）；点云 106.5 MB
- 渲染 120 帧 80.8s（粒子变多，~5.97M）→ out/butterfly.mp4 9.3MB → HUD → out/butterfly3d.mp4 9.2MB
- **HUD 动态**：坐标 x/y 随扫描帧跳动（sin/cos 抖动 ±0.3），LOCKED 后回到基准值并变琥珀色；顶部 SCANNING...→LOCKED；新增横向虚线扫描线 + SCAN LINE y=…；SCAN 0→100% 与进度条
- 静帧：out/butterfly3d_f1/f2/f3.png；gif out/butterfly3d_preview.gif

### 蝴蝶 v4：扇翅膀（2026-12-20）
用户「让他可以动，像扇翅膀一样」→ 渲染器加**绕体轴（Y）的扇翅变换**：
- CLI：--flap 0.5（振幅 rad ≈ ±29°）、--flap-freq 2.2（t 0..1 内 2.2 个周期 → 4s 约 8.8 次扇动）、--flap-phase
- 实现：每粒 ang = flap·sin(2π·(freq·t+phase)) · kk · sign(x)（左右翅镜像转；kk 在 |x|=0.02→0.08 从 0→1，身体中轴不动）；
  绕 Y 旋转 (x,z)：x'=x·cosang − z·sinang; z'=x·sinang + z·cosang → 翅尖在 z 方向前后摆（近大远小 + 透视缩短），触角跟着轻摆
- manifest butterfly：--yaw -15→15 --pitch -8→-13 --dist 3.95→3.9（给扇翅留边）+ --flap 0.5 --flap-freq 2.2
- 重渲 120 帧 **79.5s** → out/butterfly.mp4 12.8MB → HUD → out/butterfly3d.mp4 **12.6 MB**
- HUD 左下状态改成 MODE: ORBIT + FLAP · FLAP ±29° 2.2Hz · TWINKLE 0.28
- 静帧：out/butterfly3d_flap_up.png（2.27s，SCAN 67%）、out/butterfly3d_flap_down.png（3.18s，SCAN 94%）

---

## 2.5D 海报立牌：单图 → 深度 → 3D 视差（2026-12-20）

用户给了一张竖版海报（星穹铁道 2 周年 · 卡芙卡），问「这种能改 3d 吗」→ 能：用**单目深度估计**给每个像素一个 z，相机环绕时人物从背景/文字里浮出来（2.5D，不是真建模）。

### 流程
1. **MiDaS 深度**：prep/depth_poster.py
   - clone github.com/isl-org/MiDaS → D:\tmp\MiDaS；权重 dpt_swin2_tiny_256.pt（164 MB，GitHub release，curl 断点续传）
   - 依赖坑：timm 1.0.32 / 0.9.16 的 swin2 与权重 key 不匹配 → 装 **timm==0.6.13**（MiDaS environment.yaml 写 0.6.12）→ 能加载
   - 预处理用 hubconf 里的 swin256_transform（256×256、mean/std 0.5）；模型输出 (1,256,256) 需自己 interpolate 到 1920×1080
   - 结果：work/poster_depth.npy（角色亮=近，背景暗=远）；work/poster_depth_vis.png 可视化
2. **点云**：prep/gen_poster3d.py
   - 背景：原图 cover 模糊 46 + ×0.10 冷调；前景：海报缩成 562×1000 羽化圆角卷轴居中（同水墨卷轴构图）
   - **逐像素 1 粒（step=1）**：2,073,600 格；z = (depth−0.5)×0.42 + 0.05（海报内），背景 z=−0.22
   - 亮度反推：b = −ln(1−c^2.2)/2.0（exposure 2.0）；闪点 320×2（很小，别盖住画面）；尘 3000 + bokeh 40
   - 合计 **2,077,280 粒**，点云 shots/poster3d/poster3d.bin 37.6 MB
3. **动画**：manifest 加 poster3d（final:false）→ Go build --only poster3d
   - --yaw -16→+16（cam-linear）、--pitch -5→-10、--dist 3.95→3.88；尘云聚（gather .22 / delay-rand .12）+ twinkle .2
   - 120 帧只花 **9.4s**（2.08M 粒，4 worker × 4 thread）；out/poster3d.mp4 17.8 MB（4.0s / 1080p / 30fps）
   - gif out/poster3d_preview.gif；静帧 out/poster3d_f1/f2/f3.png

### 效果 & 局限
- yaw ±16° 时：人物/前发/手臂比「2ND ANNIVERSARY」文字与背景靠前 → 视差、像立体立牌；文字与边框留在海报平面
- 这是 **2.5D**：单图深度估计没有真几何，边缘会有轻微“重影/拉伸”（角色轮廓与背景交界处）；不能转 360° 看背面
- 想更立体：--depth-amp 0.42→0.6；想更稳：降到 0.3

---

## 3D 星海漩涡 v2：会转的漩涡 + 图标 + 光剑（2026-12-20）

用户参考图（白点漩涡 + 心/星/气泡图标绕臂 + 大亮星 + 斜向光束，有动作）→ 在原来星海上加「旋转 + 图标线稿 + 亮星/光束」。

### 渲染器新参数（旋转）
- --spin 2.4（t 0..1 内绕 Y 轴总转角 rad ≈ 137°）；--spin-diff 0.55（内圈角速度 = 1+0.55·(1−r/1.15)，外层 1× → 旋臂边转边卷紧）
- 实现：每粒先绕 Y 旋转 ang = spin·t·(1+diff·(1−r/1.15))，再走相机 yaw/pitch

### 星海 v2 生成（prep/gen_galaxy.py 改）
- **图标改空心线稿**（icon_outline：心/星/气泡/播放/加号）并**每图标 6000 粒堆叠** → 83 个亮白线稿图标（之前 3333 个填充小图标又小又暗）
- **大亮星 flare ×60**：每颗 = 核心 30 粒叠 + 4 条芒（±x/±z 各 26 粒 ×3 叠）→ 4 芒亮星
- **斜向光束 ×4**：每条 36k 粒、长 1.45 world、亮度随距离衰减（像镜头光剑）
- 其余：3 旋臂 16.4M + 核心 1.3M + 亮星 0.44M + 流光 0.9M + 背景…；合计 **20,164,520 粒**，点云 shots/galaxy/galaxy_20m_v2.bin 365 MB
- 曝光/参数：exposure 0.012 · bloom 0.12 · thresh 0.3

### 动画（manifest galaxy3d，final:false）
- camera yaw 0→8°、pitch −42→−38°、dist 4.0→3.9；--spin 2.4 --spin-diff 0.55；--gather .35 --delay-rand .45（尘云进）+ twinkle .3
- 120 帧 63.3s → out/galaxy3d.mp4 **18.9 MB**（4.0s / 1080p / 30fps）
- gif out/galaxy3d_preview.gif；静帧 out/galaxy3d_f1/f2/f3.png
- 旧 galaxy.mp4（正片用的 v1 星海）没动；galaxy_20m.bin 保留

---

## 1 亿粒子星海漩涡（2026-12-20）：「这种用上亿做」

参考图：暖金核 + 玫红/洋红旋臂 + 蓝紫外缘的彩色星云银河 → 新写 prep/gen_galaxy100m.py，**1 亿粒**。

### 配方（100,000,000 粒 · 点云 1812 MB）
- **旋臂 80M**：3 条对数螺旋（k=2.05），宽旋臂 + 径向散开；颜色按半径 7 段渐变
  金橙(1,.84,.44) → 橙(.58) → 玫红 → 洋红(.16,.62) → 紫(.62,.20,.97) → 蓝紫(.32,.26,1.0) → 蓝(.2,.4,1.0)（整体提饱和 1.35×）
  亮度 lognormal 均值 0.024（雾感）+ 1.8% 亮闪点 + 内圈提亮
- **核 8M**：暖金密集核（高斯 r σ0.085）+ 内圈提亮 2.2× → 白热中心 + 金色光晕
- **雾 0.3M**：大柔光点（size 4–12，粉/紫/蓝）→ 星云底色
  （最初 4M 雾点 → 大高斯核 40×40 让单帧飙到 24.5s；砍到 30 万后 3.31s）
- **大亮星 50 颗**（4 芒 flare）+ **场星 ~11.7M**（全盘蓝白/粉/紫随机星点）
- 分块生成（4M/块）控内存：**28.7s** 写完 1812 MB

### 动画（manifest galaxy100m，final:false）
- camera --yaw 0→10、--pitch -28→-24、--dist 4.0→3.9
- --spin 2.0 --spin-diff 0.45（绕 Y 盘面转 115°，内圈 1.45× → 旋臂边转边卷）
- --gather .35 --delay-rand .45 尘云聚成 + twinkle .3
- 参数：exposure 0.03 · bloom 0.10 · thresh 0.4 · ambient 0.004,0.006,0.014
- 性能：单进程 16 线程单帧 **4.07s**（load .62 + render 3.31 + post .08）；Go 4 worker×4 thread 120 帧 **426.5s**（~3.55s/帧）→ galaxy100m.mp4 18.2 MB
- gif galaxy100m_preview.gif；静帧 galaxy100m_f1/f2/f3.png

### 说明
- 这就是「上亿」用在最合适的地方：盘面铺满 2/3 屏 → 100M 不糊，反而有星云颗粒感
- 想更亮/更金：调 exposure 0.03→0.035；想更暗更紫：0.02

### 1 亿星海 → 满屏版（用户：「小了直接满屏」）
- 相机拉近 + 更俯视：--dist 2.6→2.5、--pitch -40→-36、--yaw 0→10、--target-y 0.02
  （之前 dist 4.0 / pitch -28 → 椭圆只占屏幕 2/3；现在旋臂出血到四边，满屏）
- 重渲 120 帧 **433.6s** → galaxy100m.mp4 **30.7 MB**（4.0s / 1080p）
- gif galaxy100m_preview.gif 2.7 MB；静帧 galaxy100m_f1/f2/f3.png

### 1 亿星海 v3「加料 + HUD + 推进镜头」（用户：不够震撼、样式单调）
- 点云加料（gen_galaxy100m.py）：
  - **暗尘带**：旋臂采样时把偏移 0.62 rad 的螺线附近 0.13 rad 拒采 → 臂间留暗缝
  - **图标线稿 ×30**（心/星/气泡/播放/加号，6000 粒/图标，空心）→ 亮白线稿绕臂
  - **星团 ×600**（每团 36 粒高斯簇）→ 沿臂亮星簇
  - **核心光芒 ×8**（径向光柱）+ **斜向光束 ×4**（36k→30k 粒/条）
  - 大亮星 flare 50 → 90
- 渲染：--dist 2.9→2.4（推进）、--pitch -36→-42、--yaw -6→6、--spin 2.2 --spin-diff 0.5、exposure 0.024、bloom 0.12/thresh 0.35 → 120 帧 450.8s → galaxy100m.mp4 30.0 MB
- **HUD**：prep/hud_galaxy.py → out/galaxy100m_hud.mp4（28.8 MB）
  - 左上 SECTOR_07 // SPIRAL GALAXY M-100 + 100,000,000 PARTICLES · 3D VOLUME · SPIN 2.2 rad · ZOOM 2.90→2.40
  - 右上 SCAN 0→100% + 进度条 + SCANNING/LOCKED
  - 右侧 4 个标签（核心 CORE / 旋臂 ARM-1 / 旋臂 ARM-2 / 外缘 HALO）x/y 随机跳动 + 引线 + 十字准星（LOCKED 后回基准变琥珀色）
  - 扫描线 + SCAN LINE y=…、REC 闪烁、刻度尺、角括号、左下 MODE: SPIN + ZOOM、PARTICLE FIELD 进度条
- 文件：out/galaxy100m_hud.mp4 · galaxy100m_hud_preview.gif · galaxy100m_hud_f1/f2/f3.png；裸片 galaxy100m.mp4 + galaxy100m_preview.gif + galaxy100m_f1/f2/f3.png

---

## 1 亿星海 · 大爆炸版（①②③ 全做）2026-12-19

用户：① 开场「光点→爆炸成星系」+ 冲击环；② 镜头光斑/色散；③ HUD 更密（雷达/数据流）。

### ① 大爆炸（渲染器新参数 --bang --bang-ring --flash）
- 动画：--anim 1 --cam-linear 1 --scatter 0 --gather 1 --delay-y 0 --delay-rand 0
  → 粒子从原点按 ee = 1-(1-t)^3 展开（t=0 是 1 亿粒叠成的一个白点）
- --bang 0.32：半径中段过冲（u=0.42 处 ×1.32）→ 冲到最大再回落到星系大小
- --bang-ring 0.80：r≈0.60 的 **冲击环粒子**（新加 1.2M 亮环，r∈0.60±0.022）在 u≈0.46 被额外甩出 ~1.4×、再收回
- --flash 2.5：亮度 ×(1+2.5·e^(−8t)) → 开场「闪光」爆亮
- 镜头：--dist 3.4→2.4（推进）、--pitch -30→-42、--yaw -8→6、--target-y 0.02
- 生成：gen_galaxy100m.py 加 ring 组 → 100M 点云 1812 MB（31.5s）
- 渲染 120 帧 **378.6s** → out/galaxy100m.mp4 13.5 MB（裸片）

### ② 色散 + 镜头光斑（prep/post_galaxy.py 逐帧后期）
- 色散：R×1.0016 / B×0.9984（围绕 (960,525) 缩放）→ 画面边缘/核心出红蓝彩边
- 光斑：核心径向暖光晕（σ80+σ260）、**横向 anamorphic 拉丝**、2 条斜向星芒（22°/108°）、
  6 个对称 ghost 圆斑（沿 −22° 轴，暖橙/青/粉/绿/紫）、开场 ×3.4 增强（随爆炸闪）
- （光斑是 2D 后期叠加，所以不受相机透视影响）

### ③ HUD v2 更密（雷达 / 数据流 / 波形 / 时间码）
- 保留：SCAN 0→100% + 进度条 + SCANNING→LOCKED、4 个标签 + 坐标跳动 + 引线 + 准星、扫描线、角括号、刻度
- 新增：
  - 右上 **雷达**（3 圈 + 十字 + 旋转扫描线带拖尾 + 6 个 blip 随扫描点亮 + TGT LOCK）
  - 左侧 **DATA STREAM 数据流**（14 行滚动 hex/浮点/条块，6.4 MB/s）
  - 底部 **SIGNAL 波形**（60Hz 折线）+ 时间码 T+02.2s + REC 闪烁
  - 副标题加 BANG 0.32 · SPIN 2.2 rad · ZOOM 3.40→2.40；左下 MODE: BANG → SPIN + ZOOM

### 成片
- out/galaxy100m_final.mp4 **12.6 MB / 4.0s / 120 帧 / 1080p / 30fps**
- out/galaxy100m_final_preview.gif 2.1 MB；静帧 galaxy100m_final_f0/f1/f2/f3.png（f0 白点闪光、f1 冲击环扩张、f2 满屏星系、f3 锁定）
- 时序：t=0 白点 → t≈0.1–0.35 爆炸 + 环扩张过冲 → t≈0.4–0.9 收拢成满屏星系并旋转推进 → t≈0.9+ SCAN 100% LOCKED

### 大爆炸版「全加」：蓄能 0.4s + 三层冲击环 + LOCKED 闪白（2026-12-19）
- **蓄能 0.4s**：--charge 0.10（t<0.10 粒子钉在原点，亮度 0.30→2.0 渐强；相机照常推进）
  蓄能结束后 tA=(t−charge)/(1−charge) 用于展开/旋转/闪烁（相机仍按 tcur 线性）
- **三层冲击环**（渲染器 bangRing 改 3 个高斯带，生成器加 ring2/ring3）：
  - r≈0.60 白粉（1.2M，u≈0.40 甩出）、r≈0.80 青白（0.8M，u≈0.45）、r≈0.92 紫白（0.7M，u≈0.50）
  - 每层在各自时刻被额外甩出 1.4~1.7× 再收回 → 画面里依次能看到 3 圈彩环扩散
- **LOCKED 闪白**：后期在 t≈0.90 加全屏白闪（0.80·e^(−(t−.90)²/.013²)）+ 居中 LOCK ACQUIRED // TARGET M-100 / SCAN COMPLETE · 100%（琥珀色）
- 重生成点云 100M 32.0s；重渲 120 帧 **355.1s** → galaxy100m.mp4 14.6 MB → post → galaxy100m_final.mp4 **14.5 MB**
- 静帧：galaxy100m_final_charge.png（蓄能点）、..._lock.png（闪白+LOCK）、f0–f3；gif

---

## 2 亿粒子版（2026-12-19）：「2 亿吧」

在 1 亿「大爆炸 + 三环 + HUD」基础上把点云 ×2 → **200,000,000 粒**。

- 生成：gen_galaxy100m.py --particles 200000000（只改了 1 处：BF = 100M/N，大组亮度同比 ×0.5，曝光/颜色保持 100M 的外观；环/图标/光束/亮星数量不变）
  → shots/galaxy/galaxy_200m.bin **3624 MB**，**80.1s**
- 渲染：**--workers 1 --threads 16**（每个 worker 都要载入 3.6GB；4 worker 会 15GB 内存爆）
  - 单帧：load 2.81s + render 7.16s + post 0.10 = **10.16s**
  - 120 帧：**1067.7s（17.8 分钟）** → out/galaxy200m.mp4 15.4 MB
- 后期：post_galaxy.py 加了 CLI（src dst prefix 粒子标签 目标标签）：
  python prep/post_galaxy.py out/galaxy200m.mp4 out/galaxy200m_final.mp4 galaxy200m_final 200,000,000 M-200
  → out/galaxy200m_final.mp4 **15.2 MB**；HUD 显示 SPIRAL GALAXY M-200 / 200,000,000 PARTICLES
- 文件：galaxy200m_final.mp4 · galaxy200m_final_preview.gif · galaxy200m_final_f0/f1/f2/f3.png；裸片 galaxy200m.mp4
- 对比 100M：同样的画面，颗粒更细更密（更像连续星云）；100M 版本（galaxy100m_final.mp4）保留没动
- 内存实测：空余 6.8GB → 载 200M 点云 3.6GB + 缓冲 0.4GB 能跑；500M（9.5GB）必须改 mmap/流式，这次没走

---

## 5 亿粒子版（2026-12-19）：「5亿用这个备份改吧，有事也不会影响」

先备份：backup_20261219_pre500m/（gen_galaxy100m.py / post_galaxy.py / particle_render.cpp / .exe / manifest.json / README.md）→ 原 100M、200M 成片与脚本都没动。

### 改造
- **渲染器 --mmap 1**：Windows CreateFileMapping/MapViewOfFile 直接映射点云，不 fread 进内存；pos 偏移 24 / col 24+12n / size 24+15n
- **生成器 --memmap 1**：先写 24B 头 + 	runcate(24+19N)，再用 
p.memmap 分块填 pos/col/size（每 8 chunk / 每组 flush）→ 不再预分配 9.5GB
- BF=100M/N=0.2：大组亮度 ×0.2，曝光/颜色与前两版一致（外观保持，密度 ×5）
- manifest 加 galaxy500m（final:false，render 同 200M + --mmap 1）

### 实测
| 项 | 数值 |
|---|---|
| 粒子 | **500,000,000** |
| 点云 | shots/galaxy/galaxy_500m.bin **9059.9 MB（8.85 GB）** |
| 生成 | 179.8s（memmap 流式；free RAM 之后 8.6GB） |
| 单帧测试（16 线程，mmap） | load 0.01s + render 20.38s + post 0.09 → 20.58s |
| 正式渲染 | **--workers 2 --threads 8 + mmap：120 帧 1762.7s（29.4 分钟）**，2 进程 WS 8.65GB+7.48GB，free RAM 一度 0.8GB（共享页缓存）→ 全部成功 |
| 后期 | post_galaxy.py out/galaxy500m.mp4 out/galaxy500m_final.mp4 galaxy500m_final 500,000,000 M-500 |
| 成片 | out/galaxy500m_final.mp4 **15.6 MB**（4.0s / 1080p / 30fps）；裸片 galaxy500m.mp4 15.6 MB |

HUD：SPIRAL GALAXY M-500 / 500,000,000 PARTICLES。
文件：galaxy500m_final.mp4 · galaxy500m_final_preview.gif · galaxy500m_final_f0/f1/f2/f3.png。

---

---

## 模块化拼片系统（2026-12-19 晚）：「用模块化接入吧」

把「镜头」变成可插拔的 **模块**，把「成片」变成 **配方** —— 以后换镜头/调顺序/换转场只改 JSON，不动渲染。

### 新增文件
- `film/modules.json` —— 15 个模块：`card_title` `card_end`（片头/片尾卡）、旧五段（people/galaxy/text/scenery/tree）、9 个 3D 镜头（galaxy3d / galaxy100m_final / galaxy200m_final / galaxy500m_final / text3d_orbit / poster3d / butterfly3d / tree3d_turntable）
- `film/recipes.json` —— 3 个配方：
  - **`final_3d`**：card_title → people → galaxy100m_final → text3d_orbit → scenery → tree3d_turntable → card_end
  - **`final_3d_5e`**：同 final_3d，星海换 galaxy500m_final
  - **`final_all`**：card_title → people → galaxy3d → galaxy500m_final → text3d_orbit → poster3d → scenery → butterfly3d → tree3d_turntable → card_end
- `prep/gen_cards.py` —— 片头/片尾卡：PIL 生成（星点+冷光+辉光字+角括号+HUD 小字）→ `out/card_title.mp4` 2.2s、`out/card_end.mp4` 3.0s
- `prep/assemble_film.py` —— 拼片器：
  - 读模块表+配方 → 统一缩放 1920×1080/30fps → **xfade 链**（每处可指定转场名）→ 首尾 fade → libx264 crf17
  - 输出：`out/<recipe>.mp4` + `_preview.gif` + `_contact.png`（每模块一张静帧拼图）+ `_timeline.json`（每段起止时间）
  - `--list` / `--dry` / `--no-gif` / `--no-sheet` / `--set OLD=NEW`（临时换模块）/ `--out` / `--crf`
- `film/README.md` —— 模块/配方表 + 用法 + 怎么加新模块

### 成片
| 文件 | 时长 | 模块 | 大小 |
|---|---|---|---|
| `out/final_3d.mp4` | **21.8s** | 片头 + people + 1 亿星海 + 3D 字 + scenery + 光树转台 + 片尾 | 84.1 MB |
| `out/final_3d_5e.mp4` | 21.8s | 同上，星海换 5 亿 | 84.8 MB |
| `out/final_all.mp4` | **32.6s** | 片头 + people + galaxy3d + 5 亿星海 + 3D 字 + 海报 + scenery + 蝴蝶 + 光树转台 + 片尾 | 124.3 MB |

- 转场：`final_3d` = fade/fade/smoothleft/fadeblack/fade/fade；`final_all` 另加 dissolve 等
- 旧 `final.mp4`（14.9s 原 2D 五段转场版）、`final_hardcut.mp4` 保留未动
- 配套：`final_3d_preview.gif` 7.3MB / `final_all_preview.gif` 10.5MB / `final_3d_contact.png` / `final_all_contact.png` / `*_timeline.json`

### 用法
```powershell
$PY = "D:\deepseek文件区\粒子涌现\.venv\Scripts\python.exe"
& $PY -X utf8 prep\assemble_film.py --list
& $PY -X utf8 prep\assemble_film.py --recipe final_3d
& $PY -X utf8 prep\assemble_film.py --recipe final_3d --set galaxy100m_final=galaxy500m_final
& $PY -X utf8 prep\gen_cards.py
```

---

## Vue 3 前端（2026-12-19 晚）：「写个前端吧用vue」

`web/`：Vue 3.5 + Vite 6（无 UI 框架 / 无外部字体），深色 HUD 风格的作品集 + 成片时间线 + 拼片器。
**正在运行：http://127.0.0.1:4173/**（`npm run preview`，后台 job）；dev 用 `npm run dev` → 5173。

### 文件
- `web/`（package.json / vite.config.js / index.html / src / scripts / public/posters / screenshots / README.md）
- `web/vite.config.js`：自定义 `out-media-server` 插件 → `/media/*` 直接读 `../out/`（支持 Range 206，视频可 seek；不复制 4.2GB 素材）
- `web/scripts/sync-data.mjs`：`film/modules.json` + `film/recipes.json` + `out/*_timeline.json` → `web/src/data.json`（含描述 / 粒子数 / 标签）；`--posters` 用 ffmpeg 抽 18 张封面 → `public/posters/`
- `web/scripts/shot.mjs`：无头 Edge + CDP 截图助手（`--full` 整页；可传 preJS 滚动/点击）→ 已产出 `web/screenshots/01_hero…07_mobile.png`
- `web/src/components/`：`HeroSection` `ModuleGallery`（悬停预览 / 筛选 / 搜索 / 模态 / 上一部下一部 / 加入拼片器）`RecipeSection`（标签页 / 可点击时间线 / 播放头 / 转场链）`BuilderSection`（调序 / 每处转场 / 时长 / 淡入淡出 / CRF / 预设 / 导出 JSON / 复制渲染命令 / localStorage）`PipelineSection`（6 阶段幕后）
- `web/README.md`：跑法、结构、深链、加模块步骤、已知问题

### 拼片闭环（已验证）
- `prep/assemble_film.py` 新增 `--recipe-json film\my_cut.json`（并容忍 UTF-8 BOM）
- 拼片器「导出配方 JSON / 复制渲染命令」→ 本地一条命令出片
- 实测 `film/my_cut.json`（card_title → galaxy500m_final → butterfly3d → tree3d_turntable → card_end；fade/fadeblack/dissolve/fade）→ `out/my_cut.mp4` **16.6s / 36.1MB** + gif + contact + timeline

### 深链
`?s=modules|films|builder|pipeline`，`?preset=final_3d` 自动载入预设

### 屏幕截图（web/screenshots/）
01_hero（5 亿星海 Hero）· 02_modules（模块库卡片）· 03_films（配方面板+时间线）· 04_builder（拼片器载入 final_3d）· 05_pipeline（幕后）· 06_modal（模块模态）· 07_mobile

---

## 真坐标 HUD（2026-12-19 夜）：「用真实算的坐标吧」

之前 HUD 的 x/y 是写死基准 + 正弦抖动（装饰）。现在改成**真算**：从点云里挑 4 个真实粒子当地标，复刻渲染器同款变换，逐帧投影。

### 新增
- `prep/track_landmarks.py` —— 扫点云挑地标 + 复刻变换 + 逐帧投影 → `out/truth_<shot>.json`
  - 地标选择（真实粒子索引）：
    - 核心 CORE：r<0.025 里最亮的一粒
    - 旋臂 ARM-1：arm0、r∈[0.68,0.74]、臂中心 |dθ|<0.10 rad 里最亮
    - 旋臂 ARM-2：arm1、r∈[0.66,0.72]（同上）
    - 外缘 HALO：arm0、r∈[0.84,0.90]（同上）
    - 半径带刻意避开三层冲击环（.60/.80/.92 ± σ）；选在全程基本不出画的臂段
  - 雷达 6 个 blip：取 r∈[0.35,0.88]、|dθ|<0.08 的亮粒，按亮度贪心取 6 个（角度间隔 >0.75 rad）
  - 变换（与 `render/particle_render.cpp` 逐项一致）：
    `tA=(t−charge)/(1−charge)` → `ee=1−(1−tA)³` → 绕 Y `ang=spin·tA·ff, ff=1+diff·(1−r/1.15)` →
    `os=1+bang·e^(−((tA−.40)/.24)²)`，`re=1+ring·(k1+k2+k3)`（三层高斯带 .60/.80/.92）→ `x,z×=os·re; y×=os`
    → 相机 `yaw/pitch/dist` 线性插值、`target-y 0.02` → `x1,z1,y2,z2` → `depth=distE−z2` → `sc=f/depth, f=540/tan12°` → `sx=960+x1·sc, sy=540−y2·sc`
  - 输出每帧：`x,z,r`（银盘坐标/半径）、`sx,sy`（真实屏幕投影）、`on/edge/ready`
- `prep/post_galaxy_truth.py` —— 真坐标 HUD 后期（色散/光斑/扫描/数据流/波形/雷达/LOCK 闪白同前）
  - 标签：`x=±0.00 z=±0.00` + `r=0.00 px 1234,567`（真实值）
  - 准星 = 真实投影 (sx,sy)，随自转 / 爆炸过冲 / 相机推进移动；出画时贴边 + `EDGE` 标记
  - 雷达 blip：真实亮点的盘面极角 a 与归一化半径 rr（随自转旋转）
  - 副标题 `TRUE 3D→2D COORDS`；底部注释说明坐标系
  - 蓄能阶段（t<0.10，所有粒子在原点）：显示 `x=--- z=--- / CHARGE // 蓄能中`

### 用法
```powershell
$PY = "D:\deepseek文件区\粒子涌现\.venv\Scripts\python.exe"
& $PY -X utf8 prep\track_landmarks.py --shot galaxy500m
& $PY -X utf8 prep\post_galaxy_truth.py --shot galaxy500m
```
（galaxy100m / galaxy200m / galaxy500m 三个都跑了）

### 结果
- 重出 `out/galaxy100m_final.mp4`（14.9MB）/ `galaxy200m_final.mp4`（15.5MB）/ `galaxy500m_final.mp4`（16.0MB）+ 各自 gif / 静帧
- 用真坐标版重新拼片：`final_3d.mp4` / `final_3d_5e.mp4` / `final_all.mp4` / `my_cut.mp4`；`sync-data --posters` + web rebuild
- 旧「装饰读数」版成片/gif 备份在 `out/_decor_hud_backup/`
- 原始 `out/galaxy*m.mp4`（无 HUD 裸片）未动；`truth_galaxy*.json` 是坐标轨迹

### 验证（500m 抽帧，预测点周围 13×13 窗口亮度 vs 帧均值）
| 帧 | 帧均值 | core | arm1 | arm2 | halo |
|---|---|---|---|---|---|
| f30 (t=.25) | 53.4 | 255.0 | 223.6 | 230.7 | 241.6 |
| f66 (t=.55) | 71.2 | 255.0 | 103.9 | 86.9 | EDGE |
| last (t=1) | 81.4 | 255.0 | 89.1 | 119.4 | 110.0 |

→ 预测 (sx,sy) 都落在亮粒/亮团上（饱和或明显高于均值），说明变换/投影与渲染器一致。
f66 时 arm2/halo 被冲击环甩出画面（r 被 ×1.4~1.7）→ HUD 显示 EDGE（真实行为）。

---

## 真实遥测：数据流 / 波形也换成真算（2026-12-19 深夜）：「继续」

> ⚠️ 本小节记录的是 v1（SCAN% / 扫描线 / REC / 闪白仍是 UI 节奏、数据流 14 行）；文末「收尾：剩下的『UI 节奏』也全转真算」一节已把它们全部替换（TRACK、最亮行、MOTION、lock_i、15 行），**以文末为准**。



接着「真坐标」把剩下两块装饰（DATA STREAM 假 hex、SIGNAL 假正弦）也换成从**未加 HUD 的原始渲染帧**量出来的真实统计量。

### DATA STREAM（LEFT，14 行）—— `prep/post_galaxy_truth.py: measure()` / `init_grids()`
| 行 | 内容 | 算法 |
|---|---|---|
| 00 FRAME | i/119, t | 帧号 / t=i/119 |
| 01 LUMA | mean / p99 / max | 全帧亮度 `L=0.2126R+0.7152G+0.0722B`（0..255） |
| 02 SAT>=250 | % 与像素数 | `L>=250` 的像素占比（过曝/高光） |
| 03 CENTROID | (x,y) | **亮度平方加权质心** `ΣL²·x / ΣL²`（光学质心）|
| 04 CORE PEAK | px(x,y), L | `argmax(L)` 最亮像素位置与亮度 |
| 05 RADIAL | R_GYR, r_half | `sqrt(ΣL·r²/ΣL)`（回转半径）；32 个 30px 同心环带平均亮度降到中心一半的半径 |
| 06–09 CORE/ARM-1/ARM-2/HALO | x,z,r (+EDGE) | 地标粒子的真实投影（上一轮 truth json）|
| 10 BANG | ee / os / ringPeak | 来自 truth `state`：展开 ee、过冲 os、冲击环包络峰值 1+ring·Σk |
| 11 SCAN | % + 状态 | 扫描进度（按时间，UI 节奏）|
| 12 CRC32 | 0x… | 原始帧 RGB 像素字节的 `zlib.crc32`（每帧唯一，真实帧校验）|
| 13 SRC | bin 名 + GB | `galaxy_500m.bin 8.85 GB` 等 |

### SIGNAL 波形—— 真实「帧平均亮度历史」
- 预扫 120 帧的 mean luma（`hist`）；画整条（暗）+ 已播放段（亮）+ 当前帧游标（琥珀）+ `now / peak @ fNNN` + x 轴 f000/f040/f080/f119
- 100m 实测：mean luma 25.0 →（蓄能）→ 32 → 45 → 54.5（爆炸过冲）→ 50 → … → 57.9；peak @ f119
- 之前那 5 个同心环带的径向亮度剖面（`prof`）仍保留在 stats 里（r_half 就是用它算的）

### 改动 / 重出
- `prep/track_landmarks.py`：truth json 增加 `state`（tA, ee, os, ringPeak）
- `prep/post_galaxy_truth.py`：`init_grids()`（xx, yy, r, rbin, counts, rr2）、`measure()`、`hist` 预扫、新数据流 / 波形 / EDGE 贴边避让（H-160）、scan line 文字避开数据流
- 重出 galaxy100m / 200m / 500m `_final.mp4`（14.7 / 15.4 / 15.8 MB）；重拼 final_3d / final_3d_5e / final_all / my_cut；web `sync --posters` + rebuild
- 验证（100m f065, t=2.185s 实测值）：LUMA mean 51.52 p99 253 max 255；SAT 1.83% (37844 px)；CENTROID (959,551)；CORE PEAK (992,496) L=255；R_GYR 382px r_half 180px；BANG ee .87 os 1.27 ringPeak 2.18；CRC32 0x802C24FD；SIGNAL now 51.5 peak 57.9 @ f119

### 仍是「按时间走的 UI 节奏」（不是测量值，仅剩这些）
- SCAN 0→100%、扫描线 y、雷达扫描角（(t·3.2+0.4)·2π）、时间码 T+、REC 闪烁、LOCKED 闪白
- 所有坐标 / 雷达 blip / 数据流行 / 波形 / CRC / 统计量都是真实计算或测量

---

## 公式说明（单独文件）

**粒子涌现_公式说明.md** —— 真坐标 + 真实遥测的全部公式合集：常数表 / 地标选取 / 动画变换（gather·spin·bang·ring）/ 相机投影 / 状态判定 / 遥测公式（luma·centroid·R_GYR·r_half·CRC32·hist）/ 算例 / 后期与渲染器内部公式 / 验证数据 / 复现命令 / 哪些仍是 UI 节奏。

---

## 收尾：剩下的「UI 节奏」也全转真算（2026-12-20 凌晨）：「这些感觉可以转」

用户圈了「哪些仍是 UI 节奏（SCAN%、扫描线、雷达扫描角、时间码等）」→ 全部转掉：

| 原 UI 节奏 | 现在（真实） |
|---|---|
| 右上 SCAN% = `min(1,t/0.90)·100` | **TRACK% = tracked/4·100**，`tracked = #{地标: ready 且非 EDGE}` |
| 状态 SCANNING → LOCKED | **TRACKING 4/4**（4/4 但未锁）→ **ACQUIRING n/4**（冲击环把 ARM-2/HALO 甩出画面 → 3/4、2/4）→ **LOCKED** |
| 扫描线 `y = 0.83 − 1.66·min(t/0.90)` | **最亮行** `rowpk = argmax_row Σ_x L(x,y)`；标签 `SCAN ROW y=… (max ΣL …)` |
| 雷达扫描角 `(t·3.2+0.4)·2π` | **星系自转角** `ang = spin·tA = 2.2·tA` |
| 时间码 `T+ t·4.0` | `T+%05.2fs  f%03d  tA %.2f`（帧时间 + 帧号 + 动画时间）|
| REC 闪烁 `i%20<12` | **MOTION**：`dL = mean|L_i − L_{i−1}|`（480×270 抽样亮度，相邻帧差）；dL≥0.4 → ● MOTION，否则 ○ STATIC |
| LOCKED 闪白 `t≥0.90` / 横幅 | 绑定**真实重新捕获帧** `lock_i`：4 地标 ready 且非 EDGE、`tA≥0.5` 的第一帧；闪白 `0.80·e^(−((t−t_lock)/.013)²)`，`t_lock=lock_i/119`；横幅 `LOCKED AT f0xx` |
| 底部 PARTICLE FIELD 条 | **TRACK 条**：`█×tracked + ░×(4−tracked)` + `n/4 LANDMARKS · LOCK f0xx` |
| 数据流 14 行 | 加行 **11 MOTION**、原 SCAN 行 → **TRACK** → 共 **15 行**（00–14）|

### 真实锁定帧（`lock_frame()` 从 truth 自动算，不是写死）

| shot | tracked 时间线（0–119 帧） | lock_i | t_lock |
|---|---|---|---|
| galaxy100m | 0–11:0 → 12–48:4 → 49–57:3 → 58–75:2 → 76:3 → 77–119:4 | **f077** | 0.647 |
| galaxy200m | 0–11:0 → 12–48:4 → 49–55:3 → 56–73:2 → 74–79:3 → 80–119:4 | **f080** | 0.672 |
| galaxy500m | 0–11:0 → 12–47:4 → 48–56:3 → 57–74:2 → 75–119:4 | **f075** | 0.630 |

叙事：蓄能（0）→ 展开后被 4/4 跟踪 → 冲击环把 ARM-2/HALO 甩出画面（掉到 3/4→2/4 ACQUIRING）→ 回画重新捕获 4/4 → LOCKED + 闪白。

### 重出 / 同步
- `prep/post_galaxy_truth.py`：`measure()` 加 `rowpk/rowsum/dL`；`lock_frame()`；tracked/pct/state；MOTION；雷达 sweep=spin·tA；15 行数据流；TRACK 条；闪白/横幅绑 lock_i
- 重出 `galaxy100m/200m/500m_final.mp4`（14.8 / 15.5 / 15.8 MB）；重拼 `final_3d / final_3d_5e / final_all / my_cut`；`sync --posters` + web build
- `粒子涌现_公式说明.md` 更新：§5.2 行表（15 行）、§5.5 雷达、**新增 §5.6**（TRACK/LOCK/扫描行/时间码/MOTION/闪白公式 + 锁定帧表）、§7 闪白、§11 重写
- 现在唯一非测量项：**画面特效**（色散/光晕/拉丝/星芒/ghost/闪白幅度）与参数文本（MODE:/FLASH 2.5 等），属美术/参数

---

## 缩小的银河系（Milky Way mini，2026-12-20）：「如果用粒子生成缩小的银河系怎么样」

不铺满屏，做一个「悬浮在星空里的小银河系」；结构按银河系特征来：**棒 + 核球 + 4 条主旋臂（2 主 2 次）+ HII 粉红星云结 + 球状星团 + 银晕 + 大小麦哲伦云**。

### 生成 `prep/gen_milkyway_mini.py` → `shots/milkyway/mw_mini.bin`（50,000,000 粒 / 906 MB / 11.2s）
| 结构 | 粒子 | 说明 |
|---|---|---|
| 棒 BAR | 8.5M | 椭球 `σx=.185, σz=.048`，转 28°；暖金 (1,.82,.56)，中心提亮 |
| 核球 bulge | 5.5M | 3D 高斯 σ≈.05；暖金 |
| 旋臂 arms | 26M | 4 条对数螺旋：`θ=off + 1.55·ln(r/0.20)`，off = 0, π/2, π, 3π/2；2 主（w=1）2 次（w=.62）；r .12→1.0；宽 `w=.013+.043r`；颜色 暖白→奶油→粉→紫蓝→蓝白 |
| HII 结 | 0.65M | 420 个粉/蓝星云团（σ=.0045+.010r） |
| 盘面场星 | 4.5M | 半径/厚度分布，暗星 |
| 银晕 | 2.2M | 球状分布（压扁 0.62），暖白暗星 |
| 球状星团 | 0.135M | 90 簇 × 1500 |
| 大小麦哲伦云 | 0.26M | 不规则小卫星斑（LMC 0.34 / SMC 0.18） |
| 远景星场 | 60k | 稀疏背景星（不再铺满，避免灰底噪点） |
| 4 芒亮星 | 26 | 16 颗在盘面 + 10 颗前景 |
| 余量 | → 盘面场星 | 贴近星系，不污染背景 |

尺度：归一化半径 1 → **世界半径 `R_W=0.50`**（画面里银河直径只占 ~35–40%）；相机 dist 3.15→2.95、pitch −33→−28、yaw −12→10。

### 动画 `prep/render_milkyway.py`（120 帧 4.0s / 1920×1080 / 185.9s）
- `--anim 1 --cam-linear 1 --scatter 0.85 --gather 0.32 --delay-y 0.08 --delay-rand 0.20`（尘云 → 银河）
- `--spin 1.7 --spin-diff 0.35`（缓慢自转，内圈略快）
- `--twinkle 0.28`；`exposure 0.024 · bloom 0.10 / 0.40 · ambient 0.003,0.004,0.010`
- → `out/milkyway_mini.mp4` **11.0 MB** + `milkyway_mini_preview.gif` + `milkyway_mini_f1/f2/f3.png`

### 接入
- `film/modules.json` 加 `milkyway_mini`（模块 15 → **16**）；`sync-data` 加描述/50M；`sync --posters` + build；poster `web/public/posters/milkyway_mini.jpg`
- `prep/depth_maid.py` 等女仆相关已在上一步删除（现在项目里没有 maid）

### 调参 / 可继续
- 更小/更大：`gen_milkyway_mini.py` 的 `R_W`（0.5→0.4 更小）或相机 `dist`（3.15→3.6 更小）
- 颜色：`palette_arm` 的 stops（想更写实可把粉/紫调低，蓝白臂+金核）
- 可加「星图标注版」：银心 / 棒 / 盾牌-半人马臂 / 英仙臂 / 人马臂 / 矩尺臂 / 太阳（26,000 ly）/ 比例尺 100,000 ly（做一张静帧或叠加版）
- 可加「缩到很小再推近」的镜头（dist 6→3）

### v2「大一点 + 写实」（2026-12-20 01:20）

用户：「大一点并且写实」→ 尺寸 ×1.8、粒子 50M → **100M**、重做配色/结构/暗尘带/调色。

**大**
- `R_W` 0.50 → **0.68**（世界半径）；相机 `dist 2.80→2.66`、`pitch −35→−31`、`yaw −10→+8` → 银河直径从画面 ~35–40% → **~65%**（~1300px），上下留黑但主体很大。
- 粒子 **100,000,000**（`mw_mini.bin` 1812 MB；生成 26.7s）；渲染 120 帧 **360.5s**（单进程 16 线程）

**写实**（`gen_milkyway_mini.py` 改）
- 配色去粉紫：核球/棒 深金橙 `(1.0,.78,.44)` → 臂 暖白→奶油→淡蓝白→蓝白；整体 sat 1.26（比 v1 的 1.42 收敛）
- 核球更小（σ .052→.044，b 0.050→0.032）；棒更细（σz .048→.040）+ 金橙 → 不再是一大坨白
- 旋臂更窄（`w=.009+.030r`，θ 散 .085）＋ **亮度沿臂成团起伏** `b *= 0.52 + 0.95·(0.5+0.5·sin(7.3θ+5.1r+arm·2.1))` → 断续的星云带
- **暗尘带（粒子层面）**：沿旋臂内缘 `+0.048 rad` 挖空（|Δθ|<0.034，r>0.20；拒采 ~24%，用 /0.76 补偿）＋ 4% 棕褐暗尘粒子（b .04–.16）
- **OB 星团** 1400×120 蓝白亮团；**HII** 700 个更小红点 `(1.0,.36,.34)`（尺寸 .55–1.1）；球状星团 80×1200 更暗
- 星族色调抖动：34% 偏蓝 / 16% 偏暖
- 银晕 .044→.022、盘面场星 .09→.055、远景星 60k → 背景更黑，去掉均匀灰雾
- 新增 **`prep/post_milkyway.py`（后期，122s）**：
  - **解析式暗尘带**：对每帧按相机参数把屏幕像素反投影 → 银盘 `(x,z)` → `θ_arm(rn)=off+1.55·ln(rn/0.20)+spin·tA·ff(rn)`；`dust=exp(−(wrap(θ−(θ_arm+0.048))/0.070)²)·env(rn)·settle(t)`；在臂内缘压暗 42% + 棕褐调（+ 淡臂间尘 10%）
  - **调色**：levels `(x−.012)/.88`、γ .92、饱和度 ×1.55、对比 ×1.30、暗部偏蓝 / 高光偏暖
  - 输出 `out/milkyway_mini.mp4` **13.6 MB** + gif + f1/f2/f3；raw 留 `out/milkyway_mini_raw.mp4` 12.9 MB
  - 渲染用 `exposure 0.014 · bloom .085/.45 · ambient .0025,.0035,.009 · twinkle .18 · spin 1.7/diff .35`

命令：`gen_milkyway_mini.py` → `render_milkyway.py` → `post_milkyway.py`；前端 `sync --posters` + build（`milkyway_mini` 仍第 16 个模块，100M 描述已更新）。

---

## 天文照片参考：Hubble NGC 1300 → 粒子星盘（2026-12-20）：「如果参考天文照片呢」

直接拿一张真实天文照片当**参考 + 像素源**：Hubble 的棒旋星系 **NGC 1300**（ACS，2005；NASA, ESA, and The Hubble Heritage Team (STScI/AURA)）。
原图：`work/astrophoto/ngc1300.jpg`（3840×2191，来自 ESA/Hubble `opo0501a` / Wikimedia Commons；`ngc1300_esa.jpg` 为 6637×3787 原版）。

### 生成 `prep/gen_galaxy_photo.py` → `shots/galaxy_photo/ngc1300.bin`（60,000,000 粒 / 1087 MB / 65s）
- 读图 → 去底：`Lv=(L−.050)/.85`、`C=(RGB−.045)/.85`、γ .95；`mask = Lv>.030`
- **椭圆软窗**（照片里旋臂几乎顶到边，硬边会露出矩形/梯形）：中心 (1900,1050)、EA 1900、EB 1120，`WIN=smoothstep((1−ρ)/0.14)`；采样权重 `w=(0.25+Lv^1.2)·WIN`，颜色 ×WIN → 边缘自然渐隐
- 采样 60M 粒（jitter ±0.55px、双线性取色）→ 盘面 `xw=(px−CX)/EA·0.72`、`zw=(py−CY)/EA·0.72`（世界 1.44×0.85，画面 ~65%）
- 厚度：`σ_y=0.0025+0.013·exp(−r/0.28)`（核球略厚、盘薄；太大核球会竖着拉丝）
- 尺寸 .62–1.25（1.2% 闪点 1.7–2.4）；颜色 sat ×1.12；`--gain` 可调

### 动画 `prep/render_galaxy_photo.py`（120 帧 4.0s / 1080p / 267s → `out/ngc1300_particles.mp4` 8.9MB）
- **相机仰角很重要**：圆盘在 XZ 平面，`pitch` 是仰角，俯视需 `pitch≈−65~−90`（之前 −35 是椭圆盘，−14 会压成细条）；本片 `pitch −68→−62° · yaw −6→+7° · dist 2.80→2.66`
- `--spin 0.9 --spin-diff 0.12`（短自转；差速小，保持照片结构）、`--gather 0.30 --scatter 0.90 --delay-y .06 --delay-rand .18`、`--twinkle 0.16`
- `exposure 0.0048 · bloom .06/.55 · ambient .002,.003,.008`
- 逐帧调色（脚本内 `grade`）：levels `(x−.015)/.85`、γ .95、sat ×1.45、con ×1.18、暗部偏蓝/高光偏暖 → 暖金棒、蓝白臂、粉红 HII、前景星
- 输出 `ngc1300_particles.mp4` + `_preview.gif` + `f1/f2/f3.png`；raw 不留

### 结果 / 定位
- 这就是「真实 Hubble 照片的粒子版」：暖金棒 + 暗尘带 + 蓝白旋臂 + 粉红 HII 结 + 前景星都在，粒子闪烁 + 自转 + 轻微俯仰 → 目前最写实的一版
- 与 v2（程序化 100M）区别：v2 是「程序化写实风」（凭空搭的棒+4 臂+解析尘带）；本片是「照片参考/像素化」，细颗粒与暗尘来自真实照片
- 版权：NASA/ESA/Hubble Heritage Team（STScI/AURA）；个人作品请保留署名，勿商用
- 前端：`film/modules.json` 加 `ngc1300_particles`（模块 16 → **17**）；`sync-data` 加描述/60M；`sync --posters` + build；`web/screenshots/02b_ngc1300_module.png`

### 命令
```powershell
& $PY -X utf8 prep\gen_galaxy_photo.py       # 60M → shots/galaxy_photo/ngc1300.bin
& $PY -X utf8 prep\render_galaxy_photo.py    # 渲染 + 调色 → out/ngc1300_particles.mp4
```

---

## NGC 1300 · 2 亿粒子「复刻」：不把粒子当像素（2026-12-20）：「加到2亿去不把粒子当像素，用粒子复刻」

用户：上一版 60M 是「照片像素化」（每粒对像素、颜色=像素值）；这版 **200,000,000 粒**，照片只作参考（色相/结构/权重），每粒是**独立恒星粒子**：

### `prep/gen_galaxy_photo_200m.py` → `shots/galaxy_photo/ngc1300_200m.bin`（200,000,000 粒 / 3624 MB / 236s）
- 输入：`work/astrophoto/ngc1300.jpg`（3840×2191；ESA 10.8MB 原图下载后截断 → 用 Wikimedia 3840 版）
- 照片参考量：`Lv=(L−.05)/.85`、`C=(RGB−.045)/.85`、`WIN` 椭圆软窗、`w=(0.10+Lv^1.05)·WIN`
- 采样 195,742,720 粒（分 20M 块，rng.choice 权重采样）：**jitter ±1.4px**（破像素网格）、双线性取色
  - 色相 `hue=C/max(C)`；**每粒亮度** `b=lognormal(ln .50, σ .52)`（独立于像素亮度）→ `B=l v^1.0 · b · .85`
  - 亮星 1.0%：b 1.25–2.0、size 1.35–1.85；超亮 0.15%：b 2.0–3.0、size 1.85–2.6 → 闪烁/粒子感
  - 星色抖动：14% 偏蓝、12% 偏暖
  - **3D 厚度**：`σy=.0035+.018·exp(−r/.30)`（核球厚、盘薄）→ 相机俯视/自转有视差
- 额外：**银晕 2.5M**（三维球状 r .28–1.43、压扁 .55、暖/蓝暗星）；**球状星团 120×2083**；**4 芒前景亮星 60 颗**（40 颗在盘外、20 颗前景）
- 总计 200,000,000 粒

### 渲染 `prep/render_galaxy_photo_200m.py`（120 帧 4.0s / 1080p / 651s）
- **3 worker × 5 线程并行 + `--mmap 1`**（3.6GB 点云共享页）→ 604.9s 渲染 + 41s 调色
- 相机/动画同 60M 版：`pitch −68→−62 · yaw −6→+7 · dist 2.80→2.66`、`spin 0.9/diff .12`、`gather .30/scatter .90`、`twinkle .16`
- `exposure 0.0027 · bloom .06/.55 · ambient .002,.003,.008`；调色 `lo .014 / div .82 / γ .93 / sat 1.50 / con 1.20`
- → `out/ngc1300_200m.mp4` **6.3 MB** + `_preview.gif` + `f1/f2/f3.png`（旧 60M 像素版 `ngc1300_particles.*` 保留作对比）

### 踩坑 / 调参
- 200M 后若还是「像素感」：jitter、亮度 lognormal、亮星子集、3D 厚度是四个关键；只加数量不加星粒分布 = 更细的像素化
- 初版 halo 4M 有太多「棕色球状 bokeh」（hi 0.4% × size 1.7–2.6）→ 减到 2.5M、hi 0.015%、亮度 .028、size 1.0–1.5
- 亮度方差 σ .68 → .52（噪声太碎会糊）；厚度 .024 → .018（核球拉丝）
- 曝光：200M 密度高，`0.0027`（60M 像素版用 .0048）；核球仍略过曝 → 被调色收一点
- 模块：`film/modules.json` 的 `ngc1300_particles` 改指 `ngc1300_200m.mp4`（标题「NGC 1300 · 2 亿粒子复刻」，粒子数 200M）；`sync --posters` + build 已更新；poster 重抽

### 更粒子版 v3（2026-12-20 16:07）：「让他更粒子吧」

200M 云重生成 + 渲染 120 帧 → `out/ngc1300_200m.mp4` **6.5 MB**（旧「柔和版」留 `ngc1300_200m_soft.mp4`）

**生成 `gen_galaxy_photo_200m.py`（v3）**
- 底光调暗：`b ~ lognormal(ln .12, σ .75)`（中位 .12，之前 .50）→ 颗粒感/暗部留黑
- 亮星三级（之前 4% / 0.8% / 0.1%）：**5% / 1.5% / 0.3%**，更亮更大：`b` 1.1–2.0 / 2.0–3.2 / 3.2–5.2；`size` 1.25–1.85 / 1.85–2.6 / 2.6–4.2（底光 size .55–1.15）
- 银晕更暗底（.020）+ 亮点 0.12%；球状星团略亮（.22–.68）

**渲染 `render_galaxy_photo_200m.py`（v3）**
- `exposure 0.0022`（底光暗了所以比 v2 的 .0027 还低）· `twinkle 0.42`（更强闪烁）· `bloom .05/.55`
- `spin 1.15 / diff .20`（转得更明显，差速大些）、`gather .30/scatter .90`
- **后期加星芒**：grade → unsharp(σ1.4, 0.22) → **4 芒星芒 glint**；sites：对 graded 帧取亮度局部极大（`lum>0.42 & <0.97`，9×9 dilate）→ 按亮度排序 → 最小间距 20px → 最多 800 个；`amp/L` 由坐标 hash 决定，`tw=0.58+0.42·sin(2π(h+1.8t))` → 星芒随帧闪烁；星芒位置跟着画面亮星走（随星系自转）
- 渲染 757.3s + 调色/星芒 62.9s（3 worker × 5 线程 + mmap）；总 826s
- 前端 `ngc1300_particles` 描述/标签更新 + poster 重抽 + build（模块 17）
- 后台 preview 重启 → http://127.0.0.1:4173/ 正常

**说明**：星芒是按帧检测亮星 + 解析十字叠加的后期；底光/亮星比例改的是真实粒子亮度；闪烁来自 renderer 的 per-particle twinkle（0.42）+ 星芒相位。

### 像行星一样慢转 v4（2026-12-20 16:35）：「让他像真实的行星那么转，速度慢一点，不要开头那幕」

1. **不要开头那幕（gather 尘云聚成星系）**：渲染时把时间映射成 `t0=0.60 → 1.0`（`--t0 0.60`）。t=0.60 时 tA=(0.6−.1)/.9=.556 ≥ delay_max(.24)+gather(.30)=.54 → 所有粒子 ee=1 已完全成形；**第 0 帧就是完整星系**，不再有尘云/半成品。
2. **像行星那样慢转**：`spin 1.15 → 0.82`、`spin-diff 0.20 → 0.06`（更接近刚体自转，不再明显内快外慢）；实际有效时段 tA .556→1 → 4s 约转 **~20°**（v3 是 ~2.1s 转 ~30° → 角速度约降 2.5×）。
3. **相机几乎不动**：`yaw −2→+2° · pitch −66→−64° · dist 2.80→2.79`（v3 是 −6→+7 / −68→−62 / 2.80→2.66）→ 只剩很轻的推近与俯仰，像看一颗原地自转的星球。
4. **保留**：200M 星粒、底光暗 + 亮星三级 5%/1.5%/0.3%、jitter、3D 厚度、银晕、球状星团、twinkle 0.42、unsharp、4 芒星芒（相位仍随帧闪）。

**产物**：`out/ngc1300_200m_v4.mp4` **1.82 MB**（慢 + 静 → 码率小）、`ngc1300_200m_preview.gif` 1.14 MB、`f1/f2/f3.png` 重存（f1=已成形、f3=转 ~20°）。
**小坑**：旧 `ngc1300_200m.mp4` 被一个 msedge 进程锁住（无法覆盖/改名）→ 新文件用 `_v4` 名；`film/modules.json` 的 `ngc1300_particles` 指向 `ngc1300_200m_v4.mp4`；`sync --posters`（poster 16:35）+ build + 重启 preview（4173）。
渲染 700.6s + 调色/星芒 56.8s = 757s（脚本里 ffmpeg 写目标被锁失败 → 用临时 `_ngc_v4_tmp.mp4` 手动编码并复制成 v4、重建 gif）。
旧的 v3（`ngc1300_200m.mp4`，含 gather 开头/快转）、柔版（`ngc1300_200m_soft.mp4`）保留作对比。

### 放大 + 加长 v5（2026-12-20 17:02）：「放大一点时间长一点」

**放大**：相机 `dist 2.80 → 2.45`（`--dist 2.45 → --dist1 2.44`，轻推近）→ 星系直径 ~1300px → **~1500px（占画面 ~78%）**，上下留 ~135px 边；`exposure .0022→.0027`（面积大 1.31×，补回亮度）。
**加长**：**4.0s → 6.0s**（120 → **180 帧** @30fps）；`t0=0.60` 仍无 gather 开头；`spin .82 / diff .06` 不变 → 总转角仍 ~20°，但时间拉长到 6s → 角速度再慢 1.5×（~3.3°/s）。
相机其余不变：`yaw −2→+2° · pitch −66→−64°`；twinkle .42、亮星三级、3D 厚度、银晕、球状星团、unsharp + 4 芒星芒照旧。
**渲染**：这次改 1 worker × 16 线程（实测比 3×5 还慢：1177s vs 700s/120f → 6.54s/帧）/ 调色+星芒 91.7s → 总 **1273s**。
**产物**：`out/ngc1300_200m_v5.mp4` **3.3 MB**（6.0s / 180f / 1080p）；`ngc1300_200m_preview.gif` 2.0MB；`f1/f2/f3.png` 重存（f2 取 55% ≈ 3.3s）。
前端：`ngc1300_particles` → `ngc1300_200m_v5.mp4`（标题加「· 6s」，`at` 3.0），poster 17:02 重抽，build 重建；preview 4173 正常（`/media/ngc1300_200m_v5.mp4` 200）。
文件：v4 (`ngc1300_200m_v4.mp4`) 保留；旧 v3 那支 `ngc1300_200m.mp4` 被本次直接覆盖后改名 v5（v3 不再留）；柔版 `ngc1300_200m_soft.mp4` 仍在。

---

## 银河系中心 · 静态粒子复刻（2026-12-20 17:40）：「用粒子模拟不用像素就弄静态的」

参考图：**PIA12348 — Great Observatories' Unique Views of the Milky Way**（NASA 大天文台 Hubble/Spitzer/Chandra 拍银河系中心；2896×1448）→ `work/astrophoto/PIA12348.jpg`
Credit: **NASA/JPL-Caltech/ESA/CXC/STScI**（个人作品保留署名，勿商用）

**思路同 200M 星粒版**：照片只作参考（色相 hue / 结构亮度 lv / 采样权重）；每粒是独立粒子（亮度 lognormal + 亮星三级 + jitter + size + 星色微抖）→ 不用「像素化」。

### `prep/gen_gc_particles.py` → `shots/gc/gc_200m.bin`（200,000,000 粒 / 3624 MB / 228s）
- 全幅加权采样 `w=0.06+Lv^1.05`（`Lv=(L−.045)/.90`、`C=((RGB−.03)/.90)^.95`）；jitter ±1.3px、双线性取色
- 每粒亮度 `b~lognormal(ln .20, σ .70)` + 亮星三级 **3% / 0.8% / 0.12%**（b 1.0–1.8 / 1.8–3.0 / 3.0–5.2，size 1.25–1.85 / 1.85–2.6 / 2.6–3.8）；`B=(lv^.90)·b·.85`；星色 12% 偏蓝 / 10% 偏暖
- 平面映射 `x=(px/W−.5)·1.80`（±0.90 world）、`y=(.5−py/H)·0.90`（±0.45）、**z 抖动 σ=0.0008**（≈1.4px；**坑**：初版 z σ=.02 → dist 2.2 透视把每粒按半径散射 ~14px → 全画面放射条纹/zoom-blur；改小后恢复清晰）
- 3D 上它是薄片（静态正视图无需景深）

### 渲染 + 后期
- `particle_render.exe --width 3200 --height 1600 --dist 2.2 --fov 24 --yaw 0 --pitch 0 --anim 0 --exposure 0.014 --bloom 0.06 --bloom-thresh 0.55 --ambient "0.001,0.0005,0.002" --threads 16 --mmap 1` → **5.7s**（单帧）→ `out/gc_particles_raw.ppm`（14.6MB）
- `prep/post_gc.py`：grade（lo .012 / div .86 / γ .95 / sat 1.45 / con 1.20）→ unsharp(σ1.6, .25) → **4 芒星芒 1400 个**（局部极大 0.42<lum<0.97，最小间距 26px，amp .2–.62，L 5–16px，hash 决定）→ 3s
- 产物：**`out/gc_particles.png` 3200×1600（7.7 MB）**、`gc_particles_1920.jpg`（960 高，0.65MB）、`gc_particles_crop.png`（1600×900 细节裁切）
- 未加入 web 模块（静态图，非 mp4）；需要的话可当 poster/静态卡挂进去

### 效果
紫/蓝/红气体云 + 金色纤维状尘埃带 + 密星场全部保留（从粒子密度/色相/亮度重建），叠加独立亮星与 4 芒星芒 → 星点闪烁感强；细节裁切能看到气体由粒子群组成、星点是独立亮点。

### 5 亿粒子版（2026-12-20 17:50）：「拿这个上5亿试试」

同一张 PIA12348 银河系中心参考、同一套采样公式（同 seed、同 chunk=20M → **前 2 亿粒与 200M 版逐粒一致**，后 3 亿是加密），**500,000,000 粒** + 输出提到 **4480×2240**。

**`prep/gen_gc_particles_500m.py`（流式写入，低内存）**
- 自由内存只有 6.8GB，装不下 9.5GB 数组 → 改**分块 seek 写 PTC1**：header(24B) + pos[12N] + col[3N] + size[4N]；chunk=20M（峰值内存 ~1.5GB）
- 500M → `shots/gc/gc_500m.bin` **9060 MB** / **562s**（200M 时 228s，线性）
- 其余公式与 200M 版相同：`w=0.06+Lv^1.05`、jitter±1.3、`b~lognormal(ln .20,.70)` + 三级亮星 3%/0.8%/0.12%、`B=lv^.90·b·.85`、星色抖动、z σ=.0008、x±.90/y±.45

**渲染 + 后期**
- `--width 4480 --height 2240 --dist 2.2 --fov 24 --yaw 0 --pitch 0 --anim 0 --exposure 0.012 --bloom .06/.55 --ambient "0.001,0.0005,0.002" --threads 16 --mmap 1` → **15–18s** 单帧（200M@3200×1600 是 5.7s）→ `out/gc_500m_raw.ppm` 28.7MB
- 曝光选 .012（200M 版 .014）：按 4480×2240 面积/密度算，200M final 平均亮度 .249 → 500M .012 后 ~.25
- `post_gc.py` 改成按分辨率自适应：`s=W/3200` → unsharp σ1.6s、dilate 11s、min_dist 26s、max_sites 1400s、L 5–11s → 本次 **glint 1960 个**（200M 时 1400）
- 产物：**`out/gc_particles_500m.png` 4480×2240（14.6 MB）**、`gc_particles_500m_1920.jpg`（0.7MB）、`gc_particles_500m_crop.png`（中心 1600×900 1:1 裁切）
- 对比图：`out/gc_200m_vs_500m_crop.png`（同 FOV 的 200M vs 500M 裁切，上 200M / 下 500M）→ 500M 明显更细：星点更多更锐、金色纤维与暗尘边缘更干净，气体噪点更细
- 旧 200M 版文件（`gc_particles.png` 等）保留；web 仍未加（静态图）

---

## 冲极限：10 亿粒子（1B）+ 这台机器的上限估算（2026-12-20 18:10）：「极限能到多少」

### 先修了渲染器的一个溢出
- `particle_render.cpp` 主循环是 `uint32_t i`，里面 `P[i*3]` / `C[i*3]` 是 **uint32 乘法** → i>1,431,655,765 就回绕（>14.3 亿粒读错位置）。改用 `(size_t)i * 3`（anim 的 `h01(i*3u+…)` 也一并转）；`g++ -O3 -std=c++17 -pthread` 重编（`D:\_tools\msys64\ucrt64\bin\g++.exe`）。
- 备份：`render/particle_render_v1.cpp.bak`、`particle_render_v1.exe.bak`；新 exe 对 500M 帧输出**字节级一致**（sha 2c888d19b444bbe5 相同）才替换。
- 类型上限仍在：PTC1 头 `n` 是 uint32 → **4,294,967,295 粒硬上限**；`for(uint32_t i…)` 循环本身到 4.29B 也没问题。

### 1B（10 亿）实测
- `gen_gc_particles_500m.py --particles 1000000000 --out shots/gc/gc_1b.bin`（同 seed/chunk → 前 5 亿与 500M 云逐粒一致）
  → **gc_1b.bin 18.12 GB / 1164s（19.4 min）**（约 1.16 s / 100 万粒）
- 渲染 `6400×3200`（6K）/ dist 2.2 / exposure .012 / bloom .06 / 16 线程 / mmap → **33.9s**（500M@4480×2240 是 15.8s；500M@6400×3200 是 19.2s）→ `gc_1b_raw.ppm` 58.6MB
- `post_gc.py`（s=2 → glint **2668 个**、unsharp σ3.2）→ **10.4s** → `out/gc_particles_1b.png` **6400×3200 / 29.4 MB** + `_1920.jpg` + `_crop.png`
- 对比：`out/gc_500m_vs_1b_crop.png`（同 FOV：上 500M / 下 1B）
- D 盘：用完剩 **54.3 GB**（总 326.6GB，已用 272.3）

### 极限估算（这台机器，静态图）
| 瓶颈 | 数字 |
|---|---|
| 格式硬上限 | PTC1 `n` uint32 → **4,294,967,295 粒 = 81.6 GB** 点云 |
| 磁盘 | 现在剩 54.3GB → 最多再 ~**28 亿粒**；清掉旧点云（galaxy_500m 8.85GB、gc_500m 8.85GB、galaxy_200m、gc_200m、ngc1300 等 ~30GB）后可用 ~85GB → 理论 ~**42 亿**（贴格式上限，但还要留 raw/PNG 空间 → 实际 ~40 亿）|
| 生成时间 | 1.16 s/百万粒 → 10 亿 19.4min / 20 亿 ~39min / 30 亿 ~58min / 40 亿 ~78min（流式 chunk=20M，内存恒定 ~1.5GB）|
| 渲染内存 | 每线程一整张全幅 float3 buffer：6400×3200@16t ≈ **3.9GB**（实测余 8.7GB）；7680×4320(8K)@16t ≈ 6.4GB → 8K 要降到 8 线程（~3.2GB）|
| 渲染时间 | 单帧 1B@6K = 33.9s（10 亿，16t）；2B 预计 ~65–90s；4B ~2.5–3min（主要 mmap 读盘 76GB/帧）|
| **实际甜点** | **10 亿已做**（19min gen + 34s render + 10s post）；**20 亿可行**（~39min gen + 36GB 盘 + ~1.5min render）；**30 亿** 要先清盘（~1h gen）；**40 亿** 是格式上限附近，要先清出 >80GB（D 盘总 326GB，需挪走很多旧素材），且值不值另说 |
| 动画（对比）| 500M@1080p 120 帧 v5 = 700s；1B 约 ×2 → 25min/条；再高不建议做动画，做静态 |

## 追赶原图：对齐 bug 修正 + 密度实验 + 「要多少才够」（2026-12-20 18:40）

用户：「要多少才可能赶上原图」

### 先发现并修了一个对齐 bug
- renderer 的 `--target-y` **默认是 −0.04** → `y = yw − ty = yw + .04` → 之前所有 GC 图整体**上移 0.04·sc 像素**：3200 版移 62px、4480 版 87px、6400 版 **137px**（6K 图底部出现 198px 黑边、顶部裁掉 76px）。
- 修：`--target-y 0` + **`--dist 2.2 → 2.1175`**（1.80 world 宽正好 100% 铺满画幅；原来 96.25% + 边距）→ 200M / 500M / 1B **全部重渲染**（200M 8.4MB / 500M 16.0MB / 1B 32.3MB），现在满幅且与原图逐像素对齐。
- 指标（缩到 2896×1448 与原图比、亮度线性对齐）：
  | | 密度(/源像素) | PSNR | r | r_hp(σ4) |
  |---|---|---|---|---|
  | 修前 1B | — | 20.7 | .66 | ~0 |
  | 修后 200M@3200 | 48 | 27.53 | .940 | .587 |
  | 修后 500M@4480 | 119 | 27.40 | .938 | .607 |
  | 修后 1B@6400 | 239 | 26.89 | .930 | .600 |
- PSF 上界（原图自己高斯模糊 vs 原图）：σ1.0→33.8dB、σ1.6→31.4、σ2.0→30.5、σ3.0→29.2 → 本实现 27–28dB 的差距是 **jitter ±1.3px + size（→3.8）+ 4 芒星芒 + 亮度方差** 造成的软化/噪点，不是分辨率和数量。

### 密度对照实验（`gen_gc_region_test.py` / `gen_gc_region_hq.py`）
1000×750 区域，1:1 映射到 2896×1448 像素网格（`--target-y 0`，dist 2.2）：
| 实验 | 密度 | 全幅等效 | PSNR | r | r_hp |
|---|---|---|---|---|---|
| region500（同 sparkle 参数） | 667/px | 2.8B | 27.46 | .942 | **.702** |
| regionHQ 200M（低方差：σb .70→.28、无亮星三级、jitter ±.6、size .5–1.0） | 267/px | 1.1B | 27.75 | .946 | **.761** |
图：`out/gc_density_compare_full.png`（ref/200M/500M/1B）、`out/gc_fidelity_compare.png`（ref/1B/region500/regionHQ）
云：`shots/gc/gc_region500.bin` 8.85GB、`gc_region_hq.bin` 3.54GB；D 盘剩 41.9GB。

### 「要多少才够」结论
- **只堆数量、不改参数：到不了原图。** 同 sparkle 参数下 r_hp 从 .60（239/px）→ .70（667/px）；要到 .85–.9 估 ~1500–2500/px → **60–100 亿粒** → 超格式上限 42.9 亿 & 盘不够（>110GB）→ 不可行。
- **低方差写实参数**：267/px 已 .76；到 .85+ 估 ~800–1200/px → **34–50 亿**（贴上限，需清盘 66–76GB，生成 1–1.5h）。
- **现实路线：混合双层** — 2–3B 低方差「气体+星点」底 + 1–2 亿高方差星芒层 → 预计 r_hp ~.85、PSNR ~30–31，观感接近原图；云 40–57GB、生成 40–60min、6K 渲染 1–2min。只求「看着像」：~2B 低方差 + 少量星芒已够（1.1B 等效区域已 r .95）。
- 再抠细节：jitter ±1.3→±.5、size 上限 3.8→1.2、少/关 glint、逐通道校色（r_col .90→.95+）→ PSF 上界到 ~33dB。
- 对照：区域 HQ 低方差版（267/px, 1.1B eq）已是四张对比里最接近原图的一张（r_hp .76 vs sparkle .60–.70）。

---

## 东方龙：即梦图 → 混元 3D → 2 亿粒子 → 盘旋飞（2026-12-21 00:05）

链路：即梦/豆包白模图（即梦龙_方图1536.png）→ 混元 3D（4K PNG 贴图）→ `3d龙.glb`（105.8MB）→ mesh 采样 2 亿粒子 → 环绕飞去。

### 1) GLB 解析 & 特征（`prep/mesh_to_dragon_particles.py`）
- `3d龙.glb`：119.9万顶点 / 199.8万三角面 / 3 张 4K 贴图（baseColor 灰白 + metallicRoughness + normal）→ 白模。
- 顶点按位置焊接（UV 缝）119.9万→99.9万；建图（边 = 欧氏距离）→ Dijkstra 从龙头出发 → `s`∈[0,1]（尾端=1）；
  `curv` = 法线拉普拉斯（尖刺/鬃/鳍/须/爪）；`tlum` = baseColor 贴图亮度（鳞片细节/AO）。
- 采样：三角面按面积 → 重心插值 P/N/UV/特征；**200,000,000 粒**（流式写 PTC1，183s，3.62GB）——比之前 20M 更细：尺寸 .42–.95（之前 .62–1.20），亮星 tier 1.0–1.5 / 1.5–2.2。
- 上色（启发式，按用户确认“颜色就这样”）：
  `GOLD=(1,.60,.16)` 鳞甲 · `CYAN=(.10,.72,1.0)` 高曲率+朝上背侧（爪/鳍/须/鬃/角尖）· `RED=(1,.18,.07)` 尾（s>.72 渐变）
  `shade=.36+.60·max(0,N·L)+.22·max(0,Nz)`（L 左上前光）烘进亮度；`tl` 贴图亮度；每粒 `b~lognormal(ln .55,σ.45)` + 亮星 1.2% / 0.15%。
- 静帧：dist 2.4 / fov 24 / 正面 / exposure **.0012** / bloom .10/.45 → grade（lo .018/div .80/γ .92/sat 1.55/con 1.18）→
  `out/dragon_particles_200m_still.png`（1920×1080）+ `_crop.png`（头部细节）。

### 2) 盘旋飞（`prep/build_dragon_orbit.py` + `prep/render_dragon_flight.py`）
- orbit 点云：绕体轴 roll **bank 16°**（侧倾）→ 绕 Y 预转 **α=−90°**（龙首朝飞行方向）→ 中心平移 (**R=0.7**,0,0)；
  追加 **4M 尾迹星尘**（轨迹后方 δ .03–1.15 rad 的弧线：金→红渐变、18% 青蓝星屑、外漂+起伏、渐暗）→ `dragon_orbit_204m.bin` 3.70GB（204M，23s）。
- 渲染：renderer `--spin 6.283185`（2π 绕 Y 轴公转一周）+ `--spin-diff 0` + **`--anim 0 --t t`**（关键：不能用 `--anim 1`，否则默认 gather/scatter 会把点云变回尘云；spin 在 anim 判断之外，`--anim 0` 时用 `--t` 仍生效）
  相机 `pitch −20°, dist 4.0, fov 24, target-y 0`；**逐帧曝光补偿** `sc=F/(4.0+0.7·sinθ)`、`ex=0.0012·(sc/1058.6)²·0.95`（远近亮度一致）；bloom .10/.45 → grade 同静帧。
- **180 帧 / 6.0s / 30fps / 1920×1080**，渲染+调色 580s → `out/dragon_flight.mp4` **4.36 MB** + `_preview.gif`（15fps 480）+ `f1/f2/f3.png` + 联系表 `dragon_flight_sheet.png`。
- 观感：金身红尾青须的 2 亿粒龙绕圈飞（约 6s 一圈），带 4M 火星/青蓝星屑尾迹；t≈0.75 从正面偏侧掠过最大最帅；t≈0.5 正对镜头（前视透视压缩，略“竖”）；可无缝循环。
- 局限：纯环飞（无上下起伏/俯冲），亮相位仅 1 个角度；若要更电影感可做 3/4 俯拍椭圆轨迹/加镜头跟随。

### 文件
```
work/dragon/  mesh_data.npz feat3.npz tex_0..2.png
shots/dragon/ dragon_200m.bin(3.62GB) dragon_orbit_204m.bin(3.70GB) dragon_20m.bin(旧)
prep/mesh_to_dragon_particles.py  prep/build_dragon_orbit.py  prep/render_dragon_flight.py
out/dragon_particles_200m_still.png(+crop)  dragon_particles_still.png(旧20M)
out/dragon_flight.mp4  dragon_flight_preview.gif  dragon_flight_f1/f2/f3.png  dragon_flight_sheet.png
```

### 龙 v2：发光眼睛 + 全身游动（2026-12-21 00:35）

用户反馈：「眼睛这些看不到；飞不是这样飞的——整个身体都在动，不是固定的」

**1) 眼睛**
- 定位：眼在居中坐标 ≈ (-0.4155, 0.169, 0.0695)（对照原图眼位反推 + 高曲率点，σ=.0145 高斯区，w>.7 约 2.5k 顶点）
- 采样时按 `eye = clip(weye*1.6)` 插值：颜色混 `EYECOL=(0.72,0.97,1.0)` 青白发光、亮度 ×(1+2.2·eye)、size ×(1+0.45·eye)
- 4K 静帧 `dragon_particles_200m_4k.png`（3840×2160，5.4s）+ `_4k_crop.png` 能看清：青白亮眼 + 鳞甲/鬃须细节；1080p still 已同步更新

**2) 全身游动（renderer 新增 swim 波）**
- `particle_render.cpp` 新增：`--sfile <u8 每粒 s>`（沿体轴 0=头 → 1=尾；0=尾迹不动）+ `--swim-amp/-k/-cycles/-whip/-zf/-phase` + `--bob-amp/-cycles/-phase`
  - 在 spin 之前：`w=pow(s,whip)`；`ph=2π(k·s − cycles·t + phase)`；`x += amp·w·sin(ph)`（横向）；`yw += amp·zf·w·sin(ph−π/2)`（竖向）→ 沿身体行进的波：头细尾粗（whip 1.2），像蛇/龙游动摆尾
  - `--bob-amp`：整条龙上下起伏
  - 重编 `particle_render_swim.exe` → 替换；备份 `particle_render_v2_swim.cpp.bak`、`particle_render_v2.exe.bak`
- 采样器现在同时写 `dragon_200m_s.u8`（191MB）；`build_dragon_orbit.py` 读出 N + 写 `dragon_orbit_204m_s.u8`（195MB，base s + 尾迹 0）
- 本版参数：`--swim-amp 0.16 --swim-k 1.15 --swim-cycles 2.0 --swim-whip 1.2 --swim-zf 0.7 --bob-amp 0.05 --bob-cycles 1.0`；相机 dist 3.8（原 4.0，稍大）
- 结果：180 帧 765s → **`out/dragon_flight_v2.mp4` 5.41MB** + `_v2_preview.gif` + `_v2_f1/f2/f3.png` + `_v2_sheet.png`（联系表可见身体 S 形在各帧明显变化：f30/f75/f120/f150 体态不同）
- 说明：ffmpeg 写旧 `dragon_flight.mp4` 被浏览器占用 → v2 用新文件名；旧文件保留作 v1 对比。

### 龙 v3：不是绕圈 —— 位移飞行 + 沿脊椎行波 + 星空（2026-12-21 00:58）

用户反馈（附蓝色电龙飞过星空参考图）：「这样动不是一直转圈，要做位移，身体沿脊椎波动」

**做法**
- 点云 `prep/build_dragon_flight.py`：把 200M 龙绕 Y 转 π → **头朝 +x（前进方向）**；4M 尾迹沿 **−x** 拖出 0.03–1.15 的尘带（金→红 + 18% 青蓝星屑）→ `shots/dragon/dragon_flight_204m.bin` + `_s.u8`（s 帧由 base 继承：0=头→1=尾，尾迹=0）。**不再用 orbit/spin**。
- renderer 再加「飞行路径」（`--path 1` 及 `--path-x/-y0/-yamp/-ycyc/-yphase/-z0/-zamp/-zcyc/-zphase/-path-att`）：
  `xoff = pathX·(t−.5)`（水平位移）；`yoff = y0 + yamp·sin(2π·ycyc·t + φy)`（上下起伏）；`zoff = z0 + zamp·sin(2π·zcyc·t + φz)`（前近后远 → 变大）
  并让身体**朝路径切线**俯仰/偏航（`path-att .85`）：爬升抬头、俯冲低头 → 有“飞”的姿态
- 行波沿用 `--swim-*`（改成横向 z，因为体轴现在是 x）：`amp .13 · k 1.35 · cycles 2.2 · whip 1.15 · zf .75` → 沿脊椎从头传到尾，尾摆最大
- 本版参数：`pathX 1.2 · y0 −.02 · yamp .17 · ycyc .95 · z0 −.10 · zamp .45 · zcyc .5 · zphase −.25 · att .85`；相机 front `dist 3.4, pitch −2, fov 24`；逐帧曝光 `ex=0.0012·(sc/1058.6)²·.95`（`sc=F/(3.4−zoff)`）
- 后期：grade 后叠**静态星空**（1600 颗，蓝白/暖白/粉，高斯星点，屏幕混合）→ 山在动、星不动，位移感更强
- 输出：180 帧 / 6.0s / 30fps → **`out/dragon_flight_v3.mp4` 6.06MB** + `_v3_preview.gif` + `_v3_f1/f2/f3.png` + `_v3_sheet.png`
- 观感：龙从左侧飞入 → 起伏波浪前进（t≈2.4–3.2 俯冲、之后抬头爬升）→ 掠近变大 → 从右侧飞出；全程身体 S 形游动 + 发光青眼 + 尾迹星尘
- 备份：`render/particle_render_v3_swim.cpp.bak`、`particle_render_v3.exe.bak`；现 exe = path 版（含 swim/bob/path/sfile）

### 龙 v4：500 万粒版（2026-12-21 01:10）

用户：「粒子太多了，像看得到轮廓那种就行了，500w 试试」

- 重采样 **5,000,000 粒**：`prep/mesh_to_dragon_particles.py --particles 5000000 --out shots/dragon/dragon_5m.bin`（6s，90.6MB，s 文件 4.8MB；同配色/眼睛/尺寸 .42–.95/亮星 tiers）
- 飞行点云：`build_dragon_flight.py --src dragon_5m.bin --dst dragon_5m_flight.bin --trail 120000` → 5.12M（5M 龙 + 0.12M 尾迹；尾迹按 2% 比例缩，之前 4M/200M）
- 渲染 `prep/render_dragon_flight_v4.py`（v3 同参数：位移路径 + 行波 + 灯光 + 星空）；**曝光 ×40**：`ex=0.0012·40·(sc/1058.6)²·.95` → ~.018–.028
- 180 帧 104s → **`out/dragon_flight_v4.mp4` 9.11MB**（比 200M 版 6.06MB 大，颗粒噪点码率高）+ gif + f1/f2/f3 + sheet
- 对比图 `dragon_flight_v4_vs_v3_crop.png`（200M vs 5M 头部 1:1）：5M 颗粒感明显、边缘/眼睛/鬃须轮廓仍清楚，体积 1/40
- 文件：`shots/dragon/dragon_5m.bin`、`dragon_5m_flight.bin`(+s)、`out/dragon_flight_v4*`

### 龙 v5：自动绑骨架模块 auto_rig + 骨骼蒙皮动画（2026-12-21 01:35）

用户：「加个自动绑骨架的模块」

**新模块 `prep/auto_rig.py`（numpy/scipy，纯自动，无手工标注）**
- 输入 mesh P/I + 每顶点测地参数 s（0=头→1=尾）
- **脊椎**：头部种子→尾尖 Dijkstra 前驱回溯测地路径 → 按弧长取 **25 关节**；每关节 = 路径邻域内 s 相近顶点的去离群质心（迭代修剪 72%）→ 平滑 3 次 → 脊柱中心线
- **腿**：顶点到脊柱距离 ds > .155 → 体素连通聚类（.03）→ 过滤：在脊椎下方、n≥6000、dsmax>.2、s∈[.08,.80]；合并的左右腿按 z 拆分后再体素聚类 → 自动挑出 **4 条腿**，每条在簇内测地最短路取 **4 关节（3 骨）** 挂到最近脊椎关节
- **蒙皮**：脊柱 tent 双骨权重（按 s）；腿簇内沿骨链 tent（根部 smoothstep 与脊柱混合）；top-4 归一化；s-guard 防止簇里混入的远段顶点被绑腿
- 输出 `work/dragon/rig.npz`（joints 41×3, parent, widx/wwt top4, nspine=25, nleg=4, nl=4, limb_joint_idx, s, ds, ctr）+ `rig.json` + 骨架叠加预览 `out/dragon_rig_skeleton.png`（青色=脊柱 25 关节；琥珀=4 腿×4 关节）
- CLI：`python prep/auto_rig.py`；可 `from auto_rig import auto_rig`

**重要修正：s 重新锚定到头部**
- 旧 s 的种子其实落在**前爪**（当年用 x<−.40 的质心定位头部，把左前爪也算进去了）→ 旧 s=0 在爪、头在 .2
- 新 `work/dragon/feat4.npz`：种子 = 眼周最前点（吻端，居中 (-.481,.152,.059)）→ 新 s：眼区 .07、尾焰 .996；旧 .72 阈值对应新 .751 → 采样器 `wr=(s−.751)/.214` 保持红尾范围一致；NaN s 用最近邻补齐
- 5M 点云已用新 s 重采（`shots/dragon/dragon_5m.bin` → `dragon_5m_flight.bin`）

**骨骼驱动动画 `prep/rig_dragon_flight.py`（v5）**
- 每帧：脊椎骨链 FK —— 累积角 `A_i = AMP·s_i^1.1·sin(2π(1.35 s_i − 2.2 t))`（绕 Z 面内），`B_i = AMPZ·s_i^1.1·sin(…+π/2)`（绕 Y 侧向）；局部 `Q_i = Ry(ΔB_i)·Rz(ΔA_i)`；`Rg_i=Rg_p·Q_i`, `X_i=X_p+Rg_p·d_i`；腿骨 Q=I 跟随脊柱；根节点轻微 bob .02
- 线性混合蒙皮：每粒 top-4 权重（KD-tree 最近顶点取权重；尾迹 12 万粒直接绑尾尖骨）→ `Σ w_k (Rg_k(p−J_k)+X_k)` → 临时 PTC1 → `particle_render_path.exe --path …`（位移飞行/切线俯仰同 v4）→ grade + 星空
- 参数：AMP .55 / AMPZ .42 / K 1.35 / CYC 2.2 / WHIP 1.1；5.12M 粒；180 帧 **407s**（2.26s/帧）→ **`out/dragon_flight_v5.mp4` 9.23MB** + gif + f1/f2/f3 + sheet
- 说明：腿骨已自动绑好但本版未单独摆动（跟随脊柱）；后续可加腿摆动/更多姿态（bone FK 已具备）

### 龙 v6：迎面游来（转头看镜头 + 沿脊椎游动 + 靠近）2026-12-21 02:35

用户发来参考帧（青绿龙正面迎镜头、身体 S 形在身后翻腾）：「像这样动」

**思路**：不再横着飞过画面，而是「回头看向镜头 + 游过来」
- 沿用 auto_rig 的 25 关节脊柱骨链 FK + 5.12M 粒子 LBS 蒙皮（同 v5）
- **新增：头/颈 yaw**（绕 Y 累积角）`Hc(s) = hyaw(t)·g(s)`，`g=0.5(1+cos(π·s/HEAD_END))`（s<0.30 头颈段，余弦衰减到 0）；`hyaw = −(64° + 9°·sin(2π(0.85t+0.25)))`
  → 头从侧面（−x）转到 3/4 正脸朝镜头（+z），并左右轻摆；身体（s≥0.3）保持侧视 S 形
  `Q_i = Ry(ΔB_i + ΔH_i)·Rz(ΔA_i)`，与脊椎行波（AMP .50 / AMPZ .36 / K 1.30 / CYC 2.0 / WHIP 1.1）叠加
- **位移**：整体由远及近 `tz −0.45→+0.22`（镜头 dist 3.2, pitch −4），叠加左右游移 `tx ±.12`、上下 `ty ±.09`；逐帧曝光按 `sc=F/(3.2−tz)` 补偿
- 头转向镜头后头部更靠前 → 透视下脸更大；结尾 t≈1 龙头占满画面（hero pose）
- 输出：`prep/rig_dragon_approach.py`（v6）→ 180 帧 404s → **`out/dragon_flight_v6.mp4` 8.65MB** + gif + f1/f2/f3 + sheet
- 试过但放弃：把整条龙 3D 骨架扭成“头朝镜头、身在身后”的目标曲线（FK 蒙皮拧麻花/成球）；最终用「身体保持 S 侧视 + 头颈转头」更稳更像参考

### 龙项目模块化重构：`dragon/` 包 + 可选动作模块（公式 / AI）2026-12-21 02:30

用户：「公式和 AI 动作做成模块可选，把整个项目改成模块化设计」

**新包 `dragon/`（`python -m dragon`）** —— 详见 `dragon/README.md`
- `assets.py` 路径 · `rig_auto.py` 自动绑骨架（原 auto_rig）· `palettes.py` 配色注册表（`gold` / `teal`）· `sampling.py` 采样（可选 palette 与粒子数）· `clouds.py` 飞行帧点云+尾迹（颜色跟 palette）· `kinematics.py` 骨架 FK+LBS · `actions.py` 动作注册表 · `post.py` grade+星空 · `render.py` 渲染循环/曝光/成片 · `cli.py` 命令行
- **动作模块可选**（`python -m dragon list`）：
  · 公式：`flyby`（v5 位移横飞）、`approach`（v6 迎面游来）
  · AI：`ai_swoop`（俯冲→横掠→翻身抬头→转头看镜头）、`ai_serpentine`（蛇形蜿蜒）——来自 `dragon/actions/*.json` 关键帧轨道（root/gyaw/gpitch/groll/wave_amp/wave_ampz/wave_cycles/head_yaw…，smoothstep 插值），**丢一个 JSON 就多一个动作**
- 统一「参数化姿态 `prm`」契约（`kinematics.PARAM_DEFAULTS`）：wave_* / head_yaw / root_* / gyaw·gpitch·groll；公式动作就是算 prm 的函数；AI 动作就是关键帧 → prm
- **配色模块**：新增 `teal`（青绿龙/电光青/深青尾，参考图配色；尾迹也跟 palette 变色）；`sample --palette teal` → `dragon_5m_teal.bin` → `cloud --palette teal` → `run --cloud …` 可出整片
- **验证**：4 个动作 6 帧联系表 `out/dragon_actions_overview.png`；AI 动作整片 **`out/dragon_ai_swoop.mp4` 8.36MB（180f/6s/5M，416s）**；青绿配色测试帧 `out/dragon_teal_palette_preview.png`
- 旧 `prep/*` 脚本保留为 legacy（与 dragon 包同源逻辑）

**CLI**
```
python -m dragon list
python -m dragon run --action approach --out out/dragon_flight_v6
python -m dragon run --action flyby
python -m dragon run --action ai_swoop
python -m dragon sample --particles 5000000 --palette teal --out shots/dragon/dragon_5m_teal.bin
python -m dragon cloud --src shots/dragon/dragon_5m_teal.bin --trail 120000 --palette teal
python -m dragon rig
```

### 龙：以 AI 动作为主（ai_hero）2026-12-21 02:50

用户：「感觉用 AI 动作要好一点」

- CLI：`--action` 默认 = `ai_swoop`（`python -m dragon run` 不带参数即出 AI 动作片）；`list` 中 AI 动作排最前；公式动作保留作基线
- 新增主打 AI 动作 **`ai_hero`**（`dragon/actions/ai_hero.json`）：远处游来 → 俯冲摆尾 → 贴镜横掠翻身 → 抬头拉起 → 正脸凝视收尾
  关键帧：root xyz（−0.5→0.28→0.10 / 0.26→−0.22→0.10 / −0.80→0.26）、gyaw −30→6→−12、gpitch 18→−18→14→8、groll −14→20→−6→−8、wave_amp .34→.62→.44、wave_cycles 1.6→2.4、head_yaw −6→−74
- 成片：**`out/dragon_ai_hero.mp4`**（5M 粒 / 6s / 180f / 1080p30）+ gif + f1/f2/f3 + sheet；另保留 `out/dragon_ai_swoop.mp4`
- 4 动作对比图 `out/dragon_actions_overview.png` 稍后可重生成（含 ai_hero 也行）

### 龙：白蓝配色 + 星粒质感 + 200 万粒（2026-12-21 03:10）

用户：「龙的粒子数，看得清楚轮廓远看又像星星粒子」「颜色也不要金色用白蓝色」

- **新配色 `whiteblue`**（白蓝·冰龙）：base (0.52,.73,1.0) 冰白蓝 · accent (.13,.40,1.0) 电光蓝 · tail (.28,.52,1.0) 深蓝 · eye (.92,.99,1.0) 亮白；尾迹跟 palette 自动变白蓝星尘
- **粒子质感预设 `--look`**（sampling.py LOOKS）：`solid` / `star` / `star2`（粒径更小、亮星更多、曝光增益自配）
  选 `star`：粒径 .24–.62（原 .42–.95），亮星 3.0% / 0.45%（原 1.2%/.15%），gain 1.35
- **粒子数降到 200 万**（+6 万尾迹）：5M/3M/2M 对比 `out/dragon_whiteblue_compare_5m_3m_2m.png` → 2M 远看明显是星粒、近看轮廓/鳞甲/须爪仍清楚
- **`ai_hero` 起点拉远**：root_z 0→ −3.0（原 −0.8）→ 开场远处一团蓝白星粒小龙，俯冲掠近后变成清晰白蓝巨龙（「远看星星粒子、近看轮廓清楚」）
- 成片：**`out/dragon_ai_hero_wb.mp4`**（5M→2M 粒 / 6s / 180f / 1080p30）+ gif + f1/f2/f3 + sheet
- 相关资产：`shots/dragon/dragon_2m_wb_star.bin`(+_s) · `dragon_2m_wb_star_flight.bin`（也生成了 3m/5m wb star 对比云）
- 文件：`dragon/palettes.py`（+whiteblue）· `dragon/sampling.py`（+LOOKS/--look）· `dragon/render.py`（读 exposure_gain）· `dragon/clouds.py`（继承 gain）· `dragon/actions/ai_hero.json`（远起点）

### 龙：电影感动作 `ai_cinematic`（2026-12-21 03:30）

用户：「动作还是太僵硬了，参考一下那些电影的动作」

**新 AI 动作 `ai_cinematic`（7.0s / 210 帧 / 2M 白蓝星粒）**，按电影龙动作的动画原则重排：
- 节奏：**蓄势（抬头+身体卷紧）→ 加速俯冲下潜 → 翻身拉起 / 过冲 → 贴镜回旋甩尾 → 慢下来凝视收尾（settle）**
- 关键帧不再等速：`wave_amp .40→.55→.70→.55→.60→.66→.48→.44`、`wave_k 1.50→1.25→1.35→1.30`、`wave_cycles 1.5→2.6→2.0`、`wave_phase 0→.80`（波相位滞后）、`wave_whip 1.25→1.05→1.18`（先卷紧后舒展）；头 yaw 比身体晚半拍；`gpitch 20→−22→16→6`、`groll −18→24→−4→−8`、`root_*` 大弧线
- **新增 secondary motion（kinematics.py）**：
  · `head_pitch` 头/颈点头（蓄势抬头 / 俯冲低头）
  · `leg_swing / leg_lift / leg_cycles` 四腿绕 Z 划动、绕 X 侧抬（对角成对）——之前腿是死的
  · `flutter / flutter_cycles` 鬃须/鳍/尾焰（accent 色）逐粒随机相位微颤
- **相机运动**：`camera_tracks`（新增）逐帧插值：`dist 3.95→3.0` 推近、`pitch −9→−2`、`yaw 7→−5` 轻微环绕；曝光按当时 dist 补偿
- 成片：**`out/dragon_ai_cinematic_wb.mp4`**（210f / 7.0s / 30fps / 1080p / 2M 白蓝星粒）＋ gif + f1/f2/f3 + sheet
- 改动：`dragon/kinematics.py`（head_pitch/legs/flutter）· `dragon/actions.py`（camera_tracks/camera_at）· `dragon/render.py`（逐帧相机）· 新 `dragon/actions/ai_cinematic.json`

### 龙：哪吒冰龙 `ai_nezha`（2026-12-21 02:35）

用户：「哪吒那个」→ 按《哪吒》敖丙白龙/冰龙的动作印象做 AI 动作 `ai_nezha`（6.5s / 195 帧 / 2M 白蓝星粒）
参考要点（公开资料）：敖丙真龙「携雷霆万钧之势俯冲而下」「冰龙蜿蜒盘旋、周身寒气四溢，每一次甩尾…排山倒海」「头带动身体」。
- **节拍**：云端蜿蜒盘旋（蓄势、身体卷紧 wave_k 1.55 / groll −24°）→ **俯冲而下**（gpitch → −26°、root_y .34→−.20、root_z −2.6→−.6）→ **贴镜甩尾**（groll 28°、wave_cycles 2.8、wave_amp .72）→ **翻身腾空**（gpitch −26→+16、groll → −8、root_y → +.26）→ **低机位昂首凝视**（相机 pitch −7°→+9° 仰拍、head_pitch +10° 抬头、head_yaw −74°）
- **白蓝冰晶感**：`whiteblue` 配色 + `star` 星粒 + 2M；尾迹从 60k 加到 **140k**（蓝白冰晶星尘更足）→ 重建 `dragon_2m_wb_star_flight.bin`
- 复用电影感 secondary：腿划动（leg_swing 14–26°）、点头、鬃须/尾焰微颤、波相位/波数/波鞭节奏变化；`camera_tracks`（dist 4.25→2.95 推近、yaw 8→−6、pitch −7→+9 仰拍）
- 成片：**`out/dragon_ai_nezha_wb.mp4`**（8.8MB 级）+ gif + f1/f2/f3 + sheet
- 参考：[哪吒2 敖丙冰龙相关讨论（虎扑）](https://ngabbs.com/read.php?tid=46650500&_fp=25&rand=90#1)、[敖丙龙形态/头带身（知乎）](https://www.zhihu.com/question/11905788773/answer/98178935124?utm_medium=openapi_platform&utm_source=e10c3ad29e50)、[《哪吒2》粒子/冰霜特效（四川科技报）](http://kjb.sckjw.com.cn/938c805929084fad9ae789b8b690386c#1)

### 龙：五套动作模块（化龙升腾 / 空中游动 / 盘曲蓄力 / 俯冲攻击 / 锁链挣扎）2026-12-21 03:30

按用户给的 5 条动作设计逐条实现为 AI 动作（`dragon/actions/ai_*.json`，全部白蓝 2M 星粒 + 140k 冰晶尾迹；可 `--action` 任选）：

| 动作 | 实现要点 |
|---|---|
| **`ai_transform` 化龙升腾**（6s） | 蜷缩→伸展：`curl 230°→0`（+curl_y 140°→0）；**头先抬** `head_pitch 18→26→10→4`、early `gpitch 8→22`；**尾最后甩** `wave_whip .80→1.35→1.55→1.15` + `wave_phase 0→1.10`；**螺旋上升** root 走椭圆轨迹（x/z sin-cos 9 关键帧）+ `gyaw −20→215°` 边升边转；`secondary_lag .55`（鬃须慢 2–3 帧） |
| **`ai_swim` 空中游动**（6s） | **S 波沿脊椎**（wave_k 1.15、wave_whip 1.08、相位 0→.35）；`wave_cycles 2.0`（≈ freq 2.0 rad/s）；`wave_amp .25–.29`、`ampz .19–.21`；身修长；头微扬 `head_pitch +7°`、尾略垂 `curl −16°`、前倾 `gpitch +5°`；腿划水/鬃须微颤/lag .45 |
| **`ai_coil` 盘曲防御/蓄力**（4s） | 新增 `curl`：**curl 520–580° + curl_y 100°** 盘成 ~1.5–2 圈、头居中 `head_yaw −55°`；**摆幅降到 .10**；**尾高频轻颤** `wave_cycles 5.0`、`wave_whip 2.3`（只有尾梢动）、`flutter_cycles 9`；缓慢自转 `gyaw 0→50°`；相机俯视 `pitch −19→−11` |
| **`ai_dive` 俯冲/攻击**（3.5s） | **身体拉直** `wave_amp .10→.02`、`wave_ampz →.02`；**头下压** `head_pitch −16°` + `gpitch 6→−38°`、尾上翘 → 斜线冲刺；**鬃须拉直** `flutter→.001`、`secondary_lag .30`；root 加速下潜（z −1.9→+.24、y .40→−.16）；相机推近 4.4→2.95 |
| **`ai_struggle` 被锁链缠绕**（5s） | `"ease":"linear"` + 抖动关键帧：**断续顿挫**；`head_yaw` 不规则大甩 `−60→45→−35→65→−70→20→−50→60→…`（每 0.3–0.5s 变向、幅度不一）；`curl 120↔200` 交替拧紧/挣脱；wave 幅度 0.10↔0.60 断续；腿乱蹬、`flutter .016`、镜头轻抖 |

**新增能力（kinematics/actions/render）**
- `curl` / `curl_y`（度）：沿体轴静态累积弯曲 → 盘曲/卷身（360°×N = 盘 N 圈）
- `ease: "linear"`：AI/公式动作可选线性插值（顿挫/抖动）
- `secondary_lag`（0–0.7）：accent 粒子（鬃须/鳍/尾焰）跟随上一帧 → **比身体慢 2–3 帧**的滞后拖尾（render.py）
- 全部动作仍是 `python -m dragon run --action <name>` 可独立出片；成片在 `out/dragon_ai_*.mp4`

### 龙：流畅性修复 —— 关键帧插值 smoothstep → C1 样条（Catmull-Rom / Hermite）2026-12-21 04:00

用户：「还是不流畅动作完全不对」

**诊断**（数值）：旧 `_interp` 用段内 smoothstep → **每个关键帧处速度都归零**（8–14 个 key = 8–14 次“刹车再起步”），表现为一顿一顿、速度脉动；例如 ai_swim head speed 在 t≈0.5 掉到 0.0004（均值 0.0101，25× 凹陷），ai_cinematic head accel 峰值 .0137/帧²。

**修复**
- `dragon/actions.py::_interp` 新增默认 `mode="spline"`：非均匀 **Catmull-Rom / 三次 Hermite**（切线用相邻节点差商）→ C1 连续、过节点不减速；`camera_tracks` 也走 spline；`ease:"linear"` 保留给挣扎动作
- 复测（120 采样）：`ai_swim` head speed min .0004 → **.0084**（均值 .0100，几乎匀速）；accel mean .0006→.0002；`ai_hero` accel max .0061→.0029；`ai_cinematic` accel mean .0063→.0027；`ai_nezha` .0060→.0030
- `ai_swim` 同时提速/加推进感：root_x −.60→+.55、z −.75→+.10、wave_amp .28–.33、cycles 2.0–2.2，相机 3.95→3.15 推近
- **全部 5 套动作重渲**（spline 版）：`out/dragon_ai_swim.mp4`（180f）、`dragon_ai_transform.mp4`（180f）、`dragon_ai_coil.mp4`（120f）、`dragon_ai_dive.mp4`（105f）、`dragon_ai_struggle.mp4`（150f，仍 linear → 刻意顿挫）
- 说明：动作“不对”除了插值，还可能是幅度/速度/构图取舍——可调项都在 JSON 里（amp / cycles / root 轨迹 / camera_tracks），可按编号继续调整

### Blender 打开 / 整理 / 绑骨 3d龙.glb（2026-12-21 14:00）

用户：「用 Blender 打开 3d龙.glb 看/改模型」→ 已用本地 Blender 4.2.9 LTS 导入、整理、加骨架、布光渲染，并在桌面 GUI 打开。

**看到什么**（Blender 导入）：`Mesh_0` 1,199,268 verts / 1,998,434 tris；dims 1.159×0.482×0.735 m（Z up，−Y 正脸）；3 张 4096² PNG（白模基色/金属粗糙/normal）已打包；无 armature/相机/灯；对象原名叫 Mesh_0。

**改了什么**
- 改名 `Dragon` / `DragonMesh` / `Dragon_Clay`，全 shade smooth；4 灯摄影棚 + 55mm 相机 + 深空背景 + AgX
- **把 numpy auto_rig 搬到 Blender**：41 根骨骼 `j00..j40`（25 脊椎 + 4 腿×4），bone head = 关节 LBS 轴心，父子按 rig；1,199,268 顶点写入 Vertex Groups（top-4，KD 精确映射 0 误差）；Armature modifier；把 `ai_swim t=0.30` 姿态应用到 pose bones 验证（vs numpy LBS 误差 ~1e-4）；导出带蒙皮 `dragon_rigged.glb`（128.8MB）
- 产出：`work/blender/dragon_rigged.blend`（123MB，贴图打包，已桌面打开）+ `dragon_rigged.glb`；渲染 `out/blender/`：front34 / right34 / back34 / top / head / pose_swim_t030（1920×1080，Cycles）
- 细节见 `work/blender/README.md`

**顺带抓到一个真 bug**：Blender 全网格检查发现 `leg_swing` 单独摆腿会把腿/身权重接缝撕开（~5.6 万顶点拉出 0.2m 长条；粒子版本表现为腿根"飞粒/拖丝"——也是之前"不流畅/动作不对"的一部分）。已从所有 AI 动作去掉 `leg_swing/leg_lift`（腿骨跟随脊柱 → 连续），5 条动作片重渲中；要真摆腿需重做腿权重（整条腿按腿链权重、根部 smoothstep）。

**（可选）Blender 路径**：`D:\deepseek文件区\manju\_tools\blender\blender-4.2.9-windows-x64\blender.exe`（便携版，不在 PATH；只影响龙的离线预处理，不影响本项目运行）

> 注：2026-12-21 的 UniMate 文字→骨骼驱动尝试已弃用并清理（仅 2s、动作弱，用户否）。代码/环境/输出已删除。

### 鲸鱼娘（Hunyuan3D）本地绑骨 + 试动作（2026-12-21 19:40）

用户从混元3D Studio 下载高/低模 GLB（whale_high_1825.glb 1M 带4K贴图 / whale_low_1834.glb 25k 无贴图），拿回本地试：
- Blender 自动权重因 AI 碎片拓扑（1867 壳）失败 → 自研程序化语义权重：高模贴图采样→颜色分类 tail/hair/arm/body，24 骨骼（含 tail1..5 尾骨）+ 距离/链式权重，0 零权重；修了发卷/荷叶边误判成手臂的刀片bug
- 产出 work/whale/whale_maid_rigged.blend（低模+骨+权重）、whale_maid_rigged_wave.blend（72f 关键帧）
- 渲染 out/whale/：高模贴图 hero/closeup/back34；低模白模 rest/wave/lean + whale_maid_rig_wave.mp4（3s 挥手+摇摆+甩尾）
- 说明：动作是本地程序化关键帧，不是文生；要文字生成动作仍需混元 hy-3d-motion API 或其它动作源重定向
- 详见 work/whale/README.md

## 2026-12-23 新鲸鱼娘 GLB → 粒子模型
- 用户给 C:\Users\ASUS\Downloads\20261223172103_7ee96f1c.glb（29,254 顶点 / 24,156 三角 / 4096² 基础色贴图 / 无骨骼）。
- work\whale_new\build_new_whale_particles.py：按三角面面积采 30M 粒 → 贴图色 + 法线光照烘焙 → PTC1（570 MB）；另出 front-cull 版（只采朝向镜头的面）。
- work\whale_new\render_new_whale.py：1080² hero + 72 帧 360° 转台（30fps 2.4s）+ 四视图；曝光 0.0015、后期调色 gain1.25/γ1.05/sat1.55/con1.25。
- 产物在 out\whale_new\：new_whale_particles_hero.png / new_whale_turntable.mp4/.gif / new_whale_particles_views4.png / glb 预览 2 张。详见 work\whale_new\README.md。
- 观感：蓝白全息幽灵感；贴图有噪点/脸部圆环伪影；无骨骼，不能直接街舞。

---

## AI 鲸鱼 → 粒子化镜头 whale_particle（2026-12-26 深夜）✅

用户拿着 AI 生成的「发光的蓝色鲸鱼在星海中缓缓游」说「这个用粒子试试」→ 用 AI 视频首帧 `out/ai_ai1226165128ead_first.png` 做了一条整幅粒子化的镜头。

- **生成器**：`prep/gen_whale_particles.py`（新）—— 整幅画面按 `0.22 + lum^0.7` 采样（暗部的星云 / 星点 / 金色粒子带都保留，不再靠后加尘埃）；颜色反推同款 `b = -ln(1 - rgb^2.2) / (cnt × exposure)`，exposure 0.25；提饱和 ×1.22；亮闪点 0.4%（每簇 5 粒）、柔光晕 0.8%、冷/暖星尘 0.6%、bokeh 140
  - `python prep/gen_whale_particles.py --image out/ai_ai1226165128ead_first.png --particles 16000000 --out shots/whale_particle/whale_16m.bin --exposure 0.25 --sparkle 0.004 --glow 0.008 --saturation 1.22`
  - 产出 `shots/whale_particle/whale_16m.bin`（289.9 MB / 1600 万粒：主体 14.34M + 闪点 64k + 光晕 128k + 星尘 96k + bokeh 140），生成 7.5s
- **清单**：`shots/manifest.json` 新 shot `whale_particle`（120 帧 / 4.0s）：
  `--dist 3.7 --fov 24 --yaw 0 --pitch 0 --yaw1 2.6 --pitch1 -0.7 --dist1 3.55 --anim 1 --scatter 1.08 --twinkle 0.26 --gather 0.32 --delay-y 0 --delay-rand 0.36 --exposure 0.16 --bloom 0.05 --bloom-thresh 0.9 --ambient 0.002,0.004,0.010`
  - 过程：约 0.5s 尘云 → 约 1s 内汇聚成鲸鱼 → 相机微转（yaw 0→2.6° / pitch 0→-0.7° / dist 3.7→3.55）+ 全程闪烁
- **渲染**：`orchestrator\particles.exe render --shot whale_particle --workers 4 --threads 4` → **120/120 帧，72.2s** → `out/whale_particle.mp4`（1920×1080 · 30fps · 4.0s · 14.6 MB）
- **调色试错**（`work/whale_particle_test/`）：第一次 sparkle 2.4% + 光晕 1.4% 整只鲸鱼过曝发白 → 降到 sparkle 0.4% / glow 0.8% 后层次出来；曝光最后选 0.16（0.25 较亮、0.12 偏暗、0.16 最均衡）、bloom 0.05 / thresh 0.9
- **注册**：`film/modules.json` 加 `whale_particle`（「鲸鱼 · 星海粒子版（AI 首帧）」，kind 2D 粒子，at 2.0）；`web/scripts/sync-data.mjs` 的 EXTRA 补 desc / particles / tags → `node web/scripts/sync-data.mjs --posters` → 封面 `web/public/posters/whale_particle.jpg`（76 KB）→ 后端 `/api/data` 自动带到前端（素材库 20 个：3D 10 / 2D 6 / 片头片尾 2 / AI 2）
- **产物**：`out/whale_particle.mp4` · `out/whale_particle_frame.png`（2.4s 静帧）· `web/screenshots/calm_19_whale_particle_montage.png`（4 个时间点）· `web/screenshots/calm_20_maker_whale_particle.png`（制作界面预览）
- 前端：「鲸鱼 · 星海粒子版（AI 首帧）」已出现在素材库（2D 粒子），点标题预览、＋ 加入时间线；AI 助手也能看到它（素材库列表实时读取）

---

## 鲸鱼粒子镜头 · 调色修正（2026-12-26 深夜 #2）✅

用户反馈「太亮了，颜色直接参考原视频就是」→ 重新按原视频颜色做了一版：

- **问题定位**（`work/whale_particle_test/tune_grid.png`）：上一版为了「亮闪」加了 0.4% 闪点 + 0.8% 光晕，并且闪点颜色 `rgb×1.12+0.22`、光晕 `rgb×1.3+0.10`（都往白里提）、饱和度 ×1.22、曝光 0.16 / bloom 0.05 / ambient 0.002,0.004,0.010 → 成片平均亮度 0.191（原视频 t=2.0s 帧 0.170），p99 0.982、>0.95 的像素 2.06%（原片 0.05%）→ 鲸鱼被高光打白、背景发灰
- **修正**（`prep/gen_whale_particles.py` 默认值 + manifest）：
  - 颜色**直接取原图像素**：饱和度 1.0（不提饱和）、闪点 `rgb×1.05`（不加白）、光晕 `rgb×0.025~0.065`（不加白、只留很淡的柔光）
  - 配比降到：亮闪点 0.15%（24k）、柔光晕 0.5%（80k）、星尘 0.4%（64k）、bokeh 140；主体 15.83M
  - 渲染：**exposure 0.32 · bloom 0.03 · bloom-thresh 0.9 · ambient 0.0008,0.0016,0.003**
- **校准结果**（同一帧 t≈2.4s，和原视频 t=2.0s 帧比）：
  | | 平均 RGB | 平均亮度 | p50 | p90 | p99 | >0.95 像素 |
  |---|---|---|---|---|---|---|
  | 原视频 t=2.0s 帧 | 0.148, 0.171, 0.225 | **0.170** | 0.118 | 0.341 | 0.783 | 0.05% |
  | 新粒子成片 | 0.126, 0.159, 0.218 | **0.157** | 0.093 | 0.349 | 0.935 | 0.83% |
  | 旧粒子成片（太亮） | 0.165, 0.192, 0.248 | 0.191 | 0.110 | 0.453 | 0.982 | 2.06% |
  → 平均亮度/中位亮度都比原片略低、不偏亮；p99 仍偏高一点是粒子点本身的闪烁高光（点状闪光，不是整片发白）
- **重渲**：`orchestrator\particles.exe render --shot whale_particle --force --workers 4 --threads 4` → 120 帧、约 64s；`out/whale_particle.mp4`（1920×1080 · 30fps · 4.0s · **23.1 MB**，粒子更细更暗后体积变大）；旧成片被系统「媒体播放器」占用，关掉播放器后已替换；封面重新生成
- **文件**：`out/whale_particle_frame.png`（2.4s 静帧）· `web/screenshots/calm_19_whale_particle_montage.png`（四时间点）· `tune_grid.png`（对照：原视频 + 4 档曝光）

---

## 鲸鱼粒子镜头 · 原视频动作驱动（光流）（2026-12-26 深夜 #3）✅

用户：「像原视频那样动」→ 不再用「尘云汇聚 + 相机微转」那套假动画，改成**用原视频的稠密光流逐帧推动粒子**，动作跟原片一致。

### 做法（`prep/render_whale_flow.py`，新）
1. 读原 AI 视频（1280×720 · 24fps · 97 帧 · 4.04s）→ 缩到 960×540；灰帧高斯模糊 σ=2.0 → Farneback 光流（pyr 0.5 / levels 4 / winsize 27 / iter 3 / poly 7 / σ 1.5）→ 光流再高斯平滑 σ=1.8
2. **累积位移场** `D_k(p)`：`D_k = D_{k-1} + flow_k(p + D_{k-1})`（`scipy.ndimage.map_coordinates` 双线性），限制 95px（960 空间）防发散，再做 3 帧时间平滑 → 缓存 `work/whale_particle_test/flow_D_960_v2.npz`（95 帧累计位移，约 200MB）
3. 基础粒子云 16M 由**视频第 0 帧（放大到 1920×1080）**整幅粒子化（`gen_whale_particles.py`，默认配色：颜色直接取原图、饱和度 1.0、闪点 0.15% / 光晕 0.5% / 星尘 0.4%）
4. 输出第 i 帧（120 帧 / 4.0s / 30fps）：源时间 `ts = i·96/119` → `D = lerp(D_floor, D_ceil)` → **粒子位置 = 基础位置 + D（960 像素 → ×2 → 1080p 像素 → ×K=DIST/F 世界）**；
   **颜色** = 基础色 × `(原视频对应帧在粒子新位置的颜色 + 10) / (第 0 帧原位置颜色 + 10)`（比例夹 0.45–2.2）→ 亮度反推口径不变，颜色跟着原片走
5. 闪烁与渲染器 `twinkle` 同款（h01 相位 0.26）；相机固定（`--anim 0 --dist 3.6 --fov 24`，与生成器 DIST 对齐；动作全部来自原视频）
6. 每帧写临时 PTC1（~304MB，渲染后删除）→ `particle_render.exe --anim 0 --exposure 0.36 --bloom 0.03 --bloom-thresh 0.9 --ambient 0.0008,0.0016,0.003 --threads 16` → `out/whale_particle/frames/f_%05d.ppm` → ffmpeg libx264 crf16 → `out/whale_particle.mp4`

### 重渲方式
```powershell
# 检查帧（5 帧，约 20s；光流有缓存）
.\.venv\Scripts\python.exe -X utf8 prep\render_whale_flow.py --only 0,30,60,90,119 --outdir work\whale_particle_test\flow_test
# 全量 120 帧 + 编码（本次 536s 渲染 + 编码 7s，成片 8.1 MB）
.\.venv\Scripts\python.exe -X utf8 prep\render_whale_flow.py
```

### 验证（`work/whale_particle_test/flow_check`）
- **动作跟上了原视频**：粒子成片 t=2.4s 帧的亮度与原视频各时刻的相关性：t=0 → 0.635、t=1.0 → 0.680、t=2.0 → **0.774**、t=2.4 → 0.770、t=3.0 → 0.753、t=3.9 → 0.743 —— 最高点落在当前时刻附近（如果不动，最高会在 t=0）
- 亮区重心：原视频 t=0.0 (0.458, 0.511) → t=2.4 (0.468, 0.519)；粒子 t=2.4 (0.465, 0.494)，跟着一起右移
- 亮度：粒子 t=2.4 平均 0.146（原视频 t=2.4 为 0.174），仍然不偏亮；p99 0.928（粒子点状闪光，略高于原片 0.78）
- 对照图：`web/screenshots/calm_22_whale_source_vs_particle.png`（上排原视频 / 下排粒子版，t=0.1 / 2.0 / 3.9）；四时间点：`calm_19_whale_particle_montage.png`

### 已知 & 说明
- 光流噪声会让鲸鱼周围出现一点「丝状拖影」（星云/星尘纹理被拉丝）；已用模糊灰帧 + 更大窗口 + 光流/时间平滑压过一轮，比第一版（`flow_test_grid.png`）干净；再进一步可以只对鲸鱼区域应用流场、背景用全局匀速漂移
- 原「尘云汇聚 + 相机微转」版保留为 `shots/manifest.json` 的 `whale_particle_gather`（`gen_whale_particles.py` 仍在用；`out/whale_particle/frames` 已被 flow 版覆盖）
- 成片：`out/whale_particle.mp4`（1920×1080 · 30fps · 4.0s · **8.1 MB**）；静帧 `out/whale_particle_frame.png`（2.4s）

---

## 鲸鱼粒子镜头 · 光流 v2：鲸鱼区光流 + 背景仿射（更干净）（2026-12-26 深夜 #4）✅

「试试吧」→ 按上一轮说的方案试了：**只让鲸鱼（+ 金色粒子带）用稠密光流，背景改用整体仿射**，减少丝状拖影。

### 做法（改 `prep/render_whale_flow.py`，缓存 → `flow_D_960_v5.npz`）
1. **鲸鱼软权重**（用视频第 0 帧）：亮蓝/金阈值 `blue=(B>.42 & B>R*1.12 & lum>.22) | bright(lum>.34) | gold=(R>.42 & R>B*1.15 & G>.30)` → 连通域面积 ≥300 去掉星点 → 闭运算 15px、膨胀 19px → 高斯羽化 σ=9 → **13.4% 画面**（w>0.5 占 12.8%；粒子侧 w>0.5 占 21.5%）
2. **鲸鱼区**：Farneback 稠密光流（960×540，灰帧模糊 σ2，winsize 27，光流高斯平滑 σ2.6）→ 累积位移场 D_k（限 95px、3 帧时间平滑）
3. **背景**：每帧在 w<0.05 的约 7.2 万个采样点上**稳健最小二乘拟合仿射流** `flow ≈ M·p + t`（2 轮去离群，inlier ≈96%）→ 合成累积仿射 `L_k, c_k`（L += M + M·L；c += c + M·c + t；同样 3 帧平滑）
4. 每粒按基础像素位置的 w 混合：`位移 = w·D_dense + (1-w)·(L_k·p + c_k)`；星尘/bokeh 64,140 粒强制 w=0（纯背景仿射）；位置/颜色/twinkle/曝光同前（0.36 / bloom 0.03 / 3.6 相机）
5. 重渲：120 帧、约 9 分钟；成片 `out/whale_particle.mp4`（1920×1080 · 30fps · 4.0s · **7.7 MB**）

### 效果对照
- 对照图：`web/screenshots/calm_22_whale_source_vs_particle.png`（上排原视频 / 下排粒子版，t=0.1 / 2.0 / 3.9）
- 试帧对比：`work/whale_particle_test/flow_test_grid2.png`（v1 全稠密） vs `flow_test4_grid.png`（v2 鲸鱼区+仿射背景）—— v2 背景更稳、鲸鱼周围的星云/星尘不再被大片拉丝（鲸鱼轮廓附近仍有少量光流拖影，属正常）
- 动作校验（`whale_flow_check.py`）：粒子成片 t=2.4s 帧与原视频各时刻亮度相关性：t=1.0 0.686、**t=2.0 0.779（最高）**、t=2.4 0.767、t=3.0 0.749、t=3.9 0.738 → 跟上了原片动作
- 亮区重心：粒子 t=2.4 (0.468, 0.491) vs 原视频 t=2.4 (0.468, 0.519)（x 完全对上，y 略偏上）；平均亮度 0.146（原片 0.174）不偏亮

### 文件
- `out/whale_particle.mp4`（新）· `out/whale_particle_frame.png`（2.4s 静帧）· `web/screenshots/calm_19_whale_particle_montage.png`（四时间点）· `calm_22_whale_source_vs_particle.png`（原视频 vs 粒子）· `calm_20_maker_whale_particle.png`（制作界面预览）
- `prep/render_whale_flow.py`（更新）· `shots/manifest.json`（旧「尘云汇聚版」改名 `whale_particle_gather`）· `web/scripts/sync-data.mjs`（desc/tags 更新）· 封面已重生成
- 小插曲：成片再次被系统「媒体播放器」占用，关掉播放器后才替换成功——重新打开即 v2 版

---

---

## 鲸鱼娘 3D 舞蹈入库（素材库注册，只留 2 条）（2026-12-26 深夜 #5）✅

用户问「3d 舞蹈那个在粒子涌现里吗」→ 之前只躺在 `out/whale/`、`work/whale/`，没注册；注册后用户说「这两个就不用放上去了」（指 1 亿粒子蓝调 + 3D 像素 7×），已移除，素材库只保留下面 2 条：

| 素材 id | 标题 | 类型 | 文件（相对 out/） | 规格 |
|---|---|---|---|---|
| `whale_maid_highprojtex_pixel7x` | 鲸鱼娘 · 投影贴图 7× 粒子街舞 | 3D 粒子 | `whale/whale_maid_3d_hiphop_highprojtex_pixel7x_fix.mp4` | 1920×1080 · 30fps · 4.5s |
| `whale_maid_jimeng_char7x` | 鲸鱼娘 · 即梦 7× 粒子街舞（合拢片头） | 2D 粒子 | `whale/jimeng/whale_maid_jimeng_01_char7x_gather_v3.mp4` | 960×960 · 24fps · 5.54s |

- 移除：`whale_maid_hiphop_blue`（1 亿粒子街舞蓝调）、`whale_maid_3d_pixel7x`（3D 像素粒子街舞 7×）—— modules.json 条目、EXTRA 描述、封面（public+dist）、data.json 全部清掉；文件本身仍在 `out/whale/`
- 嵌套路径（`whale/...`）在 sync-data 抽封面、`assemble_film.py`（scale+pad→1080p）、`/media/{rel:path}` 都可用；已跑通一次真实拼片（即梦 960×960 片段 + fade → 1920×1080 成片，记录/临时成片已清理）
- 截图：`web/screenshots/calm_24_maker_whale_dance_library.png`
