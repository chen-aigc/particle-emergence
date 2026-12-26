# 粒子涌现 · 公式说明（真坐标 + 真实遥测）

> 适用版本：`out/galaxy100m_final.mp4`、`galaxy200m_final.mp4`、`galaxy500m_final.mp4`（2026-12-19 真坐标 + 真实遥测 + 真跟踪/锁定 HUD）
> 配套代码：`prep/track_landmarks.py`（选地标 → 变换 → 投影）、`prep/post_galaxy_truth.py`（量测 → 画 HUD）、`render/particle_render.cpp`（渲染器本体）
> 数据：`out/truth_galaxy{100m,200m,500m}.json`（每帧地标/状态/雷达 blip）

本文把所有用到的公式集中在一处：**地标怎么挑 → 每帧怎么变换 → 怎么投影成屏幕像素 → 从原始帧量出哪些统计量 → 画面后期特效**。

---

## 0. 一页速查（全部常数）

| 符号 | 值 | 含义 | 来源 |
|---|---|---|---|
| `N` | 120 | 帧数 | manifest `frames` |
| `T` | 4.0 s | 时长 | manifest `seconds` |
| `i` | 0…119 | 帧号 | — |
| `t` | `i/(N−1)` | 归一化时间 | — |
| `W, H` | 1920, 1080 | 分辨率 | 固定 |
| `fovY` | 24° | 垂直视场 | manifest |
| `charge` | 0.10 | 蓄能时长（占 t） | manifest |
| `bang` | 0.32 | 爆炸半径过冲幅度 | manifest |
| `bangRing` | 0.80 | 冲击环强度 | manifest |
| `flash` | 2.5 | 爆炸闪光幅度 | manifest |
| `spin` | 2.2 rad | 总自转角（tA 0→1） | manifest |
| `spinDiff` | 0.50 | 内圈加速系数 | manifest |
| `yaw` | −8° → 6° | 相机水平角（线性） | manifest |
| `pitch` | −30° → −42° | 相机俯仰（线性） | manifest |
| `dist` | 3.4 → 2.4 | 相机距离（线性推进） | manifest |
| `targetY` | 0.02 | 画面中心对应的 y | manifest |
| `R_MAX` | 1.06 | 银盘半径（r 归一化上限） | 生成器 |
| `R_MIN`, `ARM_K`, `N_ARMS` | 0.05, 2.05, 3 | 对数螺旋参数 | `gen_galaxy100m.py` |
| `exposure / bloom / thresh` | 0.024 / 0.12 / 0.35 | 渲染曝光、泛光 | manifest |
| `ambient` | 0.004, 0.006, 0.014 | 暗部底色 | manifest |

完整 render 参数（`shots/manifest.json` → `galaxy100m.render`）：

```
--dist 3.4 --fov 24 --yaw -8 --yaw1 6 --pitch -30 --pitch1 -42 --dist1 2.4
--target-y 0.02 --anim 1 --cam-linear 1 --scatter 0 --gather 1 --delay-y 0 --delay-rand 0
--twinkle 0.3 --bang 0.32 --bang-ring 0.8 --flash 2.5 --spin 2.2 --spin-diff 0.5
--exposure 0.024 --bloom 0.12 --bloom-thresh 0.35 --ambient 0.004,0.006,0.014 --charge 0.10
```

---

## 1. 坐标与时间

- 银盘在 **XZ 平面**（y 是厚度），原点＝星系中心。
- 盘面半径：`r = sqrt(x² + z²)`，`r ∈ [0, 1.06]`（1 world unit ≈ 星系半径）。
- 角度：`θ = atan2(z, x)`。
- 包裹：`wrap(a) = (a + π) mod 2π − π`。
- 每帧时间：`t = i / 119`；蓄能后的有效时间：

```
tA = clamp( (t − charge) / (1 − charge), 0, 1 ) = clamp( (t − 0.10)/0.90, 0, 1 )
```

`t = 0…0.10`（0–0.4 s）为蓄能：所有粒子都在原点；`tA` 用于展开 / 自转 / 冲击环 / 闪烁；相机仍按 `t` 线性走。

---

## 2. 地标粒子怎么选（`track_landmarks.py: scan_landmarks`）

**每粒评分**：`metric = (R + G + B) · size`，取满足条件里的 `argmax`。

```
base(r) = ARM_K · ln(r / R_MIN) = 2.05 · ln(r / 0.05)
arm     = mod( round( (θ − base(r)) / (2π/3) ), 3 )
dθ      = wrap( θ − ( arm·2π/3 + base(r) ) )
```

| 标签 | 条件（真实粒子） |
|---|---|
| 核心 CORE | `r < 0.025`（size>1 的亮粒） |
| 旋臂 ARM-1 | `arm == 0`，`0.68 ≤ r ≤ 0.74`，`|dθ| < 0.10` |
| 旋臂 ARM-2 | `arm == 1`，`0.66 ≤ r ≤ 0.72`，`|dθ| < 0.10` |
| 外缘 HALO | `arm == 0`，`0.84 ≤ r ≤ 0.90`，`|dθ| < 0.10` |
| 雷达 blips ×6 | `0.35 ≤ r ≤ 0.88`，`|dθ| < 0.08` 的亮粒，按 metric 降序贪心取 6 个（角度间隔 > 0.75 rad） |

> 半径带刻意避开三层冲击环（0.60 / 0.80 / 0.92），并选在全程基本不出画的臂段；
> 冲击环经过时地标也会被真实甩出画面（此时 HUD 显示 EDGE）。

**选中的真实点云索引**（`out/truth_*.json`）：

| shot | CORE | ARM-1 | ARM-2 | HALO |
|---|---|---|---|---|
| galaxy100m | `30207701` | `91184725` | `91440942` | `91453003` |
| galaxy200m | `30207701` | `178405305` | `179738703` | `179749504` |
| galaxy500m | `216218387` | `444393635` | `444648568` | `444659053` |

（每个 shot 另有 6 个 blip 索引，见 `truth_*.json → blips[].idx`。）

---

## 3. 每帧动画变换（与 `render/particle_render.cpp` 逐项一致）

目标位置 `(x0, y0, z0)` 取点云原始值（`pos[idx]`）。

### 3.1 展开（gather；本片 `scatter=0, gather=1, delay=0`）

```
ee = 1 − (1 − tA)³
x ← x0·ee
z ← z0·ee
yw ← 0.02 + (y0 − 0.02)·ee          # scatter=0 时起始 sy0 = 0.02
```

### 3.2 差速自转（绕 Y 轴）

```
r  = sqrt(x² + z²)
ff = max( 1 + spinDiff·(1 − r/1.15), 0.25 )     = max(1 + 0.5·(1 − r/1.15), 0.25)
α  = spin · tA · ff                              = 2.2 · tA · ff
x' =  x·cos α + z·sin α
z' = −x·sin α + z·cos α
```

### 3.3 大爆炸过冲（bang）

```
os = 1 + bang · exp( −((tA − 0.40)/0.24)² )      = 1 + 0.32·exp(…)
```

### 3.4 三层冲击环

```
k1 = 0.85 · exp(−((r − 0.60)/0.11)²) · exp(−((tA − 0.40)/0.15)²)
k2 = 0.45 · exp(−((r − 0.80)/0.11)²) · exp(−((tA − 0.45)/0.15)²)
k3 = 0.50 · exp(−((r − 0.92)/0.12)²) · exp(−((tA − 0.50)/0.15)²)
re = 1 + bangRing · (k1 + k2 + k3)               = 1 + 0.80·(k1+k2+k3)
```

### 3.5 合成

```
x ← x · os · re
z ← z · os · re
yw ← yw · os
y ← yw − targetY                                  (targetY = 0.02)
```

**数据流 `BANG` 行的 `ringPeak`**：把径向高斯取峰值 1 的「环包络」：

```
ringPeak = 1 + bangRing · [ 0.85·e^(−((tA−0.40)/0.15)²)
                          + 0.45·e^(−((tA−0.45)/0.15)²)
                          + 0.50·e^(−((tA−0.50)/0.15)²) ]
```

`truth_*.json → state[i]` 存：`tA, ee, os, ringPeak`。

---

## 4. 相机与投影

```
yawE   = yaw   + (yaw1   − yaw  )·t = −8  + 14·t
pitchE = pitch + (pitch1 − pitch)·t = −30 − 12·t
distE  = dist  + (dist1  − dist )·t = 3.4 − 1.0·t

cyaw = cos(yawE),  syaw = sin(yawE)
cpit = cos(pitchE), spit = sin(pitchE)

x1 =  x·cyaw + z·syaw
z1 = −x·syaw + z·cyaw
y2 =  y·cpit − z1·spit
z2 =  y·spit + z1·cpit

depth = distE − z2
f     = (H/2) / tan(fovY/2) = 540 / tan(12°) = 2540.5
sc    = f / depth
sx    = 960 + x1 · sc
sy    = 540 − y2 · sc
```

### 4.1 HUD 状态判定（`truth.per_frame[j]`）

```
ready = t ≥ charge + 1e-6               # 蓄能阶段不显示数值（显示 --- (charge)）
on    = 0 ≤ sx < 1920 且 0 ≤ sy < 1080 且 depth > 0.2
edge  = sx < 40 或 sx > 1580 或 sy < 120 或 sy > 1040
```

- **EDGE 显示**：准星钳到可视区 `cx = clamp(sx, 44, 1570)`，`cy = clamp(sy, 124, 920)`，加琥珀圈 + `EDGE` 字；数值仍是真实的 `x,z,r,px`。
- 右侧标签显示：`x=±0.00 z=±0.00`（银盘坐标）、`r=0.00`（盘面半径）、`px x,y`（真实屏幕投影）。

---

## 5. 从「未加 HUD 的原始帧」量出来的遥测（`post_galaxy_truth.py: measure`）

原始帧 = `out/galaxy*m.mp4`（只有渲染器输出，无色散/光斑/HUD）。

### 5.1 亮度与加权

```
L(x,y) = (0.2126·R + 0.7152·G + 0.0722·B) · 255      R,G,B ∈ [0,1] → L ∈ [0,255]
w = L²                                                亮度平方权重
```

### 5.2 数据流 15 行对应公式

| # | 键 | 公式 / 说明 |
|---|---|---|
| 00 | FRAME | `i / 119`，`t = i/119`（秒 = t·4.0） |
| 01 | LUMA | `mean = (1/N)ΣL`；`p99 = percentile(L,99)`；`max = max L` |
| 02 | SAT≥250 | `sat = #{L ≥ 250} / N`（`sat_px` 为像素数） |
| 03 | CENTROID | `Cx = Σ w·x / Σ w`；`Cy = Σ w·y / Σ w`（L² 加权质心） |
| 04 | CORE PEAK | `argmax L` → `(pkx, pky)`，`L = max` |
| 05 | RADIAL | `R_GYR = sqrt( Σ w·((x−960)²+(y−540)²) / Σw )`；`r_half` 见 5.3 |
| 06–09 | CORE/ARM-1/ARM-2/HALO | 地标 `x,z,r` + 是否 EDGE（来自 truth） |
| 10 | BANG | `ee, os, ringPeak`（来自 truth.state） |
| 11 | MOTION | `dL = mean|L_i − L_{i−1}|`（1/4 抽样亮度图 480×270，相邻帧平均绝对差） |
| 12 | TRACK | `tracked/4` + 状态（TRACKING / ACQUIRING / LOCKED）——见 §5.6 |
| 13 | CRC32 | `zlib.crc32( uint8(RGB 全帧 bytes) ) & 0xFFFFFFFF` |
| 14 | SRC | 点云文件名 + GB：`galaxy_500m.bin 8.85 GB` 等 |

### 5.3 r_half（半亮环带半径）

```
r_bin = floor( r_px / 960 · 32 )        r_px = sqrt((x−960)²+(y−540)²)，32 个 30px 环带
prof_k = (1/|bin_k|) · Σ_{bin_k} L      （环带内平均亮度）
half   = 0.5 · prof_0                   （中心环带≈饱和）
r_half = 30 · min{ k ≥ 1 : prof_k < half }
```

注：`R_GYR` 与 `r_half` 的 r 以**画面中心 (960,540) = 相机光轴**为原点（不是光学质心）；`CENTROID` 才是光学质心。

### 5.4 SIGNAL 波形（真实「帧平均亮度历史」）

```
hist[i] = mean(L_i)                     （对 120 帧预扫一遍）
x_k = 760 + 390·k/(N−1)
y_k = 1038 − (hist[k]/max(hist))·32
```
- 暗线：全片 120 帧；亮线：已播放段 `0…i`；游标：(x_i, y_i) 琥珀点
- 文字：`now hist[i]`，`peak max(hist) @ f{argmax}`；x 轴 f000 / f040 / f080 / f119

### 5.5 雷达 6 个 blip（真实亮点的盘面极角 / 半径）

```
a  = atan2(z, x)          rr = r / R_MAX = r / 1.06
屏幕：bx = 1772 + cos(a)·62·0.88·rr
      by =  890 + sin(a)·62·0.88·rr
点亮：al = 0.25 + 0.75 · max(0, 1 − ((ang − a) mod 2π)/1.4)
      ang = spin · tA = 2.2 · tA            ← 扫描角 = 星系真实自转角（不再按时间乱转）
```

### 5.6 其余 HUD 元素：现在也都是真算的（不再有 UI 节奏）

| HUD 元素 | 旧做法（装饰） | 现在（真实） |
|---|---|---|
| 右上 **TRACK%** | `min(1,t/0.90)·100` | `pct = tracked/4·100`，`tracked = #{地标: ready 且非 EDGE}`；状态：`tracked=4 & i<lock_i` → TRACKING 4/4；`tracked<4` → ACQUIRING n/4；`i ≥ lock_i` → LOCKED |
| 状态文字 | SCANNING→LOCKED | TRACKING 4/4 → ACQUIRING n/4（冲击环把地标甩出画面时真的掉到 3/4、2/4）→ LOCKED |
| **扫描线 y** | `y = 0.83 − 1.66·min(t/0.90)` | 真实最亮行：`rowpk = argmax_row Σ_x L(x,y)`；标签 `SCAN ROW y=… (max ΣL …)` |
| **雷达扫描角** | `(t·3.2+0.4)·2π` | `ang = spin·tA = 2.2·tA`（星系自转角） |
| **时间码** | `T+ t·4.0` | 改为 `T+%05.2fs  f%03d  tA %.2f`：真实帧时间 + 帧号 + 真实动画时间 tA |
| **REC 闪烁** | `i%20<12` 固定闪 | 换成 **MOTION**：`dL = mean|L_i − L_{i−1}|`（480×270 抽样亮度，相邻帧差）；`dL ≥ 0.4` 显示实心 ● MOTION，否则 ○ STATIC（蓄能时 STATIC） |
| **LOCKED 闪白 / 横幅** | 固定 `t ≥ 0.90` | **真实重新捕获帧** `lock_i`：4 个地标全部 ready 且非 EDGE、且 `tA ≥ 0.5` 的第一帧 → 闪白 `0.80·e^(−((t−t_lock)/0.013)²)`，`t_lock = lock_i/119`；横幅 `LOCK ACQUIRED … LOCKED AT f0xx` 从这一帧开始 |
| 底部 **TRACK 条** | PARTICLE FIELD（跟 SCAN% 走） | `█`×tracked + `░`×(4−tracked) + `n/4 LANDMARKS · LOCK f0xx` |

**三个 shot 的真实锁定帧**（由 truth 自动算出，不是写死的）：

| shot | tracked 时间线（0–119 帧） | lock_i | t_lock |
|---|---|---|---|
| galaxy100m | 0–11:0 → 12–48:4 → 49–57:3 → 58–75:2 → 76:3 → 77–119:4 | **f077** | 0.647 |
| galaxy200m | 0–11:0 → 12–48:4 → 49–55:3 → 56–73:2 → 74–79:3 → 80–119:4 | **f080** | 0.672 |
| galaxy500m | 0–11:0 → 12–47:4 → 48–56:3 → 57–74:2 → 75–119:4 | **f075** | 0.630 |

读法：蓄能（0）→ 展开后被 4/4 跟踪（TRACKING）→ 冲击环把 ARM-2 / HALO 甩出画面（掉到 3/4→2/4 ACQUIRING）→ 它们回画后重新捕获 4/4 → LOCKED + 闪白。

---

## 6. 算例（500m 末帧 · ARM-1，索引 444393635）

```
target  (0.43, −0.0052, −0.53)
t=1 → tA=1, ee=1 → x=0.43, z=−0.53
r = 0.6825 → ff = 1 + 0.5·(1 − 0.6825/1.15) = 1.2033
α = 2.2·1·1.2033 = 2.647 rad
x' =  0.43·cos α + (−0.53)·sin α = −0.6302
z' = −0.43·sin α + (−0.53)·cos α =  0.2621
os = 1 + 0.32·e^(−((1−0.40)/0.24)²) = 1.0006 ;  re ≈ 1
x = −0.6305 , z = 0.2623
yawE = 6°, pitchE = −42°, distE = 2.4, y = −0.0052 − 0.02 = −0.0252
x1 = −0.5993 , z1 = 0.3266 , y2 = 0.1998 , z2 = 0.2596
depth = 2.4 − 0.2596 = 2.1404
sc    = 2540.5 / 2.1404 = 1187.0
sx = 960 + (−0.5993)·1187.0 = 248.6   （JSON: 248.4）
sy = 540 − ( 0.1998)·1187.0 = 302.8   （JSON: 302.4）
→ 标签：x−0.63  z+0.26  r0.68  px 248,302
```
（小数差异来自 JSON 四舍五入与 float32。）

---

## 7. 画面后期特效公式（`post_galaxy_truth.py` / `post_galaxy.py`，非测量）

```
色散：R 通道缩放 1.0016、B 缩放 0.9984（绕 (960,525)）：
      src = (coord − c)/s + c ；G 不动
LOCK 闪白：+ 0.80 · exp( −((t − t_lock)/0.013)² )，t_lock = lock_i/119（真实重新捕获帧；100m=f077 / 200m=f080 / 500m=f075）
光晕：  0.11·exp(−r²/(2·80²)) + 0.05·exp(−r²/(2·260²))（暖色 ×amp）
横向拉丝：exp(−(dy/2.4)²) · exp(−(|dx|/340)^1.7) · 0.30（冷蓝 ×amp）
2 条斜星芒：exp(−(perp/1.8)²) · exp(−(|along|/L)^1.5) · a   (22°: L=310,a=.16；108°: L=190,a=.11)
6 个 ghost：沿 −22° 轴偏移 170/320/480/−140/−280/−420 px，半径 16/26/14/30/46/74 的软圆
amp = 1 + 2.4·exp(−8t)      （开场更亮）
```

---

## 8. 渲染器内部公式（`render/particle_render.cpp`）

```
投影：与 §4 相同（C++ 用 float32；这里是它的数学定义）
蓄能/闪光亮度：
    tf = t − charge
    t < charge : fm = 0.30 + 1.70·(t/charge)³
    t ≥ charge : fm = 1 + flash·exp(−max(0,tf)·8)      (flash = 2.5)
闪烁：tw = 1 − twinkle + twinkle·sin(2π·(3.2·tA + h5))   (twinkle=0.3)
      h5、h1..h4 来自整数哈希：
      v ← v·747796405 + 2891336453
      v ← ((v >> ((v>>28)+4)) ^ v) · 277803737
      v ← (v>>22) ^ v ;  h = (v & 0xFFFFFF)/2^24
粒子 splat：
    size ≤ 1.45 → 1px 双线性（4 次加法）
    size >  1.45 → 高斯核：σ = 0.55·size，rad = ceil(3σ)，w = exp(−(dx²+dy²)/(2σ²))·2
深度衰减：att = (distE/depth)²
bloom：
    对 (exposure·sum) 后 lum 求 k = max(0, lum − bloomThr)/(lum + 1e-4)
    1/4 下采样 → 高斯模糊 → 上采样加回（bloom 强度 × bloom）
色调映射：v' = 1 − exp(−max(0, v)) ；  gamma 1/2.2  → 8bit
```

---

## 9. 验证（预测的 (sx,sy) 是否真的落在亮粒上）

500m 抽帧，预测点周围 13×13 窗口的平均亮度（0–255）vs 帧均值：

| 帧 | 帧均值 | CORE | ARM-1 | ARM-2 | HALO |
|---|---|---|---|---|---|
| f30 (t=0.25) | 53.4 | 255.0 | 223.6 | 230.7 | 241.6 |
| f66 (t=0.55) | 71.2 | 255.0 | 103.9 | 86.9 | EDGE |
| 末帧 (t=1) | 81.4 | 255.0 | 89.1 | 119.4 | 110.0 |

→ 预测点都落在亮粒/亮团上（饱和或显著高于帧均值）。

100m f065 实测遥测（可用于回归对比）：

```
LUMA mean 51.52  p99 253  max 255
SAT>=250 1.83% (37844 px)
CENTROID (959,551)
CORE PEAK px(992,496) L=255
R_GYR 382px   r_half 180px
BANG ee 0.87  os 1.27  ringPeak 2.18
CRC32 0x802C24FD
SIGNAL now 51.5  peak 57.9 @ f119
```

---

## 10. 复现

```powershell
cd "D:\deepseek文件区\粒子涌现"
$PY = "D:\deepseek文件区\粒子涌现\.venv\Scripts\python.exe"

# ① 点云 → 地标每帧真值（x,z,r,sx,sy,on,edge,ready + state + blip a/rr）
& $PY -X utf8 prep\track_landmarks.py --shot galaxy500m        # 100m / 200m / 500m 都可

# ② 真坐标 + 真实遥测 HUD → out\galaxy500m_final.mp4 (+gif+静帧)
& $PY -X utf8 prep\post_galaxy_truth.py --shot galaxy500m

# ③ 重拼模块成片 & 前端
& $PY -X utf8 prep\assemble_film.py --recipe final_all
cd web; node scripts/sync-data.mjs --posters; npm run build
```

---

## 11. 现在还有哪些是「非测量」的

**已经没有了** —— 原先那批「按时间走的 UI 节奏」已全部转成真算/实测（见 §5.6）：

- SCAN% → **TRACK%** = 画面内地标数/4（真实跟踪率）
- 扫描线 → **最亮行** `argmax_row ΣL`
- 雷达扫描角 → **自转角** `spin·tA`
- 时间码 → 帧时间 + `f` + `tA`（都是真实量）
- REC 闪烁 → **MOTION** `dL = mean|L_i−L_{i−1}|`
- LOCKED 闪白/横幅 → 绑定**真实重新捕获帧** `lock_i`（f077 / f080 / f075）

剩下的非测量项只有：**画面特效**（色散、光晕、拉丝、星芒、ghost、闪白幅度 0.80，见 §7）和**参数文本**（`MODE:`、`FLASH 2.5`、`TWINKLE 0.30` 等固定参数说明）。这些属于美术/参数，不是读数。

---

*文件：`粒子涌现_公式说明.md` · 2026-12-19 · 对应代码 `prep/track_landmarks.py`、`prep/post_galaxy_truth.py`、`render/particle_render.cpp`*

---

## 修订记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v1 | 2026-12-19 夜 | 初版：地标选取 / 变换 / 投影 / 遥测（数据流、波形、雷达 blip）/ 算例 / 验证 |
| v2 | 2026-12-20 凌晨 | 收尾：SCAN%→TRACK%、扫描线→最亮行、雷达扫描角→自转角、时间码→f+tA、REC→MOTION、LOCKED 闪白→真实 lock_i；数据流 14→15 行（加 MOTION）；新增 §5.6（含锁定帧表）；§11 重写 |

