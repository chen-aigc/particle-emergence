<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { appData as data, refreshData } from '../api.js'
import {
  store, addModule, removeAt, move, clearBuilder, loadRecipe, applyRecipe, notify,
  loadStored, saveStore, DEFAULT_TITLE,
} from '../store.js'

const trList = computed(() => data.transitions || [])
const allModules = computed(() => data.modules || [])
const modMap = computed(() => Object.fromEntries(allModules.value.map((m) => [m.id, m])))
const previewId = ref('galaxy500m_final')    // 正在预览的素材模块 id
const viewingResult = ref(false)             // 预览区看的是后端成片？
const resultJob = ref(null)                  // 预览区正在播的那条成片任务
const presetUsed = ref('blank')
const selUid = ref(null)                     // 选中的时间线镜头（uid）；同一模块出现多次也能分清

const used = (id) => store.items.filter((x) => x.id === id).length
const n = computed(() => store.items.length)

// ---------------- 素材库：搜索 + 分类 ----------------
const libQ = ref('')
const libKind = ref('all')
const libKinds = [
  { k: 'all', label: '全部' }, { k: '3D', label: '3D' }, { k: '2D', label: '2D' },
  { k: 'card', label: '片头片尾' }, { k: 'AI', label: 'AI' },
]
const kindCount = (k) => (k === 'all' ? allModules.value.length : allModules.value.filter((m) => m.kind === k).length)
const libList = computed(() => {
  const kw = libQ.value.trim().toLowerCase()
  return allModules.value.filter((m) => {
    if (libKind.value !== 'all' && m.kind !== libKind.value) return false
    if (!kw) return true
    const hay = ((m.title || '') + ' ' + m.id + ' ' + (m.kindLabel || '') + ' ' + (m.tags || []).join(' ') + ' ' + (m.desc || '')).toLowerCase()
    return hay.includes(kw)
  })
})

// ---------------- 时间线：裁剪 + 变速 ----------------
// 每个镜头的有效时长：裁剪掉头尾再按速度缩放（没动过 = 源片时长）
const effDur = (it, m) => {
  if (!m) return 0
  const st = Math.max(0, Math.min(Number(it.trimStart) || 0, Math.max(0, m.dur - 0.05)))
  const enRaw = it.trimEnd
  const en = enRaw == null || enRaw === '' ? m.dur : Math.max(st + 0.05, Math.min(Number(enRaw) || m.dur, m.dur))
  const sp = Math.max(0.25, Math.min(4, Number(it.speed) || 1))
  return (en - st) / sp
}
const rows = computed(() => store.items.map((it) => {
  const m = modMap.value[it.id]
  return { uid: it.uid, id: it.id, it, m, eff: m ? effDur(it, m) : 0 }
}))
const missingIds = computed(() => [...new Set(rows.value.filter((r) => !r.m).map((r) => r.id))])
const totalDur = computed(() => {
  if (!n.value) return 0
  const s = rows.value.reduce((a, r) => a + (r.eff || 0), 0)
  return Math.max(0, s - Math.max(0, n.value - 1) * (Number(store.transition) || 0))
})
// 终点输入留空 = 整段到结尾（null）；否则存成秒数
function setTrimEnd(r, e) {
  const v = e.target.value
  r.it.trimEnd = v === '' ? null : Number(v)
}
function resetClip(r) { r.it.trimStart = 0; r.it.trimEnd = null; r.it.speed = 1 }
function setGap(i, e) { store.transitions[i] = e.target.value }
function applyDefaultTransition() {
  store.transitions = Array.from({ length: Math.max(0, n.value - 1) }, () => store.defaultTransition)
  notify('已把全部转场设为 ' + store.defaultTransition)
}

const recipeObj = computed(() => ({
  name: 'my_cut',
  title: (store.title || '').trim() || DEFAULT_TITLE,
  modules: store.items.map((x) => x.id),
  transitions: Array.from({ length: Math.max(0, n.value - 1) }, (_, i) => store.transitions[i] || store.defaultTransition || 'fade'),
  transition: Number(store.transition),
  fade_in: Number(store.fadeIn),
  fade_out: Number(store.fadeOut),
  crf: Number(store.crf),
  params: store.items.map((it) => ({
    start: Number(it.trimStart) || 0,
    end: it.trimEnd == null || it.trimEnd === '' ? null : Number(it.trimEnd),
    speed: Number(it.speed) || 1,
  })),
}))

// ---------------- 预览 ----------------
const previewMod = computed(() => modMap.value[previewId.value] || allModules.value[0])
const showingResult = computed(() => viewingResult.value && !!resultJob.value?.url)
const previewSrc = computed(() => (showingResult.value ? resultJob.value.url : (previewMod.value ? '/media/' + previewMod.value.file : '')))
const previewPoster = computed(() => (showingResult.value ? '' : (previewMod.value?.poster ? '/' + previewMod.value.poster : '')))
const previewTitle = computed(() => (showingResult.value ? '后端成片 · ' + resultJob.value.id : (previewMod.value?.title || '')))
const previewMeta = computed(() => {
  if (showingResult.value) {
    const j = resultJob.value
    return [j.title || '', j.type === 'ai' ? 'AI 生成' : '拼片', j.size_mb ? j.size_mb + ' MB' : '', j.elapsed != null ? j.elapsed + 's' : ''].filter(Boolean).join(' · ')
  }
  return previewMod.value ? `${previewMod.value.kindLabel} · ${previewMod.value.dur?.toFixed(1)}s` : ''
})

function pickRow(r) { selUid.value = r.uid; previewId.value = r.id; viewingResult.value = false }
function lookModule(m) { previewId.value = m.id; viewingResult.value = false }
function add(id) {
  addModule(id)
  const last = store.items[store.items.length - 1]
  selUid.value = last?.uid ?? null
  previewId.value = id; viewingResult.value = false; presetUsed.value = ''
  notify('＋ ' + (modMap.value[id]?.title || id))
}
function removeRow(i, r) {
  removeAt(i)
  if (selUid.value === r.uid) selUid.value = null
  notify('已移除')
}
function moveRow(i, dir) { move(i, dir); selUid.value = store.items[i + dir]?.uid ?? selUid.value }
function clearAll() { clearBuilder(); selUid.value = null; presetUsed.value = 'blank'; viewingResult.value = false; notify('已清空') }
function startBlank() { clearBuilder(); selUid.value = null; presetUsed.value = 'blank'; viewingResult.value = false; previewId.value = 'galaxy500m_final'; notify('空白项目') }
function preset(id) {
  let r = data.recipes.find((x) => x.id === id)
  if (!r) r = userPresets.value.find((x) => x.id === id)?.recipe
  if (!r) return
  loadRecipe(r)
  presetUsed.value = id; viewingResult.value = false
  selUid.value = store.items[0]?.uid ?? null
  if (store.items.length) previewId.value = store.items[0].id
  notify('已载入：' + (r.title || id))
}

// ---------------- 我的预设（localStorage） ----------------
const userPresets = ref([])   // [{ id, name, recipe }]
const presetName = ref('')
function loadUserPresets() {
  try { const raw = localStorage.getItem('pe-presets-v1'); if (raw) { const a = JSON.parse(raw); if (Array.isArray(a)) userPresets.value = a } } catch {}
}
function saveUserPresets() { try { localStorage.setItem('pe-presets-v1', JSON.stringify(userPresets.value)) } catch {} }
function savePreset() {
  if (!n.value) return notify('时间线是空的，先加镜头')
  const name = presetName.value.trim() || ('我的预设 ' + (userPresets.value.length + 1))
  const recipe = JSON.parse(JSON.stringify(recipeObj.value))
  recipe.name = 'user_preset'
  recipe.title = name
  const item = { id: 'u_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5), name, recipe }
  userPresets.value.push(item); presetName.value = ''
  saveUserPresets(); presetUsed.value = item.id
  notify('已存为预设：' + name)
}
function removePreset(id) {
  userPresets.value = userPresets.value.filter((x) => x.id !== id)
  saveUserPresets()
  if (presetUsed.value === id) presetUsed.value = 'blank'
  notify('已删除预设')
}

// ---------------- 后端任务 ----------------
const backend = ref(false)
const job = ref(null)        // 当前查看的任务
const jobs = ref([])         // 任务历史
const submitting = ref(false)
let pollTimer = null

async function checkBackend() { try { backend.value = (await fetch('/api/health', { cache: 'no-store' })).ok } catch { backend.value = false } }
async function refreshJobs() {
  try { const r = await fetch('/api/jobs?limit=30', { cache: 'no-store' }); if (r.ok) jobs.value = (await r.json()).jobs || [] } catch {}
}
function stopPoll() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } }
function previewJobResult(j) {
  if (!j || !j.url) return
  job.value = j; resultJob.value = j; viewingResult.value = true
}
function pollJob(id) {
  stopPoll()
  pollTimer = setInterval(async () => {
    try {
      const r = await fetch('/api/jobs/' + encodeURIComponent(id), { cache: 'no-store' })
      if (!r.ok) return
      const j = await r.json()
      const current = job.value && job.value.id === j.id
      if (current) {
        job.value = j
        if (j.status === 'done' && j.url) { resultJob.value = j; viewingResult.value = true }
        if (['failed', 'cancelled'].includes(j.status)) viewingResult.value = false
      }
      if (['done', 'failed', 'cancelled'].includes(j.status)) {
        stopPoll()
        refreshJobs()
        if (j.status === 'done') refreshData()
      }
    } catch {}
  }, 1000)
}
async function renderNow() {
  if (!n.value) return notify('时间线是空的，先加镜头')
  if (missingIds.value.length) return notify('有素材已不存在：' + missingIds.value.join('、') + '（请先移除）')
  if (submitting.value) return
  submitting.value = true; viewingResult.value = false
  try {
    const r = await fetch('/api/jobs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ type: 'assemble', recipe: recipeObj.value }) })
    if (!r.ok) throw new Error((await r.text()).slice(0, 200))
    const j = await r.json()
    job.value = j; backend.value = true
    notify('已提交：' + j.id)
    pollJob(j.id); refreshJobs()
  } catch (e) {
    notify('提交失败（后端没起？）')
    backend.value = false
  } finally { submitting.value = false }
}
async function cancelJob() {
  if (!job.value) return
  try {
    const r = await fetch('/api/jobs/' + encodeURIComponent(job.value.id), { method: 'DELETE' })
    if (r.ok) { const j = await r.json(); if (job.value && job.value.id === j.id) job.value = j; refreshJobs() }
  } catch {}
}
function showJob(j) {
  job.value = j
  if (j.status === 'done' && j.url) { resultJob.value = j; viewingResult.value = true }
  else viewingResult.value = false
  if (j.status === 'queued' || j.status === 'running') pollJob(j.id)
}
const statusLabel = (j) => ({ queued: '排队', running: '执行中', done: '完成', failed: '失败', cancelled: '已取消' }[j.status] || j.status)
const progress = (j) => {
  if (j.status === 'done' || j.status === 'failed' || j.status === 'cancelled') return 100
  if (j.status === 'queued') return 4
  if (j.type === 'ai') return (j.stage || '').includes('视频') ? 72 : (j.stage || '').includes('图') ? 30 : 45
  if (j.stage && j.stage.includes('编码')) return 55
  if (j.stage && j.stage.includes('写时间线')) return 90
  return 22
}

// ---------------- AI 生成镜头（即梦 Seedream 文生图 → Seedance 4s 图生视频） ----------------
const aiPrompt = ref('')
const aiMotion = ref('')
const aiJob = ref(null)
const aiBusy = ref(false)
let aiTimer = null
const aiProgress = computed(() => {
  const j = aiJob.value
  if (!j) return 0
  if (['done', 'failed', 'cancelled'].includes(j.status)) return 100
  return (j.stage || '').includes('视频') ? 72 : (j.stage || '').includes('图') ? 30 : 45
})
function stopAiPoll() { if (aiTimer) { clearInterval(aiTimer); aiTimer = null } }
function pollAi(id) {
  stopAiPoll()
  aiTimer = setInterval(async () => {
    try {
      const r = await fetch('/api/jobs/' + encodeURIComponent(id), { cache: 'no-store' })
      if (!r.ok) return
      const j = await r.json()
      aiJob.value = j
      if (j.status === 'done' && j.module) {
        stopAiPoll(); aiBusy.value = false
        await refreshData()
        refreshJobs()
        addModule(j.module.id)
        const last = store.items[store.items.length - 1]
        selUid.value = last?.uid ?? null
        previewId.value = j.module.id; viewingResult.value = false; presetUsed.value = ''
        notify('AI 镜头已生成并加入时间线')
      } else if (['failed', 'cancelled'].includes(j.status)) {
        stopAiPoll(); aiBusy.value = false
        refreshJobs()
      }
    } catch {}
  }, 2000)
}
async function aiCreate() {
  if (!aiPrompt.value.trim() || aiBusy.value) return
  aiBusy.value = true; aiJob.value = null
  try {
    const r = await fetch('/api/jobs', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'ai', prompt: aiPrompt.value, motion: aiMotion.value, ark: arkPayload() }),
    })
    if (!r.ok) throw new Error((await r.text()).slice(0, 160))
    const j = await r.json()
    aiJob.value = j; notify('AI 开始生成…'); pollAi(j.id); refreshJobs()
  } catch (e) { aiBusy.value = false; notify('AI 提交失败（后端没起 / 没配 Key？）') }
}

// ---------------- 配方 JSON：始终显示、可直接编辑（改完点「应用到时间线」） ----------------
const jsonDraft = ref(JSON.stringify(recipeObj.value, null, 2))
const jsonDirty = ref(false)   // 用户手动改过、还没应用
const jsonErr = ref('')
const clampNum = (v, lo, hi, d) => {
  const x = Number(v)
  if (v === '' || v == null || !Number.isFinite(x)) return d
  return Math.max(lo, Math.min(hi, x))
}
function markJsonDirty() { jsonDirty.value = true; jsonErr.value = '' }
function resetJson() {
  jsonDraft.value = JSON.stringify(recipeObj.value, null, 2)
  jsonDirty.value = false; jsonErr.value = ''
  notify('已按当前时间线重置 JSON')
}
// 没手动改过时，时间线 / 参数一变，JSON 自动跟着变；手动改过则保留你的文本
watch(recipeObj, (v) => { if (!jsonDirty.value) jsonDraft.value = JSON.stringify(v, null, 2) }, { deep: true })
// 实时校验（只做提示，不阻止编辑）
const jsonCheck = computed(() => {
  try {
    const r = JSON.parse(jsonDraft.value)
    if (!r || typeof r !== 'object' || Array.isArray(r)) return { ok: false, msg: '需要一个 JSON 对象' }
    if (!Array.isArray(r.modules) || !r.modules.length) return { ok: false, msg: 'modules 不能为空（至少 1 个镜头）' }
    const ids = r.modules.map((m) => (typeof m === 'string' ? m : (m && m.id)))
    const bad = ids.filter((id) => !modMap.value[id])
    if (bad.length) return { ok: false, msg: '未知模块：' + bad.join('、') }
    if (Array.isArray(r.params) && r.params.length && r.params.length !== ids.length) return { ok: false, msg: 'params 数量要等于 modules 数量（' + ids.length + '）' }
    return { ok: true, msg: 'JSON 有效 · ' + ids.length + ' 个镜头 · ' + Math.max(0, ids.length - 1) + ' 处转场' + (jsonDirty.value ? ' · 未应用' : ' · 与时间线一致') }
  } catch (e) { return { ok: false, msg: 'JSON 语法错误：' + (e.message || e) } }
})
// 把任意来源的配方对象（JSON 文本框 / AI 助手）校验、收敛并应用到时间线
function normalizeAndApply(r) {
  if (!r || typeof r !== 'object' || Array.isArray(r)) throw new Error('需要是一个 JSON 对象')
  if (!Array.isArray(r.modules) || !r.modules.length) throw new Error('modules 不能为空')
  const ids = r.modules.map((m) => (typeof m === 'string' ? m : (m && m.id)))
  const bad = ids.filter((id) => !modMap.value[id])
  if (bad.length) throw new Error('未知模块：' + bad.join('、'))
  const params = Array.isArray(r.params) ? r.params : []
  if (params.length && params.length !== ids.length) throw new Error('params 数量（' + params.length + '）要等于 modules 数量（' + ids.length + '）')
  const trs = Array.isArray(r.transitions) ? r.transitions : []
  const allowed = trList.value
  const clean = {
    name: typeof r.name === 'string' ? r.name : 'my_cut',
    modules: ids,
    transitions: ids.slice(0, -1).map((_, i) => (allowed.includes(trs[i]) ? trs[i] : (allowed[0] || 'fade'))),
    transition: clampNum(r.transition, 0, 1.5, 0.4),
    fade_in: clampNum(r.fade_in, 0, 3, 0.5),
    fade_out: clampNum(r.fade_out, 0, 3, 0.6),
    crf: Math.round(clampNum(r.crf, 12, 26, 17)),
    params: ids.map((_, i) => {
      const p = (params[i] && typeof params[i] === 'object') ? params[i] : {}
      const st = Math.max(0, Number(p.start) || 0)
      const en = p.end == null || p.end === '' ? null : Math.max(0, Number(p.end) || 0)
      return { start: st, end: en != null && en <= st ? null : en, speed: clampNum(p.speed, 0.25, 4, 1) }
    }),
  }
  if (typeof r.title === 'string' && r.title.trim()) clean.title = r.title.trim()
  applyRecipe(clean)
  presetUsed.value = 'custom'
  selUid.value = store.items[0]?.uid ?? null
  if (store.items.length) previewId.value = store.items[0].id
  viewingResult.value = false
  jsonDirty.value = false
  jsonErr.value = ''
  jsonDraft.value = JSON.stringify(recipeObj.value, null, 2)
  return clean
}
function applyJson() {
  jsonErr.value = ''
  try {
    let r
    try { r = JSON.parse(jsonDraft.value) } catch (e) { throw new Error('不是合法 JSON：' + e.message) }
    normalizeAndApply(r)
    notify('已按 JSON 更新时间线')
  } catch (e) { jsonErr.value = e.message || String(e) }
}
async function copyJson() {
  try { await navigator.clipboard.writeText(jsonDraft.value || JSON.stringify(recipeObj.value, null, 2)); notify('已复制 JSON') }
  catch { notify('复制失败，请手动选择复制') }
}
function downloadJson() {
  const text = jsonDraft.value || JSON.stringify(recipeObj.value, null, 2)
  const safe = ((store.title || 'my_cut').replace(/[\\/:*?"<>|\s]+/g, '_')).slice(0, 40) || 'my_cut'
  const blob = new Blob([text], { type: 'application/json;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob); a.download = safe + '.json'
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
  notify('已下载配方 JSON')
}

// ---------------- AI 助手（DeepSeek 接入）：说一句话 → 直接改时间线 ----------------
const chatMsgs = ref([])      // [{ role:'user'|'assistant', content, recipe?, ai_clip?, applied?, appliedInfo?, error? }]
const chatInput = ref('')
const chatBusy = ref(false)
const chatBox = ref(null)
const quickAsks = [
  '帮我配一条 12 秒左右的片子：片头 + 星海 + 文字 + 片尾，转场柔和一点',
  '保持镜头不变，把整体节奏加快一点',
  '把片尾收短一点，淡出再慢一些',
  '素材库现在有哪些镜头可以用？',
]
function scrollChat() { nextTick(() => { const el = chatBox.value; if (el) el.scrollTop = el.scrollHeight }) }
function applyAssistantMsg(msg) {
  if (!msg || !msg.recipe) return
  try {
    normalizeAndApply(msg.recipe)
    msg.applied = true
    msg.appliedInfo = '已应用到时间线 · ' + store.items.length + ' 个镜头 · 约 ' + totalDur.value.toFixed(1) + 's'
    notify('AI 助手已更新时间线')
  } catch (e) {
    msg.applied = false
    msg.appliedInfo = '应用失败：' + (e.message || e)
    notify('AI 方案应用失败：' + (e.message || e))
  }
}
function genFromAssistant(msg) {
  if (!msg || !msg.ai_clip || aiBusy.value) return
  aiPrompt.value = msg.ai_clip.prompt || ''
  aiMotion.value = msg.ai_clip.motion || ''
  aiCreate()
}
async function askAssistant(presetText) {
  const text = (typeof presetText === 'string' ? presetText : chatInput.value).trim()
  if (!text || chatBusy.value) return
  chatInput.value = ''
  chatMsgs.value.push({ role: 'user', content: text })
  scrollChat()
  chatBusy.value = true
  try {
    const history = chatMsgs.value.slice(0, -1).filter((m) => !m.error).slice(-12).map((m) => ({ role: m.role, content: m.content }))
    const r = await fetch('/api/assistant', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, history, recipe: recipeObj.value, llm: llmPayload() }),
    })
    if (!r.ok) {
      let msgText = 'HTTP ' + r.status
      try { const d = await r.json(); msgText = d.detail || msgText } catch {}
      throw new Error(msgText)
    }
    const d = await r.json()
    chatMsgs.value.push({ role: 'assistant', content: d.reply || '（没有回复）', recipe: d.recipe || null, ai_clip: d.ai_clip || null, render: !!d.render, applied: false, appliedInfo: '' })
    // 取 reactive 代理再改 applied/appliedInfo，保证界面一定跟着更新
    const msg = chatMsgs.value[chatMsgs.value.length - 1]
    if (msg.recipe) applyAssistantMsg(msg)
    // 用户明确让「直接出片」时：自动提交拼片渲染（render=true）；没让出片不会走到这里
    if (msg.render) {
      if (!store.items.length) notify('时间线是空的，没提交渲染')
      else if (!msg.recipe || msg.applied) {
        renderNow()
        if (msg.recipe && msg.applied) msg.appliedInfo += ' · 已提交渲染'
        else notify('AI 已提交渲染')
      }
    }
    scrollChat()
  } catch (e) {
    chatMsgs.value.push({ role: 'assistant', content: '调用失败：' + (e.message || e), error: true })
    scrollChat()
  } finally { chatBusy.value = false }
}
function clearChat() { if (chatBusy.value) return; chatMsgs.value = [] }

// ---------------- 自带 AI（BYOK）：访客可以填自己的 Key，只存在这台浏览器里 ----------------
const AI_CFG_KEY = 'pe-ai-v1'
const aiCfg = ref({
  chat: { api_key: '', base_url: '', model: '' },              // 对话 AI（OpenAI 兼容）：制作助手用
  ark: { api_key: '', base_url: '', image_model: '', video_model: '' },  // AI 镜头：火山方舟
})
const showAiCfg = ref(false)
const chatPresets = [
  { name: 'DeepSeek', base: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
  { name: '通义千问', base: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
  { name: 'Kimi', base: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k' },
  { name: '智谱 GLM', base: 'https://open.bigmodel.cn/api/paas/v4', model: 'glm-4-flash' },
  { name: '本地 Ollama', base: 'http://127.0.0.1:11434/v1', model: 'qwen2.5:7b' },
]
function loadAiCfg() {
  try {
    const raw = localStorage.getItem(AI_CFG_KEY)
    if (!raw) return
    const s = JSON.parse(raw)
    if (s && typeof s === 'object') {
      aiCfg.value = { chat: { ...aiCfg.value.chat, ...(s.chat || {}) }, ark: { ...aiCfg.value.ark, ...(s.ark || {}) } }
    }
  } catch {}
}
function saveAiCfg() { try { localStorage.setItem(AI_CFG_KEY, JSON.stringify(aiCfg.value)) } catch {} }
function clearAiCfg() {
  aiCfg.value = { chat: { api_key: '', base_url: '', model: '' }, ark: { api_key: '', base_url: '', image_model: '', video_model: '' } }
  try { localStorage.removeItem(AI_CFG_KEY) } catch {}
  notify('已清除自带 Key，改用后端默认配置')
}
function useChatPreset(p) { aiCfg.value.chat.base_url = p.base; aiCfg.value.chat.model = p.model }
const ownChat = computed(() => !!String(aiCfg.value.chat.api_key || '').trim())
const ownArk = computed(() => !!String(aiCfg.value.ark.api_key || '').trim())
const llmPayload = () => (ownChat.value ? {
  api_key: String(aiCfg.value.chat.api_key).trim(),
  base_url: String(aiCfg.value.chat.base_url || '').trim(),
  model: String(aiCfg.value.chat.model || '').trim(),
} : null)
const arkPayload = () => (ownArk.value ? {
  api_key: String(aiCfg.value.ark.api_key).trim(),
  base_url: String(aiCfg.value.ark.base_url || '').trim(),
  image_model: String(aiCfg.value.ark.image_model || '').trim(),
  video_model: String(aiCfg.value.ark.video_model || '').trim(),
} : null)
watch(aiCfg, saveAiCfg, { deep: true })

onMounted(async () => {
  // 只有 store 为空时才从本地恢复：首页「载入拼片器」/ ?preset= 刚写入的内容不会被旧缓存盖掉
  if (!store.items.length) loadStored()
  const ts = trList.value
  if (ts.length && !ts.includes(store.defaultTransition)) store.defaultTransition = ts[0]
  store.transitions = Array.from({ length: Math.max(0, store.items.length - 1) }, (_, i) => (ts.includes(store.transitions[i]) ? store.transitions[i] : (store.defaultTransition || 'fade')))
  loadUserPresets()
  loadAiCfg()
  if (!store.items.length) presetUsed.value = 'blank'
  selUid.value = store.items[0]?.uid ?? null
  if (store.items.length) previewId.value = store.items[0].id
  checkBackend(); await refreshJobs()
  if (jobs.value.length) job.value = jobs.value[0]
})
watch(
  () => [store.items, store.transitions, store.transition, store.fadeIn, store.fadeOut, store.crf, store.title, store.defaultTransition],
  () => saveStore(),
  { deep: true }
)
onUnmounted(() => { stopPoll(); stopAiPoll() })
</script>

<template>
  <section class="maker container">
    <div class="m-top">
      <h1 class="m-title">制作界面</h1>
      <div class="m-top-r">
        <span class="m-net" :class="{ on: backend }"><i></i>{{ backend ? '后端在线' : '后端离线' }}</span>
        <button class="m-btn" @click="clearAll">清空</button>
        <button class="m-btn m-btn--primary" :disabled="submitting || !n" @click="renderNow">提交渲染</button>
      </div>
    </div>

    <div class="m-presets">
      <span>预设</span>
      <button class="m-pre" :class="{ on: presetUsed === 'blank' || !n }" @click="startBlank">空白</button>
      <button v-for="r in data.recipes" :key="r.id" class="m-pre" :class="{ on: presetUsed === r.id }" :title="r.title" @click="preset(r.id)">{{ r.id }}</button>
      <button v-for="p in userPresets" :key="p.id" class="m-pre m-pre--user" :class="{ on: presetUsed === p.id }" :title="'我的预设：' + p.name" @click="preset(p.id)">{{ p.name }}<i title="删除这个预设" @click.stop="removePreset(p.id)">×</i></button>
      <span class="m-presets-sp"></span>
      <input v-model="presetName" class="m-pre-name" placeholder="预设名（可选）" @keyup.enter="savePreset" />
      <button class="m-mini" :disabled="!n" @click="savePreset">存为预设</button>
    </div>

    <!-- AI 助手（DeepSeek）：说一句话直接改时间线，也可以提问 -->
    <div class="m-assist">
      <div class="m-assist-head">
        <span>AI 助手<em>{{ ownChat ? ('自带 AI · ' + (aiCfg.chat.model || '自定义模型') + ' · 直接改时间线，也可以提问') : 'DeepSeek 接入 · 直接改时间线，也可以提问' }}</em></span>
        <div class="m-assist-tools">
          <span v-if="ownChat" class="m-ownflag">用自己的对话 Key</span>
          <button class="m-mini" @click="showAiCfg = !showAiCfg">{{ showAiCfg ? '收起 AI 设置' : 'AI 设置' }}</button>
          <button v-if="chatMsgs.length" class="m-mini" :disabled="chatBusy" @click="clearChat">清空对话</button>
        </div>
      </div>

      <!-- 自带 AI：访客填自己的 Key（只存在这台浏览器） -->
      <div v-if="showAiCfg" class="m-aicfg">
        <div class="m-aicfg-note">不填 = 用后端默认 Key。填了你自己的：只存在这台浏览器（localStorage），随请求发给本地后端用一次，不写盘、不写日志。</div>
        <div class="m-aicfg-grid">
          <div class="m-aicfg-col">
            <div class="m-aicfg-h">对话 AI（制作助手）<em>{{ ownChat ? '用自己的 Key' : '后端默认' }}</em></div>
            <label>Base URL<input v-model.trim="aiCfg.chat.base_url" class="m-inp" placeholder="https://api.deepseek.com/v1" spellcheck="false" autocomplete="off" /></label>
            <label>模型<input v-model.trim="aiCfg.chat.model" class="m-inp" placeholder="deepseek-chat" spellcheck="false" autocomplete="off" /></label>
            <label>API Key<input v-model.trim="aiCfg.chat.api_key" class="m-inp" type="password" placeholder="sk-…（留空 = 用后端默认）" autocomplete="new-password" spellcheck="false" /></label>
            <div class="m-aicfg-presets"><span>快速填地址 / 模型：</span><button v-for="p in chatPresets" :key="p.name" class="m-mini" @click="useChatPreset(p)">{{ p.name }}</button></div>
            <div class="m-hint">任何 OpenAI 兼容的 /chat/completions 都行（DeepSeek、通义、Kimi、智谱、本地 Ollama…）；模型名以服务商为准，可改。</div>
          </div>
          <div class="m-aicfg-col">
            <div class="m-aicfg-h">AI 镜头生成（火山方舟）<em>{{ ownArk ? '用自己的 Key' : '后端默认' }}</em></div>
            <label>ARK API Key<input v-model.trim="aiCfg.ark.api_key" class="m-inp" type="password" placeholder="留空 = 用后端默认" autocomplete="new-password" spellcheck="false" /></label>
            <label>Base URL<input v-model.trim="aiCfg.ark.base_url" class="m-inp" placeholder="https://ark.cn-beijing.volces.com/api/v3" spellcheck="false" autocomplete="off" /></label>
            <div class="m-aicfg-2">
              <label>图片模型<input v-model.trim="aiCfg.ark.image_model" class="m-inp" placeholder="doubao-seedream-5-5-…" spellcheck="false" autocomplete="off" /></label>
              <label>视频模型<input v-model.trim="aiCfg.ark.video_model" class="m-inp" placeholder="doubao-seedance-2-5-…" spellcheck="false" autocomplete="off" /></label>
            </div>
            <div class="m-hint">AI 镜头走火山方舟：Seedream 文生图 + Seedance 图生视频（与「AI 生成镜头」同一套流程）；换别家视频模型需要另接。</div>
          </div>
        </div>
        <div class="m-aicfg-actions">
          <button class="m-mini" @click="clearAiCfg">清空自带 Key（改用后端默认）</button>
          <span class="m-note">当前：对话 {{ ownChat ? '自带 Key' : '后端默认' }} · AI 镜头 {{ ownArk ? '自带 Key' : '后端默认' }} · 改动自动保存在本机</span>
        </div>
      </div>

      <div v-if="chatMsgs.length" ref="chatBox" class="m-chat">
        <div v-for="(m, i) in chatMsgs" :key="i" class="m-msg" :class="'is-' + m.role">
          <span class="m-msg-role">{{ m.role === 'user' ? '我' : 'AI' }}</span>
          <div class="m-msg-body">
            <div class="m-msg-text">{{ m.content }}</div>
            <div v-if="m.recipe || m.ai_clip" class="m-msg-acts">
              <button v-if="m.recipe" class="m-mini" :class="{ 'm-mini--accent': !m.applied }" @click="applyAssistantMsg(m)">{{ m.applied ? '已应用 · 再应用一次' : '应用到时间线' }}</button>
              <span v-if="m.appliedInfo" class="m-note">{{ m.appliedInfo }}</span>
              <button v-if="m.ai_clip" class="m-mini" :disabled="aiBusy" :title="m.ai_clip.prompt" @click="genFromAssistant(m)">{{ ownArk ? '生成这条 AI 镜头（用你的 Key）' : '生成这条 AI 镜头（约 ¥2.6）' }}</button>
              <span v-if="m.ai_clip" class="m-note">画面：{{ m.ai_clip.prompt }}</span>
            </div>
          </div>
        </div>
        <div v-if="chatBusy" class="m-msg is-assistant">
          <span class="m-msg-role">AI</span>
          <div class="m-msg-body"><div class="m-msg-text m-thinking">正在思考…</div></div>
        </div>
      </div>
      <div class="m-assist-input">
        <textarea v-model="chatInput" rows="2" placeholder="直接告诉我怎么剪，例如：帮我配一条 12 秒的片子：片头 → 星海 → 文字 → 片尾，转场柔和一点；也可以问：素材库有什么镜头？" @keydown.enter.exact.prevent="askAssistant()" @keydown.ctrl.enter="askAssistant()"></textarea>
        <button class="m-btn m-btn--primary" :disabled="chatBusy || !chatInput.trim()" @click="askAssistant()">{{ chatBusy ? '思考中…' : '发送' }}</button>
      </div>
      <div class="m-assist-quick">
        <span>快捷</span>
        <button v-for="q in quickAsks" :key="q" class="m-mini" :disabled="chatBusy" @click="askAssistant(q)">{{ q }}</button>
      </div>
    </div>

    <div class="m-body">
      <!-- 左：素材库 + AI 生成 -->
      <aside class="m-col m-col--left">
        <div class="m-box">
          <div class="m-sec-head"><span>素材库</span><em>{{ libList.length }} / {{ allModules.length }} 个</em></div>
          <input v-model="libQ" class="m-inp m-lib-q" type="search" placeholder="搜索标题 / 类型 / 标签" />
          <div class="m-tabs">
            <button v-for="k in libKinds" :key="k.k" class="m-tab" :class="{ on: libKind === k.k }" @click="libKind = k.k">{{ k.label }} <small>{{ kindCount(k.k) }}</small></button>
          </div>
          <div class="m-lib">
            <div v-for="m in libList" :key="m.id" class="m-librow" :class="{ on: previewId === m.id && !showingResult }">
              <button class="m-libtitle" :title="'预览：' + m.title" @click="lookModule(m)">
                <span>{{ m.title }}</span>
                <small>{{ m.kindLabel }} · {{ m.dur.toFixed(1) }}s<template v-if="used(m.id)"> · 已用 {{ used(m.id) }}</template></small>
              </button>
              <button class="m-libadd" title="加入时间线" @click="add(m.id)">＋</button>
            </div>
            <div v-if="!libList.length" class="m-empty">没有匹配的镜头。</div>
          </div>
        </div>

        <div class="m-box">
          <div class="m-sec-head"><span>AI 生成镜头</span><em>{{ ownArk ? '自带 ARK Key' : 'Seedream + Seedance' }}</em></div>
          <textarea v-model="aiPrompt" class="m-ai-prompt" rows="3" placeholder="描述画面，例如：一条发光的蓝色鲸鱼在星海中缓缓游动，金色粒子与星尘…"></textarea>
          <input v-model="aiMotion" class="m-inp m-ai-motion" placeholder="运动 / 镜头（可选）" />
          <div class="m-ai-row">
            <span class="m-note">{{ ownArk ? '约 1 分钟 · 用你自己的 Key 计费' : '约 1 分钟 · 约 ¥2.6 / 条' }}</span>
            <button class="m-btn" :disabled="aiBusy || !aiPrompt.trim()" @click="aiCreate">{{ aiBusy ? '生成中…' : 'AI 生成' }}</button>
          </div>
          <div v-if="aiJob" class="m-job">
            <b>{{ aiJob.id }}</b> · {{ aiJob.stage }}<template v-if="aiJob.elapsed"> · {{ aiJob.elapsed }}s</template>
            <div class="m-prog"><i :class="'is-' + aiJob.status" :style="{ width: aiProgress + '%' }"></i></div>
            <div v-if="aiJob.error" class="m-err">{{ aiJob.error }}</div>
          </div>
        </div>
      </aside>

      <!-- 中：预览 + 时间线 + 镜头 + 配方 JSON -->
      <div class="m-col m-col--main">
        <div class="m-preview">
          <video v-if="previewSrc" :key="previewSrc" :src="previewSrc" :poster="previewPoster" controls muted loop playsinline autoplay></video>
        </div>
        <div class="m-cap"><b>{{ previewTitle }}</b><span>{{ previewMeta }}</span></div>

        <div class="m-sec-head"><span>时间线</span><em>{{ n }} 镜头 · {{ totalDur.toFixed(1) }}s</em></div>
        <template v-if="n">
          <div class="m-tl">
            <button v-for="r in rows" :key="r.uid" class="m-blk" :class="{ on: selUid === r.uid }" :style="{ flexGrow: Math.max(0.2, r.eff) }" :title="r.m?.title || r.id" @click="pickRow(r)">{{ r.m?.title || r.id }}</button>
          </div>
          <div class="m-list">
            <template v-for="(r, i) in rows" :key="r.uid">
              <div class="m-item" :class="{ on: selUid === r.uid }" @click="pickRow(r)">
                <span class="m-n">{{ String(i + 1).padStart(2, '0') }}</span>
                <b>{{ r.m?.title || (r.id + '（素材缺失）') }}</b>
                <small v-if="r.m">{{ r.eff.toFixed(1) }}s<template v-if="Math.abs(r.eff - r.m.dur) > 0.01"> / 原 {{ r.m.dur.toFixed(1) }}s</template></small>
                <small v-else class="m-warn">缺失</small>
                <span class="m-acts">
                  <button :disabled="i === 0" title="上移" @click.stop="moveRow(i, -1)">↑</button>
                  <button :disabled="i === n - 1" title="下移" @click.stop="moveRow(i, 1)">↓</button>
                  <button title="移除" @click.stop="removeRow(i, r)">✕</button>
                </span>
              </div>
              <div v-if="selUid === r.uid && r.m" class="m-trim">
                <label>起点 s<input type="number" min="0" :max="(r.m.dur - 0.1).toFixed(1)" step="0.1" v-model.number="r.it.trimStart" /></label>
                <label>终点 s<input type="number" :min="((Number(r.it.trimStart) || 0) + 0.1).toFixed(1)" :max="r.m.dur.toFixed(1)" step="0.1" :value="r.it.trimEnd ?? r.m.dur" @input="setTrimEnd(r, $event)" /></label>
                <label>速度 ×<input type="number" min="0.25" max="4" step="0.25" v-model.number="r.it.speed" /></label>
                <span class="m-trim-out">→ {{ r.eff.toFixed(1) }}s</span>
                <button class="m-mini" @click.stop="resetClip(r)">还原</button>
              </div>
              <div v-if="i < n - 1" class="m-gap">
                <span>{{ String(i + 1).padStart(2, '0') }} → {{ String(i + 2).padStart(2, '0') }} 转场</span>
                <select :value="store.transitions[i] || store.defaultTransition" @change="setGap(i, $event)">
                  <option v-for="t in trList" :key="t" :value="t">{{ t }}</option>
                </select>
              </div>
            </template>
          </div>
        </template>
        <div v-else class="m-empty">空白项目。从左侧素材库点「＋」加入镜头，或载入上方的预设。</div>

        <div class="m-json">
          <div class="m-sec-head">
            <span>配方 JSON<em v-if="jsonDirty" class="m-json-flag">已手动编辑 · 未应用</em></span>
            <em><button class="m-mini" @click="resetJson">重置为当前时间线</button></em>
          </div>
          <textarea
            v-model="jsonDraft"
            class="m-json-text"
            spellcheck="false"
            rows="12"
            placeholder='{ "modules": ["card_title", "..."], "transitions": ["fade"], "transition": 0.4, "fade_in": 0.5, "fade_out": 0.6, "crf": 17, "params": [{ "start": 0, "end": null, "speed": 1 }] }'
            @input="markJsonDirty"
            @keydown.ctrl.enter="applyJson"
          ></textarea>
          <div class="m-json-row">
            <button class="m-mini m-mini--accent" @click="applyJson">应用到时间线（Ctrl+Enter）</button>
            <button class="m-mini" @click="copyJson">复制</button>
            <button class="m-mini" @click="downloadJson">下载 .json</button>
            <span class="m-json-state" :class="{ bad: !jsonCheck.ok }">{{ jsonCheck.msg }}</span>
          </div>
          <div v-if="jsonErr" class="m-err">应用失败：{{ jsonErr }}</div>
          <div class="m-hint m-json-help">
            <code>modules</code> 镜头 id 数组 ·
            <code>transitions[i]</code> 第 i 与 i+1 个镜头间的转场（<code>fade / fadeblack / dissolve / smoothleft / smoothright / circleopen / circleclose / radial / wipeleft / wiperight / pixelize</code>）·
            <code>transition</code> 转场时长 s ·
            <code>fade_in</code> / <code>fade_out</code> 淡入淡出 s ·
            <code>crf</code> 画质 12–26 ·
            <code>params[i]</code> = <code>{ start, end, speed }</code>（源片秒；<code>end: null</code> 到结尾；speed 0.25–4）·
            <code>title</code> 作品标题
          </div>
        </div>
      </div>

      <!-- 右：参数 + 渲染 + 任务历史 -->
      <aside class="m-col m-col--right">
        <div class="m-box">
          <div class="m-sec-head"><span>参数</span><em>{{ n }} 镜头 · {{ Math.max(0, n - 1) }} 转场</em></div>
          <label class="m-field m-field--full">作品标题<input v-model="store.title" class="m-inp" type="text" :placeholder="DEFAULT_TITLE" /></label>
          <div class="m-params">
            <label>转场 s<input v-model.number="store.transition" type="number" min="0" max="1.5" step="0.1" /></label>
            <label>淡入 s<input v-model.number="store.fadeIn" type="number" min="0" max="3" step="0.1" /></label>
            <label>淡出 s<input v-model.number="store.fadeOut" type="number" min="0" max="3" step="0.1" /></label>
            <label>CRF<input v-model.number="store.crf" type="number" min="12" max="26" step="1" /></label>
          </div>
          <div class="m-default-tr">
            <label>新镜头默认转场
              <select v-model="store.defaultTransition">
                <option v-for="t in trList" :key="t" :value="t">{{ t }}</option>
              </select>
            </label>
            <button class="m-mini" :disabled="n < 2" @click="applyDefaultTransition">应用到全部</button>
          </div>
          <div class="m-sum"><span>总时长</span><b>{{ totalDur.toFixed(1) }}s</b><em>{{ n }} 镜头 · 1920×1080 · 30fps</em></div>
        </div>

        <div class="m-box">
          <div class="m-sec-head">
            <span>渲染</span>
            <em v-if="job" :class="'is-' + job.status">{{ statusLabel(job) }}<template v-if="job.elapsed != null"> · {{ job.elapsed }}s</template></em>
            <em v-else>无任务</em>
          </div>
          <template v-if="job">
            <div class="m-job">
              <b>{{ job.id }}</b> · {{ job.type === 'ai' ? 'AI 生成' : '拼片' }}<template v-if="job.title"> · {{ job.title }}</template>
              <div class="m-job-stage">{{ job.stage }}</div>
              <div class="m-prog"><i :class="'is-' + job.status" :style="{ width: progress(job) + '%' }"></i></div>
              <div class="m-log" v-if="job.log && job.log.length"><div v-for="(l, i) in job.log" :key="i">{{ l }}</div></div>
              <div v-if="job.error" class="m-err">{{ job.error }}</div>
              <div class="m-jobacts">
                <button v-if="job.status === 'queued' || job.status === 'running'" class="m-mini" @click="cancelJob">取消任务</button>
                <a v-if="job.url" :href="job.url" target="_blank" rel="noopener">打开成片 ↗</a>
                <button v-if="job.url" class="m-mini" @click="previewJobResult(job)">在预览区播放</button>
              </div>
            </div>
          </template>
          <div v-else class="m-hint">还没有任务。调好时间线后点右上角「提交渲染」。</div>
        </div>

        <div class="m-box">
          <div class="m-sec-head"><span>任务历史</span><em>{{ jobs.length }} 条</em></div>
          <div class="m-jobs">
            <button v-for="j in jobs" :key="j.id" class="m-jobitem" :class="{ on: job && job.id === j.id }" :title="(j.title || j.id) + ' · ' + statusLabel(j)" @click="showJob(j)">
              <span class="m-jtype">{{ j.type === 'ai' ? 'AI' : '拼片' }}</span>
              <span class="m-jid">{{ j.id }}</span>
              <em :class="'is-' + j.status">{{ statusLabel(j) }}</em>
            </button>
            <div v-if="!jobs.length" class="m-hint">暂无任务</div>
          </div>
        </div>
      </aside>
    </div>
  </section>
</template>
