// 前端统一数据层：全部从后端 /api/data 取（模块 / 配方 / 统计 / 最近渲染）。
// 后端没起时退回打包时的 data.json（静态站也能看）。
// 注意：这里 splice 原数组（保持身份不变）——各组件在 setup 里拿到的 data.modules / data.recipes 引用仍然有效、且是响应式的。
import { reactive } from 'vue'
import seed from './data.json'

export const appData = reactive({
  generatedAt: seed.generatedAt || '',
  stats: { ...(seed.stats || {}) },
  transitions: [...(seed.transitions || [])],
  modules: [...(seed.modules || [])],
  recipes: [...(seed.recipes || [])],
  recent: [],
  online: false,
})

let inflight = null

export function loadData({ force = false } = {}) {
  if (inflight && !force) return inflight
  inflight = (async () => {
    try {
      const r = await fetch('/api/data' + (force ? '?t=' + Date.now() : ''), { cache: 'no-store' })
      if (!r.ok) throw new Error('api ' + r.status)
      const d = await r.json()
      appData.generatedAt = d.generatedAt || appData.generatedAt
      Object.assign(appData.stats, d.stats || {})
      if (Array.isArray(d.transitions)) appData.transitions.splice(0, appData.transitions.length, ...d.transitions)
      if (Array.isArray(d.modules)) appData.modules.splice(0, appData.modules.length, ...d.modules)
      if (Array.isArray(d.recipes)) appData.recipes.splice(0, appData.recipes.length, ...d.recipes)
      appData.recent.splice(0, appData.recent.length, ...(d.recent || []))
      appData.online = true
    } catch (e) {
      appData.online = false
    } finally {
      inflight = null
    }
    return appData
  })()
  return inflight
}

export const refreshData = () => loadData({ force: true })
