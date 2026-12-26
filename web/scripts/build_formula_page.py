# -*- coding: utf-8 -*-
"""把 粒子涌现_公式说明.md 渲染成可读的 HTML 页面（web/public/docs/formula.html）。

为什么：原来「公式 ↗」直链 .md，浏览器把它当纯文本 → 乱码 + 原始 markdown。
这里用 python-markdown 渲染（含表格扩展），套一层和前端一致的深色克制样式 + UTF-8 meta。
用法：python web/scripts/build_formula_page.py
"""
import sys
from pathlib import Path

import markdown

sys.stdout.reconfigure(encoding='utf-8')
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / '粒子涌现_公式说明.md'
DST = ROOT / 'web' / 'public' / 'docs' / 'formula.html'

body = markdown.markdown(SRC.read_text(encoding='utf-8'),
                         extensions=['tables', 'fenced_code', 'sane_lists'])

HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>粒子涌现 · 公式说明</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; background: #0b0d10; color: #dfe5e9;
         font: 15px/1.8 "Segoe UI", "Microsoft YaHei", system-ui, sans-serif; }
  .wrap { max-width: 900px; margin: 0 auto; padding: 28px 24px 80px; }
  .back { display: inline-block; color: #a9c7d6; text-decoration: none; font-size: 13.5px; margin-bottom: 22px; }
  .back:hover { text-decoration: underline; }
  h1 { font-size: 28px; line-height: 1.3; margin: 0 0 16px; color: #f2f5f7; font-weight: 600; }
  h2 { font-size: 21px; margin: 40px 0 12px; padding-top: 14px; border-top: 1px solid rgba(255,255,255,.1); color: #f2f5f7; font-weight: 600; }
  h3 { font-size: 17px; margin: 26px 0 8px; color: #eef2f5; font-weight: 600; }
  p { margin: 10px 0; }
  a { color: #a9c7d6; }
  blockquote { margin: 12px 0; padding: 4px 16px; border-left: 2px solid rgba(255,255,255,.18); color: #909aa3; }
  code { font-family: "Cascadia Mono", Consolas, monospace; font-size: .9em; background: rgba(255,255,255,.06); padding: 1px 5px; border-radius: 4px; }
  pre { background: #0f1318; border: 1px solid rgba(255,255,255,.08); border-radius: 8px; padding: 14px 16px; overflow: auto; }
  pre code { background: none; padding: 0; font-size: 12.5px; line-height: 1.6; }
  table { border-collapse: collapse; width: 100%; margin: 14px 0; font-size: 13.5px; display: block; overflow-x: auto; }
  th, td { border: 1px solid rgba(255,255,255,.1); padding: 6px 10px; text-align: left; vertical-align: top; }
  th { background: rgba(255,255,255,.04); font-weight: 600; }
  hr { border: 0; border-top: 1px solid rgba(255,255,255,.1); margin: 28px 0; }
  ul, ol { padding-left: 22px; }
  li { margin: 4px 0; }
  .foot { margin-top: 48px; font-size: 12px; color: #64707a; }
</style>
</head>
<body>
<div class="wrap">
  <a class="back" href="/">← 返回粒子涌现</a>
__BODY__
  <div class="foot">原始 markdown：<a href="/docs/formula.md">/docs/formula.md</a> · 由 web/scripts/build_formula_page.py 生成</div>
</div>
</body>
</html>
"""
DST.write_text(HTML.replace('__BODY__', body), encoding='utf-8')
print('wrote', DST, len(body), 'chars html')
