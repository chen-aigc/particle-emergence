# web/ —— 粒子涌现 · Vue 3 前端

深色 HUD 风格的作品集 + 成片时间线 + 拼片器。**Vue 3.5 + Vite 6**，无 UI 框架、无外部字体/CDN（全离线可用）。
媒体直接读 `../out/`（Vite 插件，支持 HTTP Range 206），不复制 4.2GB 成片。

## 跑起来

```powershell
cd D:\deepseek文件区\粒子涌现\web
npm install            # 首次（34 个包）
npm run sync           # film/modules.json + recipes + timeline → src/data.json（--posters 顺带抽封面）
npm run dev            # http://127.0.0.1:5173
# 或生产构建：
npm run build
npm run preview        # http://127.0.0.1:4173  ← 现在正在跑这个
```

> 当前 preview 已在 **http://127.0.0.1:4173/** 运行（后台 job）。
> 改完源码需 `npm run build`（preview 直接读 dist）；改 film JSON 需 `npm run sync` 再 build。

## 页面结构

| 区域 | 组件 | 功能 |
|---|---|---|
| 顶部导航 | `App.vue` | 毛玻璃滚动导航、锚点（模块 / 成片 / 拼片器 / 幕后） |
| Hero | `HeroSection.vue` | 5 亿星海视频作背景 + 大标题 + 4 个统计（15 模块 / 3 成片 / 500M 粒子 / 1080p30） |
| 01 模块库 | `ModuleGallery.vue` | 15 个模块卡片：海报封面、**悬停自动播放**、类型筛选（全部 / 3D / 2D / 片头片尾卡）、搜索；点击开 **模态**（播放器、粒子数、时长、文件、标签、上一部/下一部、下载原片、**加入拼片器**）；← → / Esc 键盘操作 |
| 02 成片 | `RecipeSection.vue` | 3 条配方的标签页 + 视频播放器 + **可点击时间线**（色块按模块时长比例、播放头、模块 chips、转场名序列）；「在拼片器里改这条配方」；下载成片 / contact sheet / timeline.json |
| 03 拼片器 | `BuilderSection.vue` | 左侧可选模块（按类型分组）→ 点击加入；右侧「当前拼片」：↑↓ 调序、✕ 删除、**每处边界独立转场**（11 种 xfade）、转场时长 / 淡入 / 淡出 / CRF；总时长实时计算；预览时间条；**导出配方 JSON**、**复制渲染命令**、复制 JSON；载入 3 个预设；localStorage 自动保存 |
| 04 幕后 | `PipelineSection.vue` | 6 阶段流水线（Python 造粒 → C++ 渲染 → Go 调度 → 后期 → 配方拼片 → Vue）+ 数字统计 |
| 页脚 / Toast | `App.vue` | 状态提示 |

## 拼片器 → 本地渲染（完整闭环，已验证）

1. 拼片器里拼好 → **导出配方 JSON**（`my_cut.json`）
2. 把 json 放到 `film\`（或任意路径），运行（拼片器里「复制渲染命令」给的就是这条）：

```powershell
cd "D:\deepseek文件区\粒子涌现"
$PY = "D:\deepseek文件区\粒子涌现\.venv\Scripts\python.exe"
& $PY -X utf8 prep\assemble_film.py --recipe-json film\my_cut.json --out out\my_cut.mp4
```

→ `out\my_cut.mp4` + `my_cut_preview.gif` + `my_cut_contact.png` + `my_cut_timeline.json`。
`prep/assemble_film.py` 为此新增了 `--recipe-json`（并容忍 UTF-8 BOM）。

**已实测**：`film/my_cut.json`（card_title → galaxy500m_final → butterfly3d → tree3d_turntable → card_end，fade/fadeblack/dissolve/fade）→ `out/my_cut.mp4` **16.6s / 36.1 MB**。

## 深链

```
http://127.0.0.1:4173/?s=modules
http://127.0.0.1:4173/?s=films
http://127.0.0.1:4173/?s=builder&preset=final_3d     # 自动载入 final_3d 预设
http://127.0.0.1:4173/?s=pipeline
```

## 目录

```
web/
├─ index.html
├─ vite.config.js          # Vue 插件 + out-media-server（/media/* → ../out，Range 206）
├─ package.json            # dev / build / preview / sync / posters
├─ scripts/
│   ├─ sync-data.mjs       # film/*.json + out/*_timeline.json → src/data.json；--posters 抽封面
│   └─ shot.mjs            # 开发用：无头 Edge CDP 截图（可 preJS 滚动/点击）
├─ public/posters/         # 18 张封面（15 模块 + 3 成片）960px jpg
├─ src/
│   ├─ main.js
│   ├─ style.css           # 全站样式（HUD cyan/amber、响应式、reduced-motion）
│   ├─ store.js            # 拼片器共享状态 + localStorage
│   ├─ data.json           # sync 生成（勿手改）
│   ├─ App.vue
│   └─ components/         # HeroSection / ModuleGallery / RecipeSection / BuilderSection / PipelineSection
└─ screenshots/            # 01_hero … 07_mobile（CDP 实拍）
```

## 加模块 / 改数据

1. 新 mp4 放 `out/`（1080p30 最佳；拼片器会自动 scale/fps 归一化）
2. `film/modules.json` 加 `"my_shot": {"title": "...", "file": "my_shot.mp4", "kind": "3D 粒子", "at": 2.0}`
   - `kind` 以 `3D` / `2D` 开头或 `card`；`at` 是封面 / contact sheet 取帧时间
3. 需要描述/粒子数/标签：`web/scripts/sync-data.mjs` 的 `EXTRA` 加一条
4. `npm run sync -- --posters` → `npm run build`
5. 新配方：`film/recipes.json` 加一条 → 重跑 sync/assemble（或直接在拼片器里拼+导出）

## 说明 / 已知

- 仅 Chromium (Edge) 实测；Vue 3.5 + Vite 6；无外部网络请求
- 无音轨（成片本身无配乐）；`assemble_film.py` 还没接 audio 字段
- `npm run dev` 的 fs watcher 在某些原子写临时文件的编辑器下可能 EBUSY 崩（改用 `preview` 或重启 dev 即可）
- 静态前端不能自己跑 ffmpeg：导出配方 → 本地一条命令渲染（见上）
- `/media/*` 仅映射 `out/` 目录（路径穿越已拦）；海报在 `public/posters/`

## 真坐标 HUD（2026-12-19 夜更新）

星海三个模块（galaxy100m/200m/500m_final）的 HUD 已换成**真实计算**的坐标：
`prep/track_landmarks.py` 从点云里挑 4 个真实地标粒子（核心 / ARM-1 / ARM-2 / HALO）→ 复刻渲染器变换
（gather → spin → bang → 相机投影）→ `out/truth_<shot>.json`（每帧 x,z,r,sx,sy,on,edge,ready + 6 个雷达 blip 的极角/半径）。
`prep/post_galaxy_truth.py` 用这些值画右侧标签、准星（出画显示 EDGE）与雷达 blip。
`sync-data --posters` 已用新成片重抽封面；`final_3d / final_3d_5e / final_all / my_cut` 也已用真坐标版重拼。
旧装饰读数版备份：`out/_decor_hud_backup/`。

## 真实遥测（2026-12-19 深夜更新）

> ⚠️ v1 记录（此时 SCAN%/扫描线/REC/闪白仍为 UI 节奏）；后续更新见文末「收尾：UI 节奏 → 真算」。



除了坐标，HUD 的 DATA STREAM 14 行与 SIGNAL 波形也换成真算：
- DATA STREAM：FRAME / LUMA mean·p99·max / SAT≥250 占比 / 亮度平方加权质心 / CORE PEAK 最亮像素 / R_GYR 与 r_half / 4 地标 / BANG ee·os·ringPeak / SCAN / CRC32(原始帧) / SRC。全部由 `prep/post_galaxy_truth.py` 的 `measure()` 从未加 HUD 的原始帧量出。
- SIGNAL：120 帧 mean-luma 历史（预扫），亮线=已播、暗线=未来、游标=当前帧，标 now / peak@frame。
- 仅剩 SCAN% / 扫描线 / 雷达扫描角 / 时间码 是按时间走的 UI 节奏。
- 三个星海模块 + 四条拼片成片 + 前端封面均已重出。

## 收尾：UI 节奏 → 真算（2026-12-20 凌晨）

- 右上 SCAN% → **TRACK% = 画面内地标数/4**（TRACKING 4/4 → ACQUIRING n/4 → LOCKED）
- 扫描线 → **最亮行** `argmax_row ΣL`（SCAN ROW）
- 雷达扫描角 → **自转角** `spin·tA`
- 时间码 → `T+秒 f帧号 tA`
- REC 闪烁 → **MOTION**（相邻帧平均亮度差 dL）
- LOCKED 闪白/横幅 → 绑定**真实重新捕获帧**（100m f077 / 200m f080 / 500m f075）
- 数据流 15 行（新增 MOTION、SCAN→TRACK）；底部 TRACK 条显示 n/4 LANDMARKS
- 三个星海模块 + 四条拼片 + 前端封面已重出；公式见 `../粒子涌现_公式说明.md` §5.6

## 新模块：milkyway_mini（2026-12-20）

`out/milkyway_mini.mp4`（缩小的银河系 · 50M 粒子 · 棒 + 核球 + 4 臂 + HII + 球状星团 + 银晕 + 麦哲伦云）已接入：
`film/modules.json` 增加 `milkyway_mini`（模块 15 → 16）；`sync-data` 加描述/粒子数；`posters/milkyway_mini.jpg` 已抽；`npm run build` 已重建。

### milkyway_mini v2（写实版，2026-12-20）

`out/milkyway_mini.mp4` 已更新为 100M 粒「大一点 + 写实」版：更大（直径 ~65% 画面）、暗尘带 + 调色；poster 已重抽、`sync-data` 描述/粒子数（100,000,000）已更新、build 已重建。

## 新模块：ngc1300_particles（天文照片粒子化，2026-12-20）

`out/ngc1300_particles.mp4`（Hubble NGC 1300 照片 → 60M 粒子星盘；自转 + 俯视相机 + 调色）已接入：
`film/modules.json` 增加 `ngc1300_particles`（模块 16 → 17）；`sync-data` 加描述/60M；poster `ngc1300_particles.jpg` 已抽；`npm run build` 已重建；`milkyway_mini` 标题更新为「缩小的银河系 · 100M 写实」。

### ngc1300_particles → 2 亿粒子复刻版（2026-12-20）

`film/modules.json` 的 `ngc1300_particles` 改指 `out/ngc1300_200m.mp4`（200M 星粒版，不再像素化）；标题「NGC 1300 · 2 亿粒子复刻」，粒子数 200,000,000；poster 已重抽、data/build 已更新。
旧 60M 像素版 `ngc1300_particles.mp4` 保留作对比（不在模块里）。

### ngc1300_particles → 更粒子版 v3（2026-12-20 16:07）

`out/ngc1300_200m.mp4` 更新：底光更暗 + 亮星 5%/1.5%/0.3% 三级、twinkle 0.42、自转 1.15、后期 unsharp + 可闪烁 4 芒星芒；旧版留 `ngc1300_200m_soft.mp4`。描述/标签/posters 已随 sync 更新，build 已重建。

### ngc1300_particles → 慢转 v4（2026-12-20 16:35）

`ngc1300_particles` 改指 `out/ngc1300_200m_v4.mp4`：无 gather 开头（t0=.60 起）、慢而稳的自转（spin .82/diff .06，4s ~20°）、相机几乎静止；poster 已重抽、build 已重建、preview 已重启。旧 `ngc1300_200m.mp4` 为 v3（含 gather）留档。

### ngc1300_particles → 放大 + 加长 v5（2026-12-20 17:02）

`ngc1300_particles` 改指 `out/ngc1300_200m_v5.mp4`：6.0s / 180 帧、dist 2.45→2.44（更大 ~78% 画面）、慢转不变（6s ~20°）、无 gather 开头；poster 重抽、build 重建、preview 正常。

## 静态粒子图：银河系中心（PIA12348，2026-12-20 17:40）

`out/gc_particles.png`（3200×1600，200M 粒子静态图，未入模块列表）；`out/gc_particles_1920.jpg` 便于预览。

### 银河系中心 → 5 亿粒子版（2026-12-20 17:50）

`out/gc_particles_500m.png`（4480×2240，500M，14.6MB）；对比 `gc_200m_vs_500m_crop.png`。云 `shots/gc/gc_500m.bin`（9.06GB）。未入 web 模块。

### 银河系中心 → 10 亿粒子（6K）+ 极限估算（2026-12-20 18:10）

`out/gc_particles_1b.png`（6400×3200，29.4MB，1B）；对比 `gc_500m_vs_1b_crop.png`；云 `shots/gc/gc_1b.bin`（18.12GB）。渲染器修了 uint32 `i*3` 溢出（>14.3 亿粒）并重编（备份 `particle_render_v1.*.bak`）。

### 追原图分析 + 对齐修正（2026-12-20 18:40）

发现 `--target-y` 默认 −0.04 使 GC 图整体上移（6K 上移 137px、底部黑边 198px）→ 已用 `--target-y 0` + dist 2.1175 重渲染 200M/500M/1B（满幅、对齐）。密度实验见 `out/gc_fidelity_compare.png`、`gc_density_compare_full.png`；结论写进主 README「追赶原图」节。

## 东方龙粒子（2026-12-21 00:05）

`out/dragon_flight.mp4`（204M 粒，6s 环飞）、`dragon_particles_200m_still.png`（2 亿粒静帧）。未入 web 模块（与星海/银河系系列分开）。

### 龙 v2（2026-12-21 00:35）

`out/dragon_flight_v2.mp4`（眼睛青白发光 + 全身游动波 + bob）、`out/dragon_particles_200m_4k.png`。renderer 新增 `--sfile/--swim-*/--bob-*`（见主 README）。

### 龙 v3（2026-12-21 00:58）

`out/dragon_flight_v3.mp4`：位移飞行（左→右，上下波浪，掠近变大）+ 沿脊椎行波 + 切线俯仰 + 星空背景（不是绕圈）。`prep/render_dragon_flight_v3.py`、`prep/build_dragon_flight.py`、renderer `--path-*`。

### 龙 v4（2026-12-21 01:10）

500 万粒版 `out/dragon_flight_v4.mp4`（同 v3 位移飞行+行波+星空；曝光×40；尾迹 12 万）。`dragon_flight_v4_vs_v3_crop.png` 对比 200M/5M。

### 龙 v5：auto_rig 自动绑骨架 + 骨骼蒙皮飞行（2026-12-21 01:35）

`prep/auto_rig.py`（25 脊椎关节 + 4 腿×4 关节，top-4 权重）；`out/dragon_rig_skeleton.png`；`prep/rig_dragon_flight.py`（骨链 FK+LBS）→ `out/dragon_flight_v5.mp4`。s 修正为头部锚定（feat4）。

### 龙 v6（2026-12-21 02:35）

`out/dragon_flight_v6.mp4`：迎面游来——头/颈骨骼 yaw 转向镜头（3/4 正脸）+ 沿脊椎行波 + 由远及近位移 + 星空。`prep/rig_dragon_approach.py`。

### 龙 · 模块化 `dragon/` 包（2026-12-21 02:30）

`python -m dragon list|run|sample|cloud|rig`；动作模块可选：公式 `flyby`/`approach`，AI `ai_swoop`/`ai_serpentine`（`dragon/actions/*.json`）；配色 `gold`/`teal`。AI 动作成片 `out/dragon_ai_swoop.mp4`；架构见 `dragon/README.md`。

### 龙 · AI 动作为主（2026-12-21 02:50）

`--action` 默认 `ai_swoop`；新增主打 `ai_hero`（`dragon/actions/ai_hero.json`）→ `out/dragon_ai_hero.mp4`。公式动作保留为基线。

### 龙 · 白蓝星粒版（2026-12-21 03:10）

`whiteblue` palette + `--look star` + 2M 粒 + `ai_hero`（远起点）→ `out/dragon_ai_hero_wb.mp4`；对比 `out/dragon_whiteblue_compare_5m_3m_2m.png`。

### 龙 · 电影感动作 ai_cinematic（2026-12-21 03:30）

`out/dragon_ai_cinematic_wb.mp4`：蓄势→俯冲→翻身→回旋→凝视；新增腿划动/点头/鬃须微颤/相机推近环绕（`camera_tracks`）。

### 龙 · 哪吒冰龙 ai_nezha（2026-12-21 02:35）

`out/dragon_ai_nezha_wb.mp4`：盘旋→俯冲而下→贴镜甩尾→翻身腾空→低机位昂首；白蓝 2M 星粒 + 140k 冰晶尾迹；相机推近+仰拍。

### 龙 · 五套动作模块（2026-12-21 03:30）

`ai_transform`（化龙升腾/螺旋上升/鬃须滞后）、`ai_swim`（空中游动 S 波）、`ai_coil`（盘曲蓄力）、`ai_dive`（俯冲攻击）、`ai_struggle`（锁链挣扎）→ `out/dragon_ai_*.mp4`。新增 `curl/curl_y`、`ease:linear`、`secondary_lag`。

### 龙 · 流畅性修复（2026-12-21 04:00）

关键帧插值 smoothstep → C1 Catmull-Rom/Hermite 样条（不再每帧刹车）；五套动作重渲。

### 龙 · Blender 查看/绑骨（2026-12-21 14:00）

Blender 4.2.9 导入 3d龙.glb → 整理+41 骨骼 armature+权重 → `work/blender/dragon_rigged.blend` / `.glb`；渲染 `out/blender/`。发现 leg_swing 腿/身权重接缝撕裂 → 已去掉腿骨摆动，5 条动作重渲。

> 注：UniMate 尝试已弃用并清理（2026-12-21）。


## 制作界面（#/maker）· 素净完整版（2026-12-26 晚）

去掉所有装饰（海报缩略图、渐变大标题、色块缩略图等），只保留功能；三栏布局：

- 左栏：**素材库**（搜索框、全部/3D/2D/片头片尾/AI 分类及计数、每行 标题+类型+时长+已用次数；点标题=预览，点＋=加入）→ **AI 生成镜头**（提示词 / 运动 / 进度 / 成本说明）
- 中栏：**预览播放器**+标题信息 → **时间线**色块 → **镜头列表**（点选任一行展开该行裁剪面板：起点 / 终点 / 速度 / 还原；↑↓ 调序、✕ 移除；相邻镜头间逐段选转场）→ **配方 JSON**（常显、可直接编辑；没手动改时随时间线自动同步；手动改过会标记「未应用」且不被覆盖；实时校验语法/模块/params 数量；「应用到时间线」或 Ctrl+Enter；重置 / 复制 / 下载 .json；下方有各字段说明）
- 右栏：**参数**（作品标题、转场、淡入、淡出、CRF、新镜头默认转场+应用到全部、总时长）→ **渲染**（当前/选中任务：状态、阶段、进度、完整日志、取消、打开成片、在预览区播放）→ **任务历史**（拼片 + AI 任务，点击查看，运行中自动轮询）
- 顶部：后端在线指示、清空、提交渲染；预设栏：空白 / 内置配方 / **自定义预设**（存为预设、× 删除，存 localStorage `pe-presets-v1`）
- 状态存取：`store.js` 新增 `applyRecipe / hydrateStore / snapshotStore / saveStore / loadStored`，`pe-builder-v1` 现在也保存 `title`、`defaultTransition`；只有 store 为空时才从本地恢复，避免盖掉刚载入的预设
- 已测（无头 Edge 真实点击）：加镜头→裁剪/变速→改标题→转场→JSON 往返→存预设→搜索→提交渲染（2.1s 成片）→素材库标题只预览不加；reload 后恢复 1.2s/标题；截图 `screenshots/calm_11_maker_plain_blank.png`、`calm_12_maker_plain_e2e.png`、`calm_13_maker_plain_preset.png`


### AI 助手（DeepSeek）接入制作界面（2026-12-26 晚）

- `MakerPage.vue` 预设栏下方新增「AI 助手」面板：对话记录（用户 / AI）、输入框（Enter 或 Ctrl+Enter 发送、Shift+Enter 换行）、4 个快捷指令（配 12 秒片子 / 加快节奏 / 片尾收短+淡出更慢 / 素材库有哪些镜头）
- 发送 → `POST /api/assistant {message, history, recipe:当前配方}`；返回 `recipe` 时**自动应用**到时间线（走与手改 JSON 相同的 `normalizeAndApply`，时间线/参数/JSON 编辑器同步更新），消息下显示「已应用 · 再应用一次」+ 实际镜头数与总时长；返回 `ai_clip` 时只显示「生成这条 AI 镜头（约 ¥2.6）」按钮，点击才生成
- 应用后调用 `normalizeAndApply`：`applyRecipe` 成功 → `presetUsed='custom'`、选中首镜头、JSON 编辑器重置为当前时间线
- 实测（无头 Edge 真实点击，见 `screenshots/calm_16_maker_assistant.png`）：快捷指令 → 4 镜头 10.7s 自动应用；提问不改时间线；先问「有没有鲸鱼」不改 → 再说「插到星海和文字之间，转场用 fade」→ 5 镜头 14.2s（中间两处 fade）；「保持镜头不变，整体加快」→ 12.4s（三段 1.25×）
- 已知：AI 回复文字由模型生成；改动永远以应用后的时间线与 JSON 为准


### 自带 AI（BYOK）设置（2026-12-26 晚）

- `MakerPage.vue` AI 助手标题栏右侧加「AI 设置」按钮：展开面板分两栏 —— 对话 AI（Base URL / 模型 / API Key，5 个快速预设：DeepSeek、通义千问、Kimi、智谱 GLM、本地 Ollama）与 AI 镜头生成（ARK API Key / Base URL / 图片模型 / 视频模型）
- 状态 `aiCfg`（ref）+ localStorage `pe-ai-v1`，`watch(aiCfg, saveAiCfg, {deep:true})` 自动保存；`clearAiCfg()` 清空并回到后端默认
- `ownChat` / `ownArk`（computed）控制文案：AI 助手标题「自带 AI · 模型 · 直接改时间线」、徽标「使用自定义对话 Key」；AI 生成镜头标题「自带 ARK Key」、费用一行改「使用自定义 Key 计费」、生成按钮文案「使用自定义 Key」
- `askAssistant` 请求体加 `llm: llmPayload()`；`aiCreate` 加 `ark: arkPayload()`（为空时是 null → 后端用默认）
- 实测脚本要点（无头 Edge）：填假 Key → 发消息 → 请求带 llm → 对话里显示 401「调用失败：对话 AI 接口报错 401…」；清空 → 请求 llm=false → 正常回答「素材库共 18 个镜头」；填 ARK Key → 左栏 AI 生成镜头标题 / 费用 / 设置面板状态文案都切换。截图 `screenshots/calm_17_maker_ai_settings.png`
- 提醒：Key 存在浏览器 localStorage 属明文，只适合本机/可信环境；公网部署要 HTTPS + 必要时限制 base_url


## 作为独立项目（2026-12-26）

- 本仓库不再依赖 manju：`server/ai.py` 用自己的 urllib 直连对话 AI（OpenAI 兼容）与火山方舟（Seedream / Seedance），默认配置读项目根 `.env`（`server/settings.py`）
- 环境：项目自己的 `.venv`（`requirements.txt`）；启动用根目录 `start.bat` / `start.ps1` → http://127.0.0.1:8787/
- 命令块里的 Python 路径已改为 `粒子涌现\.venv\Scripts\python.exe`；本 README 中其它提到 manju 的地方都是历史记录，运行时不依赖
- 旧命令 / 文档里若还有 `D:\deepseek文件区\manju\.venv\...`，一律用 `.venv\Scripts\python.exe` 替代即可


### AI 助手「直接出片」（2026-12-26 深夜）

- `askAssistant` 读取返回的 `render`：在应用 `recipe` 之后若 `render=true` 且时间线非空，自动调用 `renderNow()` 提交拼片渲染，并把消息的 `appliedInfo` 追加「· 已提交渲染」；无 recipe 只有 render 时直接提交当前时间线；`render=false`（提问/改片）不会触发出片
- 提示词加规则 7：只有用户明确说「出片 / 渲染 / 提交渲染 / 出成片 / 导出成片」才设 `render: true`；`ai_clip` 仍只显示按钮，点击才扣费生成
- 截图 `screenshots/calm_18_maker_assistant_render.png`（3 镜头 7.4s → 6.1s 成片）
