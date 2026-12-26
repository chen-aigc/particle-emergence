// 开发用截图助手：用无头 Edge + CDP 截图（可先执行一段 JS / 滚动 / 点击）
// 用法：node scripts/shot.mjs <url> <out.png> [width] [height] [preJS] [--full]
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
const args = process.argv.slice(2)
const full = args.includes('--full')
const [url, out, w = '1500', h = '1080', pre = ''] = args.filter((a) => a !== '--full')
const width = Number(w), height = Number(h)

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const PORT = 9333 + Math.floor(Math.random() * 200)
const profile = path.join(os.tmpdir(), `edge-cdp-${Date.now()}`)

const child = spawn(EDGE, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
  `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
  `--window-size=${width},${height}`, 'about:blank',
], { stdio: 'ignore' })

let wsUrl = null
for (let i = 0; i < 60; i++) {
  try {
    const r = await fetch(`http://127.0.0.1:${PORT}/json/list`)
    const list = await r.json()
    const page = list.find((x) => x.type === 'page')
    if (page?.webSocketDebuggerUrl) { wsUrl = page.webSocketDebuggerUrl; break }
  } catch {}
  await sleep(250)
}
if (!wsUrl) { console.error('no CDP target'); child.kill(); process.exit(1) }

const ws = new WebSocket(wsUrl)
await new Promise((res, rej) => { ws.addEventListener('open', res, { once: true }); ws.addEventListener('error', rej, { once: true }) })
let seq = 0
const pending = new Map()
const waiters = new Map()
ws.addEventListener('message', (ev) => {
  const m = JSON.parse(ev.data)
  if (m.id && pending.has(m.id)) { const { resolve, reject } = pending.get(m.id); pending.delete(m.id); m.error ? reject(new Error(JSON.stringify(m.error))) : resolve(m.result) }
  else if (m.method && waiters.has(m.method)) { const r = waiters.get(m.method); waiters.delete(m.method); r(m.params) }
})
const send = (method, params = {}) => new Promise((resolve, reject) => { const id = ++seq; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })) })
const waitEvent = (method, ms = 15000) => new Promise((resolve) => { const t = setTimeout(() => { waiters.delete(method); resolve(null) }, ms); waiters.set(method, (p) => { clearTimeout(t); resolve(p) }) })

try {
  await send('Page.enable')
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false })
  const loaded = waitEvent('Page.loadEventFired')
  await send('Page.navigate', { url })
  await loaded
  await sleep(1400)
  if (pre) {
    const r = await send('Runtime.evaluate', { expression: pre, awaitPromise: true, returnByValue: true })
    if (r.exceptionDetails) console.error('preJS error:', JSON.stringify(r.exceptionDetails).slice(0, 300))
    await sleep(900)
  }
  let params = { format: 'png' }
  if (full) {
    const lm = await send('Page.getLayoutMetrics')
    const cs = lm.cssContentSize || lm.contentSize
    const totalH = Math.min(Math.ceil(cs.height), 12000)
    await send('Emulation.setDeviceMetricsOverride', { width, height: totalH, deviceScaleFactor: 1, mobile: false })
    await sleep(1200)
    params = { format: 'png', captureBeyondViewport: true }
  }
  const shot = await send('Page.captureScreenshot', params)
  fs.mkdirSync(path.dirname(out), { recursive: true })
  fs.writeFileSync(out, Buffer.from(shot.data, 'base64'))
  console.log('shot →', out, fs.statSync(out).size, 'bytes')
} catch (e) {
  console.error('shot failed:', e.message)
  process.exitCode = 1
} finally {
  try { ws.close() } catch {}
  try { child.kill() } catch {}
  await sleep(300)
  try { fs.rmSync(profile, { recursive: true, force: true }) } catch {}
}
