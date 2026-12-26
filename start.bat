@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 找不到 .venv。请先执行：
  echo   python -m venv .venv
  echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)
echo 粒子涌现 -^> http://127.0.0.1:8787/   （Ctrl+C 停止）
start "" "http://127.0.0.1:8787/"
".venv\Scripts\python.exe" -X utf8 -m uvicorn server.app:app --host 127.0.0.1 --port 8787
pause
