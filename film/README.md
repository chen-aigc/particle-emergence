# film/ —— 模块化拼片系统

```
film/modules.json   模块表：22 个模块（片头/片尾卡 2 + 2D 7 + 3D 11 + AI 2）
film/recipes.json   配方（3 个）：有序模块列表 + 转场 + 淡入淡出 + crf
prep/assemble_film.py   拼片器（ffmpeg xfade 链）
prep/gen_cards.py       片头 / 片尾卡生成（PIL → mp4）
```

## 模块表（id → out/*.mp4）

| id | 类型 | 内容 | 时长 |
|---|---|---|---|
| `card_title` | card | 片头 · 粒子涌现 | 2.2s |
| `card_end` | card | 片尾 · 完 | 3.0s |
| `people` | 2D 像素 | 人物 · 水墨卷轴 | 3.0s |
| `galaxy` | 2D 粒子 | 星海漩涡 20M | 4.0s |
| `text` | 2D 粒子 | 文字 · 粒子涌现 | 3.0s |
| `scenery` | 2D 像素 | 风景 · 雪夜归人 | 3.0s |
| `tree` | 2D 粒子 | 光粒子树 5M | 3.5s |
| `galaxy3d` | 3D 粒子 | 星海漩涡 v2 · 图标/光束 | 4.0s |
| `galaxy100m_final` | 3D 粒子 | 1 亿星海 · 大爆炸+HUD | 4.0s |
| `galaxy200m_final` | 3D 粒子 | 2 亿星海 · 大爆炸+HUD | 4.0s |
| `galaxy500m_final` | 3D 粒子 | 5 亿星海 · 大爆炸+HUD | 4.0s |
| `text3d_orbit` | 3D 粒子 | 3D 立体字 ±30° 环绕 | 4.0s |
| `poster3d` | 3D 粒子 | 2.5D 海报立牌（MiDaS） | 4.0s |
| `butterfly3d` | 3D 粒子 | 3D 蝴蝶 · 扇翅+HUD | 4.0s |
| `tree3d_turntable` | 3D 粒子 | 光树 360° 转台 | 5.0s |
| `whale_particle` | 2D 粒子 | 鲸鱼 · 星海粒子版（AI 首帧） | 4.0s |
| `whale_maid_highprojtex_pixel7x` | 3D 粒子 | 鲸鱼娘 · 投影贴图 7× 粒子街舞 | 4.5s |
| `whale_maid_jimeng_char7x` | 2D 粒子 | 鲸鱼娘 · 即梦 7× 粒子街舞（合拢片头） | 5.54s |
| `milkyway_mini` | 3D 粒子 | 缩小的银河系 · 100M 写实 | 4.0s |
| `ngc1300_particles` | 3D 粒子 | NGC 1300 · 2 亿粒子复刻 · 6s | 6.0s |
| `ai_ai1226165128ead` | AI 生成 | AI · 一条发光的蓝色鲸鱼在星海中缓缓游 | 4.04s |
| `ai_ai122617590468b` | AI 生成 | AI · 独立版测试：一条发光的金色小鱼在 | 4.04s |

## 配方（recipes）

| 配方 | 模块 | 成片 |
|---|---|---|
| `final_3d` | card_title → people → galaxy100m_final → text3d_orbit → scenery → tree3d_turntable → card_end | `out/final_3d.mp4` 21.8s / 84MB |
| `final_3d_5e` | 同上，星海换 galaxy500m_final | `out/final_3d_5e.mp4` 21.8s / 85MB |
| `final_all` | card_title → people → galaxy3d → galaxy500m_final → text3d_orbit → poster3d → scenery → butterfly3d → tree3d_turntable → card_end | `out/final_all.mp4` 32.6s / 124MB |

## 用法

```powershell
$PY = "D:\deepseek文件区\粒子涌现\.venv\Scripts\python.exe"
& $PY -X utf8 prep\assemble_film.py --list                 # 看模块 & 配方
& $PY -X utf8 prep\assemble_film.py --recipe final_3d --dry   # 只算时间线
& $PY -X utf8 prep\assemble_film.py --recipe final_3d         # 出片 + gif + contact sheet + timeline
& $PY -X utf8 prep\assemble_film.py --recipe final_3d --set galaxy100m_final=galaxy500m_final   # 临时换模块
& $PY -X utf8 prep\assemble_film.py --recipe final_all --no-gif
& $PY -X utf8 prep\gen_cards.py                            # 重做片头/片尾卡
```

## 加新模块 / 新配方

1. 把 1080p 30fps 的 mp4 放进 `out/`
2. `film/modules.json` 的 `modules` 加一条：`"my_shot": {"title": "...", "file": "my_shot.mp4", "kind": "3D 粒子", "at": 2.0}`
   （`at` 是 contact sheet 取静帧的时间）
3. `film/recipes.json` 的 `recipes` 加一条：`"my_film": {"modules": [...], "transitions": ["fade", ...], "transition": 0.4, "fade_in": 0.5, "fade_out": 0.6, "crf": 17}`
4. `assemble_film.py --recipe my_film`

`transitions` 支持任意 ffmpeg xfade 转场名（fade / fadeblack / dissolve / smoothleft / circleopen / wipeleft…）。
输出附带：`out/<recipe>_preview.gif`、`out/<recipe>_contact.png`、`out/<recipe>_timeline.json`。
