import { reactive } from 'vue'

// 拼片器共享状态（首页拼片器 / 制作界面 / 模块库「加入拼片器」共用）
export const store = reactive({
  items: [],          // [{ uid, id, trimStart, trimEnd, speed }]
  transitions: [],    // 长度 = max(0, items.length - 1)
  transition: 0.4,    // 相邻镜头转场时长 s
  fadeIn: 0.5,
  fadeOut: 0.6,
  crf: 17,
  title: '我的拼片 · PARTICLE EMERGENCE',
  defaultTransition: 'fade',
  toast: '',
})

export const STORAGE_KEY = 'pe-builder-v1'
export const DEFAULT_TITLE = '我的拼片 · PARTICLE EMERGENCE'

let uid = 1
let toastTimer = null

export function notify(msg) {
  store.toast = msg
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { store.toast = '' }, 2600)
}

// 一条时间线镜头：裁剪起点 / 终点（源片秒，终点 null=到结尾）、速度
function newItem(id, p = {}) {
  const rawEnd = p.end ?? p.trimEnd
  return {
    uid: uid++,
    id,
    trimStart: Number(p.start ?? p.trimStart) || 0,
    trimEnd: rawEnd == null || rawEnd === '' ? null : Number(rawEnd) || 0,
    speed: Number(p.speed) || 1,
  }
}

export function addModule(id) {
  store.items.push(newItem(id))
  if (store.items.length > 1) store.transitions.push(store.defaultTransition)
}

export function removeAt(i) {
  store.items.splice(i, 1)
  if (store.items.length <= 1) store.transitions = []
  else store.transitions.splice(Math.min(i, store.transitions.length - 1), 1)
}

export function move(i, dir) {
  const j = i + dir
  if (j < 0 || j >= store.items.length) return
  const tmp = store.items[i]
  store.items[i] = store.items[j]
  store.items[j] = tmp
}

export function clearBuilder() {
  store.items = []
  store.transitions = []
}

// 用配方覆盖时间线。recipe.modules 可以是 id 字符串，也可以是 {id} 对象；
// recipe.params[i] = {start, end, speed}（来自制作界面 / 配方 JSON / 预设）。
export function applyRecipe(recipe) {
  const mods = (recipe.modules || []).map((m) => (typeof m === 'string' ? m : m.id)).filter(Boolean)
  const params = Array.isArray(recipe.params) ? recipe.params : []
  store.items = mods.map((id, i) => newItem(id, params[i] || {}))
  const tr = Array.isArray(recipe.transitions) ? recipe.transitions : []
  store.transitions = mods.slice(0, -1).map((_, i) => tr[i] || store.defaultTransition || 'fade')
  const num = (v, d) => (Number.isFinite(Number(v)) && v !== '' && v != null ? Number(v) : d)
  store.transition = num(recipe.transition, 0.4)
  store.fadeIn = num(recipe.fade_in, 0.5)
  store.fadeOut = num(recipe.fade_out, 0.6)
  store.crf = num(recipe.crf, 17)
  if (typeof recipe.title === 'string' && recipe.title.trim()) store.title = recipe.title.trim()
  if (typeof recipe.defaultTransition === 'string' && recipe.defaultTransition) store.defaultTransition = recipe.defaultTransition
}

// 兼容旧调用名
export function loadRecipe(recipe) { applyRecipe(recipe) }

// 把 localStorage / 导入的保存态灌进 store（items 里的 trim 字段补默认值，transitions 补齐长度）
export function hydrateStore(saved) {
  if (!saved || !Array.isArray(saved.items)) return false
  store.items = saved.items.filter((it) => it && it.id).map((it) => newItem(it.id, it))
  const cnt = store.items.length
  const tr = Array.isArray(saved.transitions) ? saved.transitions : []
  store.transitions = Array.from({ length: Math.max(0, cnt - 1) }, (_, i) => tr[i] || store.defaultTransition || 'fade')
  if (typeof saved.transition === 'number') store.transition = saved.transition
  if (typeof saved.fadeIn === 'number') store.fadeIn = saved.fadeIn
  if (typeof saved.fadeOut === 'number') store.fadeOut = saved.fadeOut
  if (typeof saved.crf === 'number') store.crf = saved.crf
  if (typeof saved.title === 'string' && saved.title.trim()) store.title = saved.title
  if (typeof saved.defaultTransition === 'string' && saved.defaultTransition) store.defaultTransition = saved.defaultTransition
  return true
}

export function snapshotStore() {
  return {
    items: store.items.map((it) => ({ ...it })),
    transitions: [...store.transitions],
    transition: store.transition,
    fadeIn: store.fadeIn,
    fadeOut: store.fadeOut,
    crf: store.crf,
    title: store.title,
    defaultTransition: store.defaultTransition,
  }
}

export function saveStore() {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(snapshotStore())) } catch {}
}

export function loadStored() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) return hydrateStore(JSON.parse(raw))
  } catch {}
  return false
}
