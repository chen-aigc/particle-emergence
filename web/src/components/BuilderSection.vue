<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { appData as data } from '../api.js'
import {
  store, addModule, removeAt, move, clearBuilder, loadRecipe, notify,
  loadStored, saveStore,
} from '../store.js'

const modMap = Object.fromEntries(data.modules.map((m) => [m.id, m]))
const kinds = ['3D', '2D', 'card']
const kindName = { '3D': '3D 粒子', '2D': '2D 粒子', card: '片头 / 片尾卡' }
const grouped = computed(() => kinds.map((k) => ({ k, name: kindName[k], mods: data.modules.filter((m) => m.kind === k) })))

const rows = computed(() => store.items.map((it) => ({ uid: it.uid, id: it.id, m: modMap[it.id] })))
const n = computed(() => store.items.length)
const totalDur = computed(() => {
  if (!n.value) return 0
  const s = rows.value.reduce((a, r) => a + (r.m?.dur || 0), 0)
  return Math.max(0, s - Math.max(0, n.value - 1) * store.transition)
})

const recipeObj = computed(() => ({
  name: 'my_cut',
  title: (store.title || '').trim() || '我的拼片 · PARTICLE EMERGENCE',
  modules: store.items.map((x) => x.id),
  transitions: store.transitions.slice(0, Math.max(0, n.value - 1)),
  transition: Number(store.transition),
  fade_in: Number(store.fadeIn),
  fade_out: Number(store.fadeOut),
  crf: Number(store.crf),
  params: store.items.map((it) => ({ start: Number(it.trimStart) || 0, end: it.trimEnd ?? null, speed: Number(it.speed) || 1 })),
}))
const jsonText = computed(() => JSON.stringify(recipeObj.value, null, 2))
const command = computed(() =>
  'cd "D:\\deepseek文件区\\粒子涌现"; $PY = ".venv\\Scripts\\python.exe"; & $PY -X utf8 prep\\assemble_film.py --recipe-json film\\my_cut.json --out out\\my_cut.mp4'
)

const preset = (id) => {
  const r = data.recipes.find((x) => x.id === id)
  if (!r) return
  loadRecipe(r)
  notify('已载入预设：' + r.id)
}
function clearAll() {
  clearBuilder()
  notify('已清空拼片器')
}
function add(id) {
  addModule(id)
  notify('＋ ' + (modMap[id]?.title || id))
}

function download(name, text, mime = 'application/json') {
  const blob = new Blob([text], { type: mime + ';charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
}
async function copy(text, msg) {
  try {
    await navigator.clipboard.writeText(text)
    notify(msg)
  } catch {
    const ta = document.createElement('textarea')
    ta.value = text
    document.body.appendChild(ta)
    ta.select()
    try { document.execCommand('copy'); notify(msg) } catch { notify('复制失败，请手动选择') }
    ta.remove()
  }
}
function exportJson() {
  if (!n.value) return notify('拼片器是空的，先加模块')
  download('my_cut.json', jsonText.value)
  notify('已导出 my_cut.json（放到 film\\ 下）')
}
function copyCmd() {
  if (!n.value) return notify('拼片器是空的，先加模块')
  copy(command.value, '已复制渲染命令')
}

// ---------------- 后端：真渲染（POST /api/render → 轮询 /api/jobs/{id}） ----------------
const backend = ref(false)
const job = ref(null)
const submitting = ref(false)
let pollTimer = null

async function checkBackend() {
  try {
    const r = await fetch('/api/health', { cache: 'no-store' })
    backend.value = r.ok
  } catch {
    backend.value = false
  }
}

function stopPoll() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

function pollJob(id) {
  stopPoll()
  pollTimer = setInterval(async () => {
    try {
      const r = await fetch('/api/jobs/' + encodeURIComponent(id), { cache: 'no-store' })
      if (!r.ok) return
      const j = await r.json()
      job.value = j
      if (['done', 'failed', 'cancelled'].includes(j.status)) stopPoll()
    } catch { /* 后端短暂断线，下个 tick 再试 */ }
  }, 1000)
}

async function renderNow() {
  if (!n.value) return notify('拼片器是空的，先加模块')
  if (submitting.value) return
  submitting.value = true
  job.value = null
  try {
    const r = await fetch('/api/jobs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'assemble', recipe: recipeObj.value }),
    })
    if (!r.ok) {
      const t = await r.text()
      throw new Error(t.slice(0, 200))
    }
    const j = await r.json()
    job.value = j
    backend.value = true
    notify('已提交后端渲染：' + j.id)
    pollJob(j.id)
  } catch (e) {
    notify('提交失败（后端没起？）：' + (e.message || e))
    backend.value = false
  } finally {
    submitting.value = false
  }
}

async function cancelJob() {
  if (!job.value) return
  try { await fetch('/api/jobs/' + encodeURIComponent(job.value.id), { method: 'DELETE' }) } catch {}
}

onUnmounted(stopPoll)

onMounted(() => {
  checkBackend()
  // store 为空才从本地恢复（避免盖掉刚在别处载入的预设）
  if (!store.items.length) loadStored()
})
watch(
  () => [store.items, store.transitions, store.transition, store.fadeIn, store.fadeOut, store.crf, store.title, store.defaultTransition],
  () => saveStore(),
  { deep: true }
)
</script>

<template>
  <section class="sec" id="builder">
    <div class="container">
      <div class="sec-head">
        <div>
          <div class="eyebrow">03 // FILM BUILDER</div>
          <h2 class="sec-title">拼片器 <em>自己拼一条</em></h2>
          <p class="sec-desc">点左侧模块加入 → 调顺序 / 转场 / 参数 → 导出配方 JSON → 本地一条命令渲染成片（`assemble_film.py --recipe-json`）。状态存浏览器 localStorage。</p>
        </div>
        <div class="sec-index"><b>{{ n }}</b> MODULES · <b>{{ totalDur.toFixed(1) }}</b> s</div>
      </div>

      <div class="builder">
        <!-- 左：可选模块 -->
        <div class="bpanel">
          <div class="bpanel-title"><span>＋ 可选模块</span><em>点击加入</em></div>
          <div v-for="g in grouped" :key="g.k" class="bgroup">
            <h5>{{ g.name }} · {{ g.mods.length }}</h5>
            <div class="bchips">
              <button v-for="m in g.mods" :key="m.id" class="bchip" :class="'k' + m.kind.toLowerCase()" @click="add(m.id)">
                <i></i>{{ m.title }} <small>{{ m.dur.toFixed(1) }}s</small>
              </button>
            </div>
          </div>
          <div class="btoast-note">
            模块来自 <code class="cy">film/modules.json</code>（15 个）；新镜头放进 <code class="cy">out/</code> 再加一条即可出现在这里。
          </div>
        </div>

        <!-- 右：当前拼片 -->
        <div class="bpanel">
          <div class="bpanel-title"><span>▤ 当前拼片</span><em>ORDER / TRANSITIONS</em></div>
          <div class="preset-row">
            <span style="font-family:var(--mono);font-size:10px;color:var(--dim);align-self:center">预设:</span>
            <button v-for="r in data.recipes" :key="r.id" @click="preset(r.id)">载入 {{ r.id }}</button>
            <button @click="clearAll" style="border-color:rgba(255,130,130,.3);color:#ff9f9f">清空</button>
          </div>

          <div v-if="!n" class="bempty">
            <b>EMPTY TIMELINE</b>
            从左边点几个模块，或先「载入 final_3d」看看。
          </div>

          <template v-else>
            <div class="blist">
              <template v-for="(r, i) in rows" :key="r.uid">
                <div class="brow" :class="'k' + (r.m?.kind || '3D').toLowerCase()">
                  <span class="num">{{ String(i + 1).padStart(2, '0') }}</span>
                  <span class="bar"></span>
                  <div class="info">
                    <b>{{ r.m?.title || r.id }}</b>
                    <small>{{ r.id }} · {{ r.m?.kindLabel }} · {{ (r.m?.dur || 0).toFixed(1) }}s</small>
                  </div>
                  <div class="acts">
                    <button class="iconbtn" :disabled="i === 0" title="上移" @click="move(i, -1)">↑</button>
                    <button class="iconbtn" :disabled="i === n - 1" title="下移" @click="move(i, 1)">↓</button>
                    <button class="iconbtn del" title="移除" @click="removeAt(i)">✕</button>
                  </div>
                </div>
                <div v-if="i < n - 1" class="bx">
                  <span>→</span>
                  <select v-model="store.transitions[i]" aria-label="转场">
                    <option v-for="t in data.transitions" :key="t" :value="t">{{ t }}</option>
                  </select>
                  <span style="opacity:.6">转场 · {{ store.transition }}s</span>
                </div>
              </template>
            </div>

            <!-- 预览时间条 -->
            <div class="timeline" style="margin-top:12px; height:32px; cursor:default">
              <div v-for="(r, i) in rows" :key="r.uid" class="tl-block" :class="'k' + (r.m?.kind || '3D').toLowerCase()"
                   :style="{ left: ((rows.slice(0, i).reduce((a, x) => a + (x.m?.dur || 0), 0) - i * store.transition) / Math.max(0.01, totalDur)) * 100 + '%', width: ((r.m?.dur || 0) / Math.max(0.01, totalDur)) * 100 + '%', zIndex: i + 1 }">
                <span>{{ r.m?.dur.toFixed(1) }}s</span>
              </div>
            </div>

            <div class="bparam">
              <label>转场时长 s<input v-model.number="store.transition" type="number" min="0" max="1.5" step="0.1" /></label>
              <label>淡入 s<input v-model.number="store.fadeIn" type="number" min="0" max="3" step="0.1" /></label>
              <label>淡出 s<input v-model.number="store.fadeOut" type="number" min="0" max="3" step="0.1" /></label>
              <label>CRF<input v-model.number="store.crf" type="number" min="12" max="26" step="1" /></label>
            </div>

            <div class="bsummary">
              <div class="tot">总时长 ≈ <b>{{ totalDur.toFixed(1) }}s</b> &nbsp;·&nbsp; {{ n }} 模块 · {{ Math.max(0, n - 1) }} 转场</div>
              <div class="bacts" style="margin-top:0">
                <button class="btn btn--primary btn--sm" :disabled="submitting" @click="renderNow">▶ 提交后端渲染</button>
                <button class="btn btn--sm" @click="exportJson">↓ 导出配方 JSON</button>
                <button class="btn btn--sm" @click="copyCmd">⧉ 复制渲染命令</button>
                <button class="btn btn--sm" @click="copy(jsonText, '已复制配方 JSON')">复制 JSON</button>
              </div>
            </div>

            <!-- 后端渲染状态：轮询 /api/jobs/{id}，完成后直接在这放成片 -->
            <div class="jobbox" v-if="job">
              <div class="jobhead">
                <b>{{ job.id }}</b>
                <span class="jobstatus" :class="'is-' + job.status">{{ job.status }} · {{ job.stage }}<template v-if="job.elapsed"> · {{ job.elapsed }}s</template></span>
              </div>
              <div class="joblog" v-if="job.log && job.log.length">
                <div v-for="(l, i) in job.log.slice(-4)" :key="i">{{ l }}</div>
              </div>
              <div class="joberr" v-if="job.error">{{ job.error }}</div>
              <video v-if="job.url" class="jobvideo" :src="job.url" controls playsinline></video>
              <div class="jobacts" v-if="job.status === 'queued' || job.status === 'running'">
                <button class="btn btn--sm" @click="cancelJob">取消任务</button>
              </div>
              <div class="btoast-note" v-if="job.status === 'done' && job.url">
                成片已写入 out\{{ 'cut_' + job.id + '.mp4' }}（{{ job.size_mb }} MB）· <a :href="job.url" target="_blank" rel="noopener" style="color:var(--cy)">新窗口打开 ↗</a>
              </div>
            </div>
            <div class="btoast-note" v-else-if="!backend">后端未连接（API 在 <code class="cy">server/app.py</code>，默认 <code class="cy">127.0.0.1:8787</code>）；下面的导出 / 命令仍可本地手工渲染。</div>

            <details style="margin-top:12px">
              <summary style="font-family:var(--mono);font-size:10.5px;color:var(--cy2);cursor:pointer;letter-spacing:.1em">▸ 配方 JSON / 渲染命令</summary>
              <pre style="background:#05080e;border:1px solid var(--line);border-radius:9px;padding:11px 13px;font-family:var(--mono);font-size:11px;color:#9fd6dd;overflow:auto;max-height:240px;line-height:1.6">{{ jsonText }}</pre>
              <pre style="background:#05080e;border:1px solid var(--line);border-radius:9px;padding:11px 13px;font-family:var(--mono);font-size:10.5px;color:#ffd08a;overflow:auto;white-space:pre-wrap;line-height:1.6">{{ command }}</pre>
            </details>
            <div class="btoast-note">
              流程：导出 <code class="cy">my_cut.json</code> → 放到 <code class="cy">film\</code> → 运行上面的命令（或 <code class="cy">--recipe-json</code> 指向任意路径）→ 出片在 <code class="cy">out\my_cut.mp4</code> + gif + contact + timeline。
            </div>
          </template>
        </div>
      </div>
    </div>
  </section>
</template>
