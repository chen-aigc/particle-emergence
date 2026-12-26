<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import HeroSection from './components/HeroSection.vue'
import ModuleGallery from './components/ModuleGallery.vue'
import RecipeSection from './components/RecipeSection.vue'
import BuilderSection from './components/BuilderSection.vue'
import MakerPage from './components/MakerPage.vue'
import PipelineSection from './components/PipelineSection.vue'
import { store, loadRecipe } from './store.js'
import { appData as data, loadData } from './api.js'

const scrolled = ref(false)
const onScroll = () => { scrolled.value = window.scrollY > 24 }

// 极简 hash 路由：#/maker = 独立的「制作界面」（只有拼片器）；其它 hash / 无 hash = 首页
const route = ref(location.hash === '#/maker' ? 'maker' : 'home')
const onHash = () => {
  route.value = location.hash === '#/maker' ? 'maker' : 'home'
  if (route.value === 'maker') window.scrollTo(0, 0)
}

onMounted(() => {
  loadData()
  window.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('hashchange', onHash)
  // 深链：?s=modules|films|builder|pipeline  +  ?preset=final_3d 自动载入拼片预设
  const q = new URLSearchParams(location.search)
  const preset = q.get('preset')
  if (preset) {
    const r = data.recipes.find((x) => x.id === preset)
    if (r) loadRecipe(r)
  }
  const sec = q.get('s')
  if (sec && route.value === 'home') setTimeout(() => {
    const el = document.getElementById(sec)
    if (!el) return
    // 深链直接定位（绕开 CSS smooth scroll，headless 截图 / 分享链接都稳）
    document.documentElement.style.scrollBehavior = 'auto'
    window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY)
  }, 250)
})
onUnmounted(() => {
  window.removeEventListener('scroll', onScroll)
  window.removeEventListener('hashchange', onHash)
})
</script>

<template>
  <nav class="nav" :class="{ 'is-scrolled': scrolled || route === 'maker' }">
    <div class="nav-in container">
      <a class="brand" :href="route === 'maker' ? '#/' : '#top'">
        <span class="brand-mark">◈</span>
        <b>粒子涌现</b><span>/ PARTICLE EMERGENCE</span>
      </a>
      <div class="nav-links" v-if="route === 'home'">
        <a href="#modules"><b>01</b>模块</a>
        <a href="#films"><b>02</b>成片</a>
        <a href="#builder"><b>03</b>拼片器</a>
        <a href="#pipeline"><b>04</b>幕后</a>
        <a href="/docs/formula.html" target="_blank" rel="noopener"><b>05</b>公式 ↗</a>
        <a class="nav-cta" href="#/maker">开始制作 →</a>
      </div>
      <div class="nav-links" v-else>
        <span class="nav-here">制作界面</span>
        <a href="/docs/formula.html" target="_blank" rel="noopener">公式 ↗</a>
        <a class="nav-cta" href="#/">← 返回首页</a>
      </div>
      <div class="nav-badge">1080P · 30FPS · 500M PTS</div>
    </div>
  </nav>

  <main v-if="route === 'home'">
    <HeroSection />
    <ModuleGallery />
    <RecipeSection />
    <BuilderSection />
    <PipelineSection />
  </main>
  <main v-else class="maker-page">
    <MakerPage />
  </main>

  <footer class="footer">
    <div class="container footer-in">
      <div><b>SECTOR_07 // 粒子涌现 PARTICLE EMERGENCE</b> · 2026.12 · Vue 3 + Vite · 数据 film/modules.json</div>
      <div>
        媒体直连 out/（不复制）· 拼片命令 prep/assemble_film.py ·
        <a href="/docs/formula.html" target="_blank" rel="noopener" style="color: var(--cy)">公式说明 ↗</a>
      </div>
    </div>
  </footer>

  <Transition name="fade">
    <div v-if="store.toast" class="toast">{{ store.toast }}</div>
  </Transition>
</template>
