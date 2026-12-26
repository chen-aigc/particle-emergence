<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { appData as data } from '../api.js'

const fmtShort = (n) => n == null ? '' : (n >= 1e8 ? (n / 1e8).toFixed(n % 1e8 ? 1 : 0) + '亿' : n >= 1e4 ? (n / 1e4).toFixed(0) + '万' : String(n))

const stats = computed(() => [
  { v: String(data.stats.modules).padStart(2, '0'), s: '模块 MODULES' },
  { v: String(data.stats.recipes).padStart(2, '0'), s: '成片 RECIPES' },
  { v: '500', u: 'M', s: '最大粒子 PEAK' },
  { v: '1080', u: 'P30', s: '分辨率 FORMAT' },
])

// 首屏下方的代表作轮播（独立的一块，不再当背景）：6 支不同风格混排
const SLIDE_IDS = ['galaxy500m_final', 'ngc1300_particles', 'butterfly3d', 'tree3d_turntable', 'text3d_orbit', 'poster3d']
const slides = SLIDE_IDS.map((id) => data.modules.find((m) => m.id === id)).filter(Boolean)
const cur = ref(0)
const vids = ref([])
let timer = null
const INTERVAL = 6500

function setVid(el, i) {
  if (el) vids.value[i] = el
}

function play(i) {
  const v = vids.value[i]
  if (!v) return
  try {
    v.currentTime = 0
    const p = v.play()
    if (p && p.catch) p.catch(() => {})
  } catch (e) { /* 自动播放被策略拦了也没关系，海报顶替 */ }
}

function go(i) {
  cur.value = (i + slides.length) % slides.length
  restart()
}

function restart() {
  if (timer) clearInterval(timer)
  if (slides.length < 2) return
  timer = setInterval(() => { cur.value = (cur.value + 1) % slides.length }, INTERVAL)
}

function pause() {
  if (timer) { clearInterval(timer); timer = null }
}

// 切换时只播当前那一支：6 支同时播既耗电又容易卡
watch(cur, (n, o) => {
  const old = vids.value[o]
  if (old) old.pause()
  play(n)
})

onMounted(() => { play(0); restart() })
onUnmounted(pause)
</script>

<template>
  <header class="hero" id="top">
    <div class="hero-wrap container">
      <div class="hero-inner">
        <h1 class="hero-title">粒子<span>涌现</span></h1>
        <p class="hero-lead">
          从 <b>20,000,000</b> 到 <b>500,000,000</b> 粒子的星海、3D 文字、蝴蝶与光树——<br>
          把「涌现」做成可拆、可换、可重拼的模块化短片。
        </p>
        <div class="hero-cta">
          <a class="btn btn--primary" href="#films">▶ 看成片</a>
          <a class="btn btn--ghost" href="#modules">浏览 {{ data.stats.modules }} 个模块</a>
          <a class="btn btn--amber" href="#/maker">拼自己的片子 ↗</a>
        </div>
        <div class="hero-stats">
          <div class="hero-stat" v-for="s in stats" :key="s.s">
            <b>{{ s.v }}<i v-if="s.u">{{ s.u }}</i></b>
            <span>{{ s.s }}</span>
          </div>
        </div>
      </div>

      <!-- 代表作轮播：独立窗口，不是背景；和文字左右并排 -->
      <div class="showcase" v-if="slides.length" @mouseenter="pause" @mouseleave="restart">
      <div class="hs-frame">
        <div v-for="(m, i) in slides" :key="m.id" class="hs-slide" :class="{ on: i === cur }">
          <video class="hs-video" :src="'/media/' + m.file" :poster="'/' + m.poster"
                 muted loop playsinline preload="metadata" :ref="(el) => setVid(el, i)"></video>
        </div>
      </div>
      <div class="hs-bar">
        <div class="hs-ctl">
          <button class="hs-arrow" aria-label="上一支" @click="go(cur - 1)">‹</button>
          <div class="hs-dots">
            <button v-for="(m, i) in slides" :key="m.id" class="hs-dot" :class="{ on: i === cur }"
                    :aria-label="m.title" :title="m.title" @click="go(i)"></button>
          </div>
          <button class="hs-arrow" aria-label="下一支" @click="go(cur + 1)">›</button>
        </div>
        <div class="hs-cap">
          <span class="hs-cap-n">{{ String(cur + 1).padStart(2, '0') }} / {{ String(slides.length).padStart(2, '0') }}</span>
          <b>{{ slides[cur].title }}</b>
          <em>{{ slides[cur].kindLabel }}<template v-if="slides[cur].particles"> · {{ fmtShort(slides[cur].particles) }} 粒</template> · {{ slides[cur].dur }}s</em>
        </div>
      </div>
      </div>
    </div>
  </header>
</template>
