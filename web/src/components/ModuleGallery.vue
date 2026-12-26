<script setup>
import { computed, onMounted, onUnmounted, ref, watch, nextTick } from 'vue'
import { appData } from '../api.js'
import { addModule, notify } from '../store.js'

const modules = appData.modules
const filter = ref('all')
const q = ref('')
const hovered = ref(null)
const active = ref(null)
const mv = ref(null)

const kinds = [
  { id: 'all', label: '全部' },
  { id: '3D', label: '3D 粒子' },
  { id: '2D', label: '2D 粒子' },
  { id: 'card', label: '片头 / 片尾卡' },
]
const countOf = (k) => (k === 'all' ? modules.length : modules.filter((m) => m.kind === k).length)

const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  return modules.filter((m) => {
    if (filter.value !== 'all' && m.kind !== filter.value) return false
    if (!kw) return true
    return (m.title + ' ' + m.desc + ' ' + m.tags.join(' ') + ' ' + m.id).toLowerCase().includes(kw)
  })
})

const fmt = (n) => (n == null ? '—' : n.toLocaleString('en-US'))
const fmtShort = (n) => {
  if (n == null) return '—'
  if (n >= 1e8) return (n / 1e8).toFixed(0) + ' 亿'
  if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M'
  return fmt(n)
}
const kindCls = (k) => (k === '3D' ? 'badge--3d' : k === '2D' ? 'badge--2d' : 'badge--card')

function open(m) {
  active.value = m
}
function close() {
  active.value = null
}
function step(d) {
  if (!active.value) return
  const i = modules.findIndex((x) => x.id === active.value.id)
  const j = (i + d + modules.length) % modules.length
  active.value = modules[j]
}
function useInBuilder(m) {
  addModule(m.id)
  notify('已加入拼片器：' + m.title)
  close()
  nextTick(() => document.getElementById('builder')?.scrollIntoView({ behavior: 'smooth' }))
}

watch(active, (v) => {
  document.body.style.overflow = v ? 'hidden' : ''
  if (v) {
    nextTick(() => { if (mv.value) { mv.value.currentTime = 0; mv.value.play?.().catch(() => {}) } })
  }
})

function onKey(e) {
  if (!active.value) return
  if (e.key === 'Escape') close()
  if (e.key === 'ArrowRight') step(1)
  if (e.key === 'ArrowLeft') step(-1)
}
onMounted(() => window.addEventListener('keydown', onKey))
onUnmounted(() => { window.removeEventListener('keydown', onKey); document.body.style.overflow = '' })
</script>

<template>
  <section class="sec" id="modules">
    <div class="container">
      <div class="sec-head">
        <div>
          <div class="eyebrow">01 // MODULE LIBRARY</div>
          <h2 class="sec-title">模块库 <em>15 个可插拔镜头</em></h2>
          <p class="sec-desc">每个模块是一段 1080p / 30fps 的现成片段：旧五段（人物 / 星海 / 文字 / 风景 / 光树）、9 个 3D 镜头、片头片尾卡。点击看详情，或直接「加入拼片器」。</p>
        </div>
        <div class="sec-index"><b>{{ filtered.length }}</b> / {{ modules.length }} SHOWN</div>
      </div>

      <div class="filters">
        <button v-for="k in kinds" :key="k.id" class="chip" :class="{ on: filter === k.id }" @click="filter = k.id">
          {{ k.label }} <span class="n">{{ countOf(k.id) }}</span>
        </button>
        <div class="search"><input v-model="q" type="search" placeholder="搜索：星海 / 蝴蝶 / HUD / 5 亿 …" /></div>
      </div>

      <div class="grid">
        <article v-for="m in filtered" :key="m.id" class="card" @click="open(m)" @mouseenter="hovered = m.id" @mouseleave="hovered = null">
          <div class="card-media">
            <img :src="'/' + m.poster" :alt="m.title" loading="lazy" />
            <video v-if="hovered === m.id" :src="'/media/' + m.file" muted autoplay loop playsinline preload="auto"></video>
            <div class="card-top">
              <span class="badge" :class="kindCls(m.kind)">{{ m.kindLabel }}</span>
              <span class="badge" v-if="m.particles">{{ fmtShort(m.particles) }}</span>
            </div>
            <div class="card-bottom">
              <span>{{ m.id }}</span>
              <span>{{ m.dur.toFixed(1) }}s · 1080p30</span>
            </div>
            <div class="card-go">↗</div>
          </div>
          <div class="card-body">
            <div class="card-title">{{ m.title }} <span class="id">{{ m.id }}</span></div>
            <p class="card-desc">{{ m.desc }}</p>
            <div class="card-tags">
              <span class="tg" v-for="t in m.tags" :key="t">{{ t }}</span>
            </div>
          </div>
        </article>
      </div>
      <div v-if="!filtered.length" class="bempty" style="margin-top:18px"><b>NO RESULT</b>换个关键词？</div>
    </div>

    <!-- 模态 -->
    <Teleport to="body">
      <div v-if="active" class="modal-mask" @click.self="close">
        <div class="modal">
          <div class="modal-video">
            <button class="modal-close" @click="close">✕</button>
            <video ref="mv" :key="active.id" :src="'/media/' + active.file" :poster="'/' + active.poster" controls autoplay playsinline></video>
          </div>
          <div class="modal-body">
            <div class="modal-head">
              <div>
                <div class="eyebrow" style="margin-bottom:8px">{{ active.kindLabel }} // {{ active.id }}</div>
                <h3 class="modal-title">{{ active.title }}</h3>
              </div>
              <div style="display:flex;gap:8px">
                <button class="btn btn--sm" @click="step(-1)">← 上一部</button>
                <button class="btn btn--sm" @click="step(1)">下一部 →</button>
              </div>
            </div>
            <p class="modal-desc">{{ active.desc }}</p>
            <div class="modal-meta">
              <div><span>粒子 PARTICLES</span><b>{{ active.particles ? fmt(active.particles) : '—' }}</b></div>
              <div><span>时长 DURATION</span><b>{{ active.dur.toFixed(2) }} s</b></div>
              <div><span>类型 KIND</span><b>{{ active.kindLabel }}</b></div>
              <div><span>文件 FILE</span><b>out\{{ active.file }}</b></div>
            </div>
            <div class="modal-actions">
              <button class="btn btn--primary" @click="useInBuilder(active)">＋ 加入拼片器</button>
              <a class="btn" :href="'/media/' + active.file" :download="active.file">↓ 下载原片</a>
              <a class="btn" :href="'/' + active.poster" target="_blank">查看静帧</a>
            </div>
          </div>
        </div>
      </div>
    </Teleport>
  </section>
</template>
