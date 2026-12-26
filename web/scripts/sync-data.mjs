// 从 film/modules.json + film/recipes.json + out/*_timeline.json 生成前端数据 src/data.json
// 并（--posters 时）用 ffmpeg 抽每个模块 / 成片的封面图 → web/public/posters/*.jpg
// 用法：node scripts/sync-data.mjs [--posters]
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const WEB = path.resolve(__dirname, '..')
const ROOT = path.resolve(WEB, '..')
const OUT = path.join(ROOT, 'out')
const FILM = path.join(ROOT, 'film')
const POSTERS = path.join(WEB, 'public', 'posters')
const wantPosters = process.argv.includes('--posters')

function findTool(name) {
  try {
    execFileSync(name, ['-version'], { stdio: 'ignore' })
    return name
  } catch {}
  const base = path.join(process.env.LOCALAPPDATA || '', 'Microsoft', 'WinGet', 'Packages')
  if (fs.existsSync(base)) {
    for (const d of fs.readdirSync(base)) {
      if (!d.startsWith('Gyan.FFmpeg')) continue
      const pkg = path.join(base, d)
      for (const sub of fs.readdirSync(pkg)) {
        const exe = path.join(pkg, sub, 'bin', name + '.exe')
        if (fs.existsSync(exe)) return exe
      }
    }
  }
  throw new Error('tool not found: ' + name)
}

function probeDur(ffprobe, file) {
  const r = execFileSync(ffprobe, ['-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1:nk=1', file])
  return Math.round(parseFloat(String(r).trim()) * 100) / 100
}

const EXTRA = {
  card_title: {
    desc: '片头卡：星点冷光 + 辉光标题「粒子涌现」+ HUD 角括号，逐字淡入。',
    particles: null, tags: ['片头', '卡片'],
  },
  card_end: {
    desc: '片尾卡：END OF TRANSMISSION + 数据总结，淡出收束。',
    particles: null, tags: ['片尾', '卡片'],
  },
  people: {
    desc: '《断剑月白》水墨人物 → 逐像素粒子（step=1），2,149,126 粒。原五段之「人物」。',
    particles: 2149126, tags: ['水墨', '像素粒子', '正片'],
  },
  galaxy: {
    desc: '初代星海漩涡：3 条对数螺旋 + 图标 + 弧段流光 + 4 芒亮星，相机缓推 + 尘云汇聚。',
    particles: 20000000, tags: ['星海', '正片', '20M'],
  },
  text: {
    desc: '文字 · 粒子涌现：15M 粒子汇聚成字。原五段之「文字」。',
    particles: 15000000, tags: ['文字', '正片'],
  },
  scenery: {
    desc: '风景 · 雪夜归人：水墨风景 → 逐像素粒子（step=1）。原五段之「风景」。',
    particles: 2149126, tags: ['水墨', '像素粒子', '正片'],
  },
  tree: {
    desc: '暖金光树：灯串 + 顶星 + 飘雪，粒子自下而上涌现。原五段之「光树」。',
    particles: 5000000, tags: ['光树', '正片'],
  },
  galaxy3d: {
    desc: '白点漩涡 + 30 个空心线稿图标（心/星/气泡/播放/加号）+ 60 颗 4 芒亮星 + 4 条斜向光束，差速自转。',
    particles: 20164520, tags: ['星海', '图标', '自转', '20M'],
  },
  galaxy100m_final: {
    desc: '1 亿星海：蓄能 0.4s → 三层冲击环 → 满屏星系 → 色散/光斑 + 雷达数据流 HUD → LOCKED 闪白。HUD 全真算：坐标=4 地标投影；TRACK=画面内地标数/4；LOCK=真实重新捕获帧 f077；扫描行=最亮行；MOTION=帧间亮度差；DATA STREAM/SIGNAL=原始帧实测。',
    particles: 100000000, tags: ['星海', '大爆炸', 'HUD', '真坐标', '真实遥测', '1 亿'],
  },
  galaxy200m_final: {
    desc: '2 亿星海：同 1 亿版，粒子 ×2（单 worker 16 线程，120 帧 17.8 分钟）。HUD 全真算（坐标/TRACK/LOCK f080/扫描行/MOTION/雷达 sweep=自转角）；DATA STREAM 与 SIGNAL 为原始帧实测。',
    particles: 200000000, tags: ['星海', '大爆炸', 'HUD', '真坐标', '真实遥测', '2 亿'],
  },
  galaxy500m_final: {
    desc: '5 亿星海：mmap 渲染 + memmap 流式生成，点云 8.85GB；2×8 线程 29.4 分钟渲完 120 帧。HUD 全真算：x/z/r/px、6 blip、TRACK、LOCK f075、最亮行扫描线、MOTION、数据流与 SIGNAL 波形全部来自真实测量。',
    particles: 500000000, tags: ['星海', '大爆炸', 'HUD', '真坐标', '真实遥测', '5 亿'],
  },
  text3d_orbit: {
    desc: '3D 立体字：挤出字块（前后表面 + 26 层侧壁 + 副标题 + 线），±30° 环绕。',
    particles: 1196042, tags: ['文字', '3D', '环绕'],
  },
  poster3d: {
    desc: '2.5D 海报立牌：卡芙卡海报 → MiDaS 深度估计 → 分层视差。',
    particles: 2077280, tags: ['海报', '2.5D', 'MiDaS'],
  },
  butterfly3d: {
    desc: '3D 粒子蝴蝶：翅面青→蓝→紫渐变 + 翅脉/网纹/轮廓 + 身体/触角/光晕；扇翅 ±29° 2.2Hz；HUD 扫描。',
    particles: 5877855, tags: ['蝴蝶', '扇翅', 'HUD'],
  },
  tree3d_turntable: {
    desc: '暖金光树 360° 匀速转台，150 帧 / 5.0s。',
    particles: 5000000, tags: ['光树', '转台', '360°'],
  },
  milkyway_mini: {
    desc: '写实版缩小的银河系（v2）：100,000,000 粒；金橙棒/核球 + 4 条主旋臂（更窄、明暗成团）+ 解析式暗尘带（反投影到银盘） + OB 星团 + HII 红点 + 球状星团 + 银晕 + 大小麦哲伦云；直径占画面 ~65%；gather 涌现 + 自转 + 相机轻环绕 + 调色。',
    particles: 100000000, tags: ['银河系', '写实', '棒旋', '暗尘带', '100M'],
  },
  ngc1300_particles: {
    desc: 'NGC 1300 · 2 亿粒子「复刻」· 放大慢转版 v5：6.0s / 180 帧；无 gather 开头（第 0 帧即成形）；相机推近（dist 2.45→2.44，星系直径 ~1500px，占画面 ~78%）；像行星一样慢转（spin .82 / diff .06 → 6s 约转 20°，角速度再慢 1.5×）；相机几乎不动（yaw ±2° / pitch −66→−64°）；亮星三级 5%/1.5%/0.3%、twinkle 0.42、3D 厚度、银晕 250 万、球状星团、4 芒星芒。',
    particles: 200000000, tags: ['NGC 1300', '哈勃', '复刻', '慢转', '放大', '6s', '星粒', '2亿'],
  },
  whale_particle: {
    desc: '把 AI 鲸鱼首帧整幅粒子化（1600 万粒），再用原视频的稠密光流逐帧推动粒子 —— 像原视频那样游 / 漂。v2：鲸鱼 + 金色粒子带区域（第 0 帧亮蓝/金阈值 → 连通域去星点 → 闭运算 → 膨胀 → 高斯羽化，约 12.8% 画面）用 Farneback 稠密光流（960×540，灰帧模糊 2.0 + 窗口 27 + 光流平滑 2.6 + 3 帧时间平滑）累积位移；背景用每帧稳健拟合的仿射流（M·p+t，约 6.9 万背景采样点，inlier 96%）累积；星尘/bokeh 一律走背景仿射。粒子位置 = 基础位置 + w·稠密位移 + (1-w)·仿射位移；颜色取原视频对应帧在粒子新位置的像素色（相对第 0 帧比例修正）；twinkle 0.26；相机固定（dist 3.6 与生成器对齐）；曝光 0.36 / bloom 0.03 / thresh 0.9 / ambient 0.0008,0.0016,0.003；30fps · 120 帧 · 4.0s。动作验证：粒子 t=2.4s 帧与原视频各时刻的亮度相关性 t=2.0 0.779 最高（t=1.0 0.686 / t=3.0 0.749 / t=3.9 0.738）；平均亮度 0.146（原视频 0.174）。',
    particles: 16000000, tags: ['鲸鱼', 'AI 首帧', '光流驱动', '原视频动作', '背景仿射', '粒子化', '原片颜色', '1600万'],
  },
  whale_maid_hiphop_blue: {
    desc: '鲸鱼娘 3D 街舞：Hunyuan3D 鲸鱼娘 → 自研 71 骨（65 Mixamo 同构含 10 指×4 节 + 5 节鲸尾）→ Mixamo Hip Hop Dancing 逐帧重定向 → 语义权重 LBS 蒙皮 → 1 亿粒子渲染（蓝调）。',
    particles: 100000000, tags: ['鲸鱼娘', '3D', '街舞', 'Mixamo', '1 亿', '蒙皮'],
  },
  whale_maid_3d_pixel7x: {
    desc: '鲸鱼娘 3D 街舞 · 像素粒子 7× 版（v2）：每粒按 7× 像素格着色，保留角色轮廓；71 骨重定向 + LBS 蒙皮。',
    particles: null, tags: ['鲸鱼娘', '3D', '街舞', '像素粒子', '7×'],
  },
  whale_maid_highprojtex_pixel7x: {
    desc: '鲸鱼娘 3D 街舞 · 高模投影贴图 + 像素 7×（修过边缘）：用高模贴图投影给低模补色，再按 7× 像素粒子渲染。',
    particles: null, tags: ['鲸鱼娘', '3D', '街舞', '投影贴图', '像素粒子', '7×'],
  },
  whale_maid_jimeng_char7x: {
    desc: '鲸鱼娘 2D 街舞（即梦角色视频）：DeepLab 人物抠像 + 96 帧时序中值背景板修边 → 每像素 7 粒 + 散尘合拢片头 v3。',
    particles: null, tags: ['鲸鱼娘', '2D', '街舞', '即梦', '抠像', '合拢片头'],
  },
}

const KIND_LABEL = { card: '片头 / 片尾卡', '2D': '2D 粒子', '3D': '3D 粒子', 'AI': 'AI 生成' }
const KIND_COLOR = { card: '#8b93a8', '2D': '#ffb26b', '3D': '#7ee7ef', 'AI': '#a9c7d6' }
// modules.json 里写的是 "3D 粒子" / "2D 像素" / "2D 粒子" / "card" → 归一化成 3D / 2D / card 供筛选与配色
const normKind = (raw) => { const s = String(raw || ''); if (s.startsWith('3D')) return '3D'; if (s.startsWith('2D')) return '2D'; if (s.includes('AI')) return 'AI'; return 'card' }

const reg = JSON.parse(fs.readFileSync(path.join(FILM, 'modules.json'), 'utf8'))
const rec = JSON.parse(fs.readFileSync(path.join(FILM, 'recipes.json'), 'utf8'))
const ffprobe = findTool('ffprobe')
const ffmpeg = findTool('ffmpeg')

const modules = []
for (const [id, m] of Object.entries(reg.modules)) {
  const file = path.join(OUT, m.file)
  if (!fs.existsSync(file)) { console.warn('missing module file:', m.file); continue }
  const dur = probeDur(ffprobe, file)
  const ex = EXTRA[id] || {}
  const kind = normKind(m.kind)
  modules.push({
    id, title: m.title, file: m.file, kind,
    kindLabel: kind === 'card' ? KIND_LABEL.card : (m.kind || KIND_LABEL[kind]),
    color: KIND_COLOR[kind] || '#7ee7ef', at: m.at ?? 1.5, dur,
    desc: ex.desc || '', particles: ex.particles ?? null, tags: ex.tags || [],
    poster: `posters/${id}.jpg`,
  })
}

const recipes = []
for (const [id, r] of Object.entries(rec.recipes)) {
  const tlp = path.join(OUT, id + '_timeline.json')
  const tl = JSON.parse(fs.readFileSync(tlp, 'utf8'))
  const file = path.join(OUT, id + '.mp4')
  if (!fs.existsSync(file)) { console.warn('missing film:', id); continue }
  const dur = probeDur(ffprobe, file)
  recipes.push({
    id, title: r.title, note: r.note || '', file: id + '.mp4', dur,
    modules: tl.modules.map((m, i) => ({
      id: m.id, title: m.title, file: m.file, start: m.start, dur: m.dur, end: m.end,
      kind: normKind((reg.modules[m.id] || {}).kind), transition: i < tl.transitions.length ? tl.transitions[i] : null,
    })),
    transitions: tl.transitions, transition: tl.transition, fade_in: tl.fade_in, fade_out: tl.fade_out,
    poster: `posters/recipe_${id}.jpg`,
    posterAt: id === 'final_3d' ? 5.6 : id === 'final_all' ? 8.6 : 5.6,
    contact: `../out/${id}_contact.png`,
  })
}

if (wantPosters) {
  fs.mkdirSync(POSTERS, { recursive: true })
  for (const m of modules) {
    const at = Math.min(Math.max(0.05, m.at), Math.max(0.05, m.dur - 0.1))
    const outp = path.join(POSTERS, m.id + '.jpg')
    execFileSync(ffmpeg, ['-y', '-ss', at.toFixed(2), '-i', path.join(OUT, m.file), '-frames:v', '1',
      '-vf', 'scale=960:-2', '-q:v', '3', outp], { stdio: 'ignore' })
  }
  for (const r of recipes) {
    const outp = path.join(POSTERS, 'recipe_' + r.id + '.jpg')
    execFileSync(ffmpeg, ['-y', '-ss', r.posterAt.toFixed(2), '-i', path.join(OUT, r.file), '-frames:v', '1',
      '-vf', 'scale=960:-2', '-q:v', '3', outp], { stdio: 'ignore' })
  }
  console.log('posters →', POSTERS)
}

const data = {
  generatedAt: new Date().toISOString().slice(0, 19).replace('T', ' '),
  stats: {
    modules: modules.length,
    recipes: recipes.length,
    maxParticles: Math.max(...modules.map(m => m.particles || 0)),
    totalParticlesAcross: modules.reduce((s, m) => s + (m.particles || 0), 0),
    resolution: '1920 × 1080', fps: 30,
  },
  transitions: ['fade', 'fadeblack', 'dissolve', 'smoothleft', 'smoothright', 'circleopen', 'circleclose', 'radial', 'wipeleft', 'wiperight', 'pixelize'],
  modules,
  recipes,
}
fs.mkdirSync(path.join(WEB, 'src'), { recursive: true })
fs.writeFileSync(path.join(WEB, 'src', 'data.json'), JSON.stringify(data, null, 1), 'utf8')
console.log(`data.json → ${modules.length} modules, ${recipes.length} recipes`)
