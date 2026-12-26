import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const OUT_DIR = path.resolve(__dirname, '..', 'out')
const MIME = {
  '.mp4': 'video/mp4', '.webm': 'video/webm', '.gif': 'image/gif',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.json': 'application/json',
}

// 直接服务 ../out 里的成片（支持 Range，视频可拖动 seek）；dev / preview 都用，不复制 4GB 素材
function mediaServer() {
  const handler = (req, res, next) => {
    if (!req.url || !req.url.startsWith('/media/')) return next()
    const rel = decodeURIComponent(req.url.split('?')[0].slice('/media/'.length))
    const file = path.normalize(path.join(OUT_DIR, rel))
    if (!file.startsWith(OUT_DIR) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      res.statusCode = 404
      return res.end('404')
    }
    const stat = fs.statSync(file)
    const ext = path.extname(file).toLowerCase()
    const head = {
      'Content-Type': MIME[ext] || 'application/octet-stream',
      'Accept-Ranges': 'bytes',
      'Cache-Control': 'public, max-age=3600',
    }
    const range = req.headers.range
    if (range) {
      const m = /bytes=(\d*)-(\d*)/.exec(range)
      let start = m && m[1] ? parseInt(m[1], 10) : 0
      let end = m && m[2] ? parseInt(m[2], 10) : stat.size - 1
      if (Number.isNaN(start) || start < 0) start = 0
      if (Number.isNaN(end) || end >= stat.size) end = stat.size - 1
      if (start > end) {
        res.statusCode = 416
        return res.end()
      }
      res.writeHead(206, {
        ...head,
        'Content-Range': `bytes ${start}-${end}/${stat.size}`,
        'Content-Length': end - start + 1,
      })
      fs.createReadStream(file, { start, end }).pipe(res)
    } else {
      res.writeHead(200, { ...head, 'Content-Length': stat.size })
      fs.createReadStream(file).pipe(res)
    }
  }
  return {
    name: 'out-media-server',
    configureServer(server) { server.middlewares.use(handler) },
    configurePreviewServer(server) { server.middlewares.use(handler) },
  }
}

export default defineConfig({
  plugins: [vue(), mediaServer()],
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8787' } },
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8787' } },
})
