# 粒子涌现 · 一键启动后端（同时托管 web/dist 前端）
# 用法：在项目根目录运行  .\start.ps1   或右键「使用 PowerShell 运行」
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "找不到 .venv。请先在项目根目录执行：" -ForegroundColor Yellow
    Write-Host "  python -m venv .venv"
    Write-Host "  .venv\Scripts\python.exe -m pip install -r requirements.txt"
    exit 1
}
if (-not (Test-Path (Join-Path $root "web\dist\index.html"))) {
    Write-Host "提示：web/dist 不存在，先构建前端：cd web; npm install; npm run build" -ForegroundColor Yellow
}
if (-not (Test-Path (Join-Path $root ".env"))) {
    Write-Host "提示：还没有 .env —— AI 功能可在制作界面「AI 设置」里填自己的 Key，或复制 .env.example 为 .env 填默认 Key。" -ForegroundColor Yellow
}
Write-Host "粒子涌现 -> http://127.0.0.1:8787/   （Ctrl+C 停止）"
& $py -X utf8 -m uvicorn server.app:app --host 127.0.0.1 --port 8787
