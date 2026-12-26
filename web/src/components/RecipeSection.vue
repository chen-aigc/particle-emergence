<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { appData as data } from '../api.js'
import { loadRecipe, notify } from '../store.js'

const recipes = data.recipes
const idx = ref(0)
const active = computed(() => recipes[idx.value] || recipes[0])
const recentIdx = ref(-1)
const videoRef = ref(null)
const cur = ref(0)
const playing = ref(false)

const total = computed(() => active.value.dur)
const blocks = computed(() =>
  active.value.modules.map((m, i) => ({
    ...m, i,
    left: (m.start / total.value) * 100,
    width: (m.dur / total.value) * 100,
    cls: m.kind === '3D' ? 'k3d' : m.kind === '2D' ? 'k2d' : 'kcard',
  }))
)
const transitions = computed(() => active.value.modules.slice(0, -1).map((m, i) => active.value.transitions[i] || 'fade'))
const fmtTime = (t) => {
  const s = Math.max(0, t)
  return s.toFixed(1) + 's'
}

function seek(t) {
  const v = videoRef.value
  if (!v) return
  v.currentTime = Math.min(Math.max(0, t), Math.max(0, total.value - 0.05))
  v.play?.().catch(() => {})
}
function onTime() {
  cur.value = videoRef.value?.currentTime || 0
}
function onPlay() { playing.value = true }
function onPause() { playing.value = false }
function onEnded() { playing.value = false }
function switchRecipe(i) {
  idx.value = i
}
watch(idx, () => {
  cur.value = 0
  playing.value = false
  nextTick(() => { if (videoRef.value) videoRef.value.load?.() })
})
function editInBuilder() {
  loadRecipe(active.value)
  notify('已载入拼片器：' + active.value.id)
  document.getElementById('builder')?.scrollIntoView({ behavior: 'smooth' })
}
const kindCls = (k) => (k === '3D' ? 'k3d' : k === '2D' ? 'k2d' : 'kcard')
</script>

<template>
  <section class="sec" id="films">
    <div class="container">
      <div class="sec-head">
        <div>
          <div class="eyebrow">02 // MODULAR FILMS</div>
          <h2 class="sec-title">成片 <em>由配方拼出来</em></h2>
          <p class="sec-desc">每条「配方」只是一串模块 id + 每处转场名。改 JSON 就能换镜头、调顺序、换 1 亿 / 5 亿星海，不用重渲。</p>
        </div>
        <div class="sec-index"><b>{{ recipes.length }}</b> RECIPES · XFADE</div>
      </div>

      <div class="tabs">
        <button v-for="(r, i) in recipes" :key="r.id" class="tab" :class="{ on: idx === i }" @click="switchRecipe(i)">
          {{ r.id }}
          <small>{{ r.dur.toFixed(1) }}s · {{ r.modules.length }} 模块</small>
        </button>
      </div>

      <!-- 最近渲染（后端 /api/data 的 recent）：在制作界面提交的成片会实时出现在这里 -->
      <div class="recent-bar" v-if="data.recent && data.recent.length">
        <span class="recent-lab">最近渲染</span>
        <button v-for="(r, i) in data.recent" :key="r.id" class="recent-btn" :class="{ on: recentIdx === i }" @click="recentIdx = recentIdx === i ? -1 : i">{{ r.title || r.id }} · {{ r.size_mb || '?' }}MB</button>
      </div>
      <video v-if="recentIdx >= 0 && data.recent[recentIdx]" class="recent-video" :key="data.recent[recentIdx].url" :src="data.recent[recentIdx].url" controls playsinline></video>

      <div class="film-layout">
        <div>
          <div class="player-wrap">
            <video ref="videoRef" :key="active.id" :src="'/media/' + active.file" :poster="'/posters/recipe_' + active.id + '.jpg'"
                   controls playsinline @timeupdate="onTime" @play="onPlay" @pause="onPause" @ended="onEnded"></video>
          </div>

          <div class="timeline-box" style="margin-top:14px">
            <div class="tl-head">
              <span>TIMELINE // 点击跳转</span>
              <span class="tl-time">{{ fmtTime(cur) }} / {{ fmtTime(total) }}</span>
            </div>
            <div class="timeline" @click="seek(($event.offsetX / $event.currentTarget.clientWidth) * total)">
              <div v-for="b in blocks" :key="b.i" class="tl-block" :class="b.cls"
                   :style="{ left: b.left + '%', width: b.width + '%', zIndex: b.i + 1 }"
                   :title="b.title + ' · ' + b.dur.toFixed(1) + 's'"
                   @click.stop="seek(b.start + 0.02)">
                <span>{{ b.i + 1 }} · {{ b.title }}</span>
              </div>
              <div class="tl-playhead" :style="{ left: (cur / total * 100) + '%' }"></div>
            </div>
            <div class="tl-mods">
              <span v-for="b in blocks" :key="b.i" class="tl-mod" @click="seek(b.start + 0.02)">
                <i :class="b.cls"></i>{{ b.i + 1 }} {{ b.id }}
              </span>
            </div>
            <div style="font-family:var(--mono);font-size:10px;color:var(--dim);margin-top:9px;letter-spacing:.04em">
              转场：{{ transitions.join(' → ') }} · 每处 {{ active.transition }}s · 淡入 {{ active.fade_in }}s / 淡出 {{ active.fade_out }}s
            </div>
          </div>
        </div>

        <div class="film-side">
          <div>
            <div class="eyebrow" style="margin-bottom:8px">RECIPE // {{ active.id }}</div>
            <h3 class="film-title">{{ active.title }}</h3>
          </div>
          <p class="film-note">{{ active.note }}</p>
          <div class="film-facts">
            <div><b>{{ active.dur.toFixed(1) }}s</b><em>时长</em></div>
            <div><b>{{ active.modules.length }}</b><em>模块</em></div>
            <div><b>{{ active.modules.length - 1 }}</b><em>转场</em></div>
            <div><b>1080p30</b><em>规格</em></div>
          </div>
          <div class="film-actions">
            <button class="btn btn--amber" @click="editInBuilder">✎ 在拼片器里改这条配方</button>
            <a class="btn" :href="'/media/' + active.file" :download="active.file">↓ 下载成片</a>
            <a class="btn" :href="'/media/' + active.id + '_contact.png'" target="_blank">分镜 contact sheet ↗</a>
            <a class="btn" :href="'/media/' + active.id + '_timeline.json'" target="_blank">timeline.json ↗</a>
          </div>
          <div style="border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:rgba(8,13,20,.55);font-size:12px;color:var(--muted);line-height:1.8">
            <span class="cy mono" style="font-size:10px;letter-spacing:.12em">MODULE CHAIN</span><br>
            <template v-for="(b, i) in blocks" :key="b.i">
              <span :style="{ color: b.kind === '3D' ? 'var(--cy)' : b.kind === '2D' ? 'var(--amber)' : '#aab4c8' }">{{ b.id }}</span>
              <span v-if="i < blocks.length - 1" style="color:var(--dim)"> —{{ transitions[i] }}→ </span>
            </template>
          </div>
          <div class="btoast-note">
            颜色说明：<span class="cy">青 = 3D 粒子</span> · <span class="amber">橙 = 2D 粒子</span> · 灰 = 片头片尾卡。时间线上色块长度 ∝ 模块时长，转场处有 0.4s 重叠。
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
