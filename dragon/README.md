# dragon —— 东方龙粒子飞行 · 模块化管线

> 把「网格 → 粒子 → 自动绑骨架 → 动作 → 蒙皮动画 → 成片」拆成可替换模块。
> **公式动作**与 **AI 动作**都是可选项：`python -m dragon list` 全部列出，`--action <名字>` 选用。

## 快速开始

```powershell
cd D:\deepseek文件区\粒子涌现
$PY = D:\deepseek文件区\manju\.venv\Scripts\python.exe

& $PY -X utf8 -m dragon list                                  # 看有哪些动作 / 配色 / 模块
& $PY -X utf8 -m dragon run --action approach                 # 公式动作：迎面游来 → out/dragon_approach.mp4
& $PY -X utf8 -m dragon run --action flyby                    # 公式动作：位移横飞 → out/dragon_flyby.mp4
& $PY -X utf8 -m dragon run --action ai_swoop                 # AI 动作（JSON 关键帧）→ out/dragon_ai_swoop.mp4
& $PY -X utf8 -m dragon run --action ai_serpentine            # AI 动作：蛇形游走
& $PY -X utf8 -m dragon run --action approach --cloud shots\dragon\dragon_5m_teal_flight.bin --out out\dragon_teal
& $PY -X utf8 -m dragon sample --particles 2000000 --palette whiteblue --look star --out shots\dragon\dragon_2m_wb_star.bin
& $PY -X utf8 -m dragon sample --particles 5000000 --palette teal --out shots\dragon\dragon_5m_teal.bin
& $PY -X utf8 -m dragon cloud --src shots\dragon\dragon_5m_teal.bin --trail 120000 --palette teal
& $PY -X utf8 -m dragon rig                                   # 重新自动绑骨架
```

常用 `run` 参数：`--action`（默认 `ai_swoop`；AI：`ai_hero` / `ai_swoop` / `ai_serpentine`；公式：`flyby` / `approach`）`--frames 180 --fps 30 --out out/xxx --cloud <飞行帧点云> --threads 16 --no-stars --no-gif --no-sheet`。
输出：`out/<out>.mp4` + `_preview.gif` + `_f1/f2/f3.png` + `_sheet.png`（12 帧联系表）。

## 目录 / 模块职责

| 模块 | 职责 | 关键入口 |
|---|---|---|
| `assets.py` | 路径常量（ROOT/WD/SHOTS/OUT/RENDER_EXE…） | `assets.DEFAULT_CLOUD` |
| `rig_auto.py` | **自动绑骨架**：测地中心线 25 脊椎关节 + 4 腿×4 关节 + top-4 权重 + 骨架预览 | `python -m dragon rig` → `work/dragon/rig.npz`、`out/dragon_rig_skeleton.png` |
| `palettes.py` | **配色方案**：`gold`（赤金/朱红/青蓝）、`teal`（青绿/电光青）、`whiteblue`（白蓝冰龙，当前主打） | `PALETTES` / `get_palette(name)` |
| `sampling.py` | **采样**：mesh → N 粒 PTC1（面积采样+配色+发光眼+亮度/尺寸分布+s.u8）；**质感预设 `--look solid｜star｜star2`**（粒径/亮星占比） | `python -m dragon sample --particles 2e6 --palette whiteblue --look star` |
| `clouds.py` | **点云装配**：转成飞行帧（头朝 +x）+ 尾迹星尘（颜色跟 palette） | `python -m dragon cloud --src X.bin` |
| `kinematics.py` | **骨架 FK + LBS 蒙皮**：统一参数化姿态 `prm` → 每粒坐标（+ 整体旋转/平移） | `RigKinematics().bind().frame(prm, t)` |
| `actions.py` | **动作注册表**：公式动作（代码）+ AI 动作（JSON 自动加载） | `get_action(name)` / `list_actions()` |
| `post.py` | **后期**：grade（色阶/饱和/对比）+ 星空 `make_stars()` | `apply_post(arr, stars)` |
| `render.py` | **渲染**：逐帧 姿态→蒙皮→PTC1→renderer→post→mp4/gif/静帧/联系表；曝光按粒数/景深/增益自动补偿 | `render_action(action, frames=180, ...)` |
| `cli.py` / `__main__.py` | 命令行入口 | `python -m dragon …` |

### 数据流

```
3d龙.glb ──(prep 导入，一次性)──▶ work/dragon/mesh_data.npz + feat4.npz   (P/N/I, 曲率, s, 贴图亮度)
     │
     ├─ sampling.py  --palette gold/teal──▶ shots/dragon/dragon_5m.bin (+_s.u8)      ← 粒子层
     │        └─ clouds.py ──▶ shots/dragon/dragon_5m_flight.bin (+_s.u8)            ← 飞行帧 + 尾迹
     ├─ rig_auto.py ──▶ work/dragon/rig.npz                                           ← 骨架 + 权重
     │
     ▼
 actions (公式 flyby/approach  |  AI *.json)  ──eval(t)──▶ prm
     ▼
 kinematics.RigKinematics: pose(prm,t)→FK  →  skin(...)→LBS  → 粒子坐标
     ▼
 render: particle_render_path.exe (相机/曝光/bloom) → post.grade + 星空 → PNG 帧 → ffmpeg → mp4/gif/静帧
```

## 动作模块（`--action`）

### 1) 公式动作（`actions.py` 里 `@register_formula(...)`）

| name | 说明 | 关键参数 |
|---|---|---|
| `flyby` | 位移横飞（v5）：左→右 + 上下波浪 + 掠近 + 切线俯仰/偏航 + 脊椎行波 | `wave_amp .55 / wave_ampz .42 / k 1.35 / cycles 2.2 / whip 1.1`；path `PX 1.2, yamp .17, z0 −.10→+.35`；camera `dist 3.4, pitch −2` |
| `approach` | 迎面游来（v6）：头/颈骨骼 yaw 转向镜头（3/4 正脸）+ 行波 + 由远及近 | `head_yaw −(64±9)°, head_end .30`；`wave_amp .50 / ampz .36 / k 1.30 / cycles 2.0`；`root_z −.45→+.22`；camera `dist 3.2, pitch −4` |

### 2) AI 动作（`dragon/actions/*.json`，自动注册）

| file / name | 说明 |
|---|---|
| `ai_transform.json` → `ai_transform` | **化龙升腾 6s**：蜷缩→伸展（curl 230°→0）；头先抬（head_pitch 18→26→4）、尾最后甩（wave_whip 0.8→1.55 + 相位滞后）；螺旋上升（root 椭圆轨迹+gyaw 215°）；鬃须滞后 2–3 帧（secondary_lag .55） |
| `ai_swim.json` → `ai_swim` | **空中游动 6s**：S 波沿脊椎传递；freq≈2.0 rad/s（cycles 2.0）、amp≈0.25、k 1.15；身修长、头微扬(head_pitch +7)、尾略垂(curl −16°)、前倾；腿划水 |
| `ai_coil.json` → `ai_coil` | **盘曲防御/蓄力 4s**：curl 520–580° + curl_y 100° → 盘成 ~1.5–2 圈；amp 降到 .10；尾高频轻颤（cycles 5 / whip 2.3）；头居中 head_yaw −55；缓慢自转 gyaw 0→50 |
| `ai_dive.json` → `ai_dive` | **俯冲/攻击 3.5s**：身体拉直（wave_amp .10→.02）、头下压(head_pitch −16 / gpitch −38)、尾上翘成斜线冲刺；鬃须向后拉直（flutter→.001, lag .30）；高速掠近 |
| `ai_struggle.json` → `ai_struggle` | **被锁链缠绕 5s**：`ease:"linear"` + 抖动关键帧 → 断续顿挫；头反复左右甩（head_yaw −60→+45→−35→+65→−70… 不规则）；curl 120↔200 交替拧紧/挣脱；镜头轻抖 |
| `ai_nezha.json` → `ai_nezha` | **哪吒冰龙（敖丙真身）6.5s**：云端盘旋 → 携势俯冲而下 → 贴镜甩尾 → 翻身腾空 → 低机位昂首凝视；白蓝冰晶 + 加长蓝白星尘尾迹；相机推近 + 压低仰拍 |
| `ai_cinematic.json` → `ai_cinematic` | **电影感版（7s）**：蓄势抬头 → 俯冲下潜 → 翻身拉起 → 贴镜回旋甩尾 → 凝视收尾；含四腿划动/点头/鬃须微颤/波相位滞后/相机推近环绕 |
| `ai_hero.json` → `ai_hero` | 远处游来 → 俯冲摆尾 → 贴镜横掠翻身 → 抬头拉起 → 正脸凝视收尾（6s） |
| `ai_swoop.json` → `ai_swoop` | 俯冲 → 横掠 → 翻身抬头 → 转头看镜头（俯仰/滚转/偏航 + 行波幅度 + 头 yaw 关键帧） |
| `ai_serpentine.json` → `ai_serpentine` | 蛇形蜿蜒游走：左右大摆 + 俯仰/滚转扭动 + 头颈轻摇 |

> 用户反馈「AI 动作要好一点」→ `--action` 默认改为 **ai_swoop**（`python -m dragon run` 不带 action 也行）；`list` 里 AI 动作排最前。公式动作保留作基线/简单循环。

**AI 动作 JSON 格式**（任意 AI / 人写一份丢进 `dragon/actions/` 即成为新可选动作）：

```json
{
  "name": "ai_swoop", "title": "…", "desc": "…", "duration": 6.0, "exposure_gain": 1.0,
  "camera": {"dist": 3.4, "pitch": -4.0, "yaw": 0.0, "fov": 24.0, "target_y": 0.0, "bloom": 0.10, "bloom_thresh": 0.45},
  "base": {"wave_k": 1.35, "wave_whip": 1.10, "head_end": 0.30, "root_bob": 0.02},
  "tracks": {
    "root_x": [[0, -0.55], [3.0, 0.0], [6.0, 0.12]],
    "root_y": [[0, 0.30], [3.8, -0.24], [6.0, 0.10]],
    "root_z": [[0, -0.60], [6.0, 0.22]],
    "gyaw":   [[0, -26], [6.0, -14]],      // 度：整体偏航(Y)
    "gpitch": [[0, 16], [2.8, -20], [6.0, 4]],   // 度：整体俯仰(Z)
    "groll":  [[0, -12], [3.4, 20], [6.0, -8]],  // 度：整体滚转(X)
    "wave_amp": [[0, 0.36], [2, 0.60], [6, 0.42]],
    "wave_ampz": [[0, 0.26], [2, 0.44], [6, 0.30]],
    "wave_cycles": [[0, 1.8], [3, 2.2], [6, 1.9]],
    "head_yaw": [[0, -8], [4.0, -58], [6.0, -66]]   // 度：头/颈转向镜头
  }
}
```
- 所有轨道：`[[时间(0..duration), 值], …]`，段内 **smoothstep** 缓动；`tracks` 里给常数（非数组）也行。
- 可用的键 = `kinematics.PARAM_DEFAULTS` 全部：
  `wave_amp, wave_ampz, wave_k, wave_cycles, wave_phase, wave_whip, head_yaw, head_end, head_pitch, root_x, root_y, root_z, root_bob, root_bob_cycles, gyaw, gpitch, groll, leg_swing, leg_lift, leg_cycles, leg_phase, flutter, flutter_cycles`
- **相机关键帧**（可选）`"camera_tracks": {"dist": [[t,v],…], "pitch": […], "yaw": […], "target_y": […]}` → 逐帧平滑插值（推近 / 环绕），曝光按当时 dist 自动补偿。
- 若 `camera` 不写则用默认 `dist 3.4 / pitch −2 / fov 24 / target 0`。

### 电影感 / 不僵硬：新增的 secondary motion（都可在 JSON 里用关键帧控制）

| 参数 | 作用 |
|---|---|
| `wave_k / wave_phase / wave_whip` 做轨道 | 体轴波数、相位随节奏变化 → 身体「先卷紧再舒展」、波在身后滞后跟随（overlapping） |
| `head_pitch`（度） | 头/颈 点头（与 head_yaw 同样在 s< head_end 内余弦衰减）→ 蓄势抬头、俯冲低头 |
| `leg_swing` / `leg_lift` / `leg_cycles` / `leg_phase` | 四条腿绕 Z 前后划动 / 绕 X 侧抬，对角成对（0,π,π,0）→ 游动划水 |
| `flutter` / `flutter_cycles` | 鬃须/鳍/尾焰（accent 色粒子）逐粒随机相位微颤 → 毛发/火焰感 secondary |
| `camera_tracks` | 相机推近（dist 3.95→3.0）+ 俯仰/偏航微移 → 电影运镜 |
| 关键帧排布 | 蓄势(anticipation) → 加速俯冲 → 过冲/回落 → 收尾 settle；头 yaw 比身体晚半拍；波幅滞后于方向变化 |
| `curl` / `curl_y`（度） | 沿体轴的**静态累积弯曲**：curl 绕 Z（面内盘卷）、curl_y 绕 Y（侧向卷）→ 盘成 N 圈 = 360°×N；配合 wave 小幅即可做「盘曲」 |
| `ease`（顶层，JSON） | `"spline"`（现在默认：非均匀 Catmull-Rom 三次 Hermite，过节点**速度不归零** → 流畅）／`"smooth"`（旧 smoothstep，段首尾速度=0 → 会一顿一顿，已弃用）／`"linear"`（顿挫/挣扎用） |
| `secondary_lag`（顶层，JSON） | 0–0.7：鬃须/鳍/尾焰 accent 粒子**跟随上一帧**的混合系数（0.45–0.55 ≈ 比身体慢 2–3 帧，拖尾/滞后感） |

## 参数化姿态（`prm`）—— 动作与骨架之间的契约

`kinematics.RigKinematics.pose(prm, t)` 读这些键（度数的键名带注释）：
- `wave_amp/wave_ampz`：沿脊椎累积角幅度（绕 Z 面内 / 绕 Y 侧向，弧度）；`wave_k` 体轴波数；`wave_cycles` 6s 内周期数；`wave_phase`；`wave_whip` 尾端放大指数 `s^whip`。
- `head_yaw`（度）：头/颈绕 Y 转向（负值 = 转向 +z 镜头）；`head_end`：头/颈段占 s 的比例（余弦衰减）。
- `root_x/root_y/root_z`：整体平移（z>0 靠近镜头）；`root_bob` + `root_bob_cycles`：竖向浮动。
- `gyaw`（绕 Y）/`gpitch`（绕 Z）/`groll`（绕 X）：整体姿态（度），在蒙皮后施加。

## 新增模块怎么做

- **新公式动作**：`actions.py` 加
  ```python
  @register_formula("my_action", "标题", "说明", camera=dict(dist=3.4, pitch=-2))
  def my_params(t):
      return dict(wave_amp=0.5, wave_cycles=2.0, root_x=0.4*(t-0.5), head_yaw=-40, ...)
  ```
- **新 AI 动作**：`dragon/actions/<name>.json`（照上面格式）。
- **新配色**：`palettes.py` 的 `PALETTES` 加一项（`base/accent/tail/eye` 颜色 + `wr/wc/wc_up` 阈值）。
- **新后期**：`post.py`；**新相机/曝光**：`render.py` / `camera` 字段；**改骨架**：`rig_auto.py`（`NS/NL/DS_THR…`）。

## 现有资产（由本管线生成/复用）

```
work/dragon/ mesh_data.npz feat4.npz rig.npz rig.json tex_0..2.png
shots/dragon/ dragon_5m.bin (+_s.u8)  dragon_5m_flight.bin (+_s.u8)   ← 默认 5M + 12 万尾迹
               dragon_5m_teal*.bin  dragon_200m.* dragon_orbit_204m.* (旧版/对比)
out/ dragon_ai_swoop.mp4  dragon_actions_overview.png  dragon_teal_palette_preview.png
     dragon_flight_v3/v4/v5/v6*.mp4 …（历史版本，旧脚本 prep/* 保留 = legacy）
```
旧 `prep/` 脚本（`mesh_to_dragon_particles.py` / `auto_rig.py` / `build_dragon_flight.py` / `rig_dragon_flight.py` / `rig_dragon_approach.py`）保留作历史/对照；**新管线以 `dragon/` 包 + `python -m dragon` 为准**。

## 粒子质感 `--look`（「近看轮廓清楚、远看像星星粒子」）

`sampling.py` 的 `LOOKS` 预设（`python -m dragon sample --look <name>`；`exposure_gain` 写进点云 json，render 自动乘）：

| look | 粒径 | 亮星占比 (mid/hi) | 曝光增益 | 观感 |
|---|---|---|---|---|
| `solid` | .42–.95 | 1.2% / 0.15% | 1.0 | 实心细节（5M 200M 时代默认） |
| `star` | .24–.62 | 3.0% / 0.45% | 1.35 | 细尘 + 亮星：近看轮廓清、远看星粒 |
| `star2` | .20–.52 | 4.5% / 0.70% | 1.8 | 更疏更闪 |

**白蓝 + 星粒 当前配置**：`whiteblue` palette + `star` look + **200 万粒**（+6 万尾迹）+ `ai_hero`（起点拉远到 root_z −3.0 → 远处是小蓝星团，掠近变成清晰白蓝龙）。点云 `shots/dragon/dragon_2m_wb_star.bin` → `dragon_2m_wb_star_flight.bin`。
对比（5M/3M/2M × 远/近）：`out/dragon_whiteblue_compare_5m_3m_2m.png`；成片 `out/dragon_ai_hero_wb.mp4`。

## 测试（离线）

`tests/test_dragon.py`（9 条）与 `tests/test_dragon_more.py`（20 条）用合成小点云/网格 + mock 覆盖 `actions` / `palettes` / `kinematics` / `clouds` / `sampling` / `post` / `render` / `rig_auto` / `cli`，不读真实模型、不调用渲染器和 ffmpeg（需要 numpy / scipy / Pillow）：

```powershell
.venv\Scripts\python.exe tests\test_dragon.py
.venv\Scripts\python.exe tests\test_dragon_more.py
```

两条测试已接入 `.github/workflows/ci.yml` 的 `python` 作业。
