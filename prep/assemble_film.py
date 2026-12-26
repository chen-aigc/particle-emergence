# -*- coding: utf-8 -*-
"""模块化拼片器：film/modules.json（模块表）+ film/recipes.json（配方）→ out/<recipe>.mp4

模块 = 一个现成的 1080p30 视频片段（out/*.mp4，含 3D 镜头 / 片头片尾卡 / 旧五段）。
配方 = 有序的模块列表 + 转场名 + 淡入淡出 + crf。

用法：
    python prep/assemble_film.py --list
    python prep/assemble_film.py --recipe final_3d
    python prep/assemble_film.py --recipe final_3d --set galaxy100m_final=galaxy500m_final --out out/final_3d_5e.mp4
    python prep/assemble_film.py --recipe final_all --no-gif --no-sheet
    python prep/assemble_film.py --recipe final_3d --dry        # 只算时间线，不渲染

新增模块：把 mp4 放进 out/ → 在 film/modules.json 加一条 {title,file,kind,at}
新增配方：在 film/recipes.json 加 {title, modules:[...], transitions:[...], transition:0.4, fade_in, fade_out, crf}
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
FILM = ROOT / "film"

CY = (150, 232, 236)


def tool(name):
    p = shutil.which(name)
    if p:
        return p
    import glob
    hits = glob.glob(r"C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg*\**\%s.exe" % name, recursive=True)
    if hits:
        return hits[0]
    raise SystemExit("找不到 " + name)


def load_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))   # 容忍 Windows 记事本/PowerShell 写出的 BOM


def probe(ffprobe, path):
    r = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height,r_frame_rate:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffprobe 失败: %s" % path)
    j = json.loads(r.stdout)
    st = j["streams"][0]
    num, den = st["r_frame_rate"].split("/")
    fps = float(num) / float(den) if float(den) else 30.0
    return {"dur": float(j["format"]["duration"]), "w": int(st["width"]), "h": int(st["height"]), "fps": fps}


def print_list(reg, recipes):
    print("模块 (%d)：" % len(reg["modules"]))
    for k, v in reg["modules"].items():
        f = OUT / v["file"]
        tag = "✓" if f.exists() else "✗ 缺文件"
        print("  %-18s %-8s %-28s %-22s %s" % (k, v.get("kind", ""), v.get("title", ""), v.get("file", ""), tag))
    print("\n配方 (%d)：" % len(recipes["recipes"]))
    for k, v in recipes["recipes"].items():
        print("  %-14s %-42s %2d 模块  · %s" % (k, v.get("title", ""), len(v["modules"]), " → ".join(v["modules"])))


def make_sheet(ffmpeg, items, total, out_png, cols=4):
    """每个模块取一张静帧拼成 contact sheet。"""
    tmp = Path(tempfile.mkdtemp(prefix="sheet_"))
    tiles = []
    font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
    fsm = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 13)
    for i, it in enumerate(items):
        at = min(max(0.05, it.get("at", 1.5)), max(0.05, it["dur"] - 0.1))
        fp = tmp / ("t_%02d.png" % i)
        subprocess.run([ffmpeg, "-y", "-ss", "%.3f" % at, "-i", str(it["path"]), "-frames:v", "1", str(fp)],
                       capture_output=True)
        if fp.exists():
            tiles.append((it, Image.open(fp).convert("RGB").resize((480, 270), Image.LANCZOS)))
        else:
            tiles.append((it, Image.new("RGB", (480, 270), (10, 12, 18))))
    rows = (len(tiles) + cols - 1) // cols
    W = cols * 480
    H = rows * (270 + 50)
    sheet = Image.new("RGB", (W, H), (8, 9, 13))
    d = ImageDraw.Draw(sheet)
    for i, (it, im) in enumerate(tiles):
        x = (i % cols) * 480
        y = (i // cols) * 320
        sheet.paste(im, (x, y))
        d.text((x + 8, y + 274), "%02d  %s" % (i + 1, it["title"]), font=font, fill=(228, 238, 242))
        d.text((x + 8, y + 297), "%s  ·  %.1fs  ·  @%.1fs" % (it["id"], it["dur"], it["start"]), font=fsm, fill=(140, 190, 200))
    sheet.save(out_png)
    shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--recipe", default=None)
    ap.add_argument("--recipe-json", default=None, help="从导出的配方 JSON 文件直接拼（前端的「导出配方 JSON / 复制渲染命令」用这个）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--set", action="append", default=[], metavar="OLD=NEW", help="把配方里的模块 OLD 换成 NEW")
    ap.add_argument("--dry", action="store_true", help="只打印时间线")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--no-gif", action="store_true")
    ap.add_argument("--no-sheet", action="store_true")
    ap.add_argument("--crf", type=int, default=None)
    a = ap.parse_args(argv)

    reg = load_json(FILM / "modules.json")
    recipes = load_json(FILM / "recipes.json")
    if a.recipe_json:
        rj = load_json(a.recipe_json)
        rname = rj.get("name") or Path(a.recipe_json).stem
        recipes["recipes"][rname] = rj
        a.recipe = rname
    if a.list:
        print_list(reg, recipes)
        return 0
    if not a.recipe:
        ap.error("需要 --recipe NAME（--list 看有哪些）")
    if a.recipe not in recipes["recipes"]:
        raise SystemExit("没有配方 %r；可选：%s" % (a.recipe, ", ".join(recipes["recipes"])))
    rc = recipes["recipes"][a.recipe]
    mods = list(rc["modules"])
    mods = [m if not any(m == s.split("=", 1)[0] for s in a.set) else dict(s.split("=", 1) for s in a.set)[m] for m in mods]
    n = len(mods)
    ff = tool("ffmpeg")
    ffp = tool("ffprobe")

    items = []
    for m in mods:
        if m not in reg["modules"]:
            raise SystemExit("未知模块 %r（检查 film/modules.json）" % m)
        r = reg["modules"][m]
        p = OUT / r["file"]
        if not p.exists():
            raise SystemExit("模块 %s 文件不存在：%s" % (m, p))
        pr = probe(ffp, p)
        items.append(dict(id=m, title=r.get("title", m), kind=r.get("kind", ""), file=r["file"], path=p,
                          dur=pr["dur"], w=pr["w"], h=pr["h"], fps=pr["fps"], at=r.get("at", 1.5)))

    # 可选：每个镜头的裁剪 / 变速（params[i] = {start, end, speed}，单位为源片秒；不传 = 原片整段 1×）
    params = rc.get("params") or []
    for i, it in enumerate(items):
        p = params[i] if i < len(params) and isinstance(params[i], dict) else {}
        src = it["dur"]
        try:
            st = float(p.get("start", 0) or 0)
        except Exception:
            st = 0.0
        en_raw = p.get("end")
        try:
            en = float(en_raw) if en_raw not in (None, "", 0) else src
        except Exception:
            en = src
        try:
            sp = float(p.get("speed", 1) or 1)
        except Exception:
            sp = 1.0
        st = max(0.0, min(st, max(0.0, src - 0.05)))
        en = max(st + 0.05, min(en, src))
        sp = max(0.25, min(4.0, sp))
        it["src_dur"] = src
        it["trim_start"] = round(st, 3)
        it["trim_end"] = round(en, 3)
        it["speed"] = sp
        it["dur"] = round((en - st) / sp, 4)

    T = float(rc.get("transition", 0.4))
    trans = list(rc.get("transitions", []))
    if len(trans) < n - 1:
        trans += ["fade"] * (n - 1 - len(trans))
    trans = trans[:n - 1]
    for i, it in enumerate(items):
        it["start"] = sum(x["dur"] for x in items[:i]) - i * T
        it["end"] = it["start"] + it["dur"]
    total = sum(x["dur"] for x in items) - (n - 1) * T
    fade_in = float(rc.get("fade_in", 0.5))
    fade_out = float(rc.get("fade_out", 0.6))
    crf = a.crf if a.crf is not None else int(rc.get("crf", 17))

    print("配方 %s —— %s" % (a.recipe, rc.get("title", "")))
    print("  %2s %-18s %-28s %8s %8s  %s" % ("#", "模块", "标题", "开始", "时长", "转场→"))
    for i, it in enumerate(items):
        tr = trans[i] if i < n - 1 else ""
        print("  %2d %-18s %-28s %7.2fs %7.2fs  %s" % (i + 1, it["id"], it["title"], it["start"], it["dur"], tr))
    print("  合计 %.2fs（%d 模块，转场 %.2fs × %d，淡入 %.2f / 淡出 %.2f）" % (total, n, T, n - 1, fade_in, fade_out))
    if a.dry:
        return 0

    outp = Path(a.out) if a.out else OUT / (a.recipe + ".mp4")
    # ---- ffmpeg 滤镜图：统一规格 → xfade 链 → 首尾 fade ----
    cmd = [ff, "-y"]
    for it in items:
        cmd += ["-i", str(it["path"])]
    parts = []
    W, H, FPS = reg.get("width", 1920), reg.get("height", 1080), reg.get("fps", 30)
    for i, it in enumerate(items):
        pre = ""
        if (abs(it.get("trim_start", 0)) > 1e-6
                or abs(it.get("trim_end", it["src_dur"]) - it["src_dur"]) > 1e-6
                or abs(it.get("speed", 1.0) - 1.0) > 1e-6):
            pre = "trim=start=%.3f:end=%.3f,setpts=(PTS-STARTPTS)/%.4f," % (
                it["trim_start"], it["trim_end"], it["speed"])
        parts.append(("[%d:v]%sscale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black,"
                      "setsar=1,fps=%d,format=yuv420p,settb=AVTB,setpts=PTS-STARTPTS[v%d]")
                     % (i, pre, W, H, W, H, FPS, i))
    prev = "v0"
    for i in range(1, n):
        off = sum(x["dur"] for x in items[:i]) - i * T
        nxt = "x%d" % i
        parts.append("[%s][v%d]xfade=transition=%s:duration=%.3f:offset=%.3f[%s]" % (prev, i, trans[i - 1], T, off, nxt))
        prev = nxt
    parts.append("[%s]fade=t=in:st=0:d=%.2f,fade=t=out:st=%.3f:d=%.2f[vout]" % (prev, fade_in, total - fade_out, fade_out))
    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-movflags", "+faststart", str(outp)]
    print("  渲染中…", flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("xfade/encode 失败：\n" + r.stderr[-1500:])
        return 1
    print("  成片 → %s  (%.1fs, %.1f MB)" % (outp, total, outp.stat().st_size / 1048576))

    # ---- 时间线 json ----
    tl = dict(recipe=a.recipe, title=rc.get("title", ""), total=round(total, 3), fps=FPS,
              transition=T, transitions=trans, fade_in=fade_in, fade_out=fade_out,
              modules=[dict(id=it["id"], title=it["title"], file=it["file"], start=round(it["start"], 3),
                            dur=round(it["dur"], 3), end=round(it["end"], 3)) for it in items])
    (OUT / (outp.stem + "_timeline.json")).write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- gif ----
    if not a.no_gif:
        gif = OUT / (outp.stem + "_preview.gif")
        subprocess.run([ff, "-y", "-i", str(outp), "-vf",
                        "fps=12,scale=420:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
                        str(gif)], capture_output=True)
        print("  gif → %s" % gif.name)
    # ---- contact sheet ----
    if not a.no_sheet:
        make_sheet(ff, items, total, OUT / (outp.stem + "_contact.png"))
        print("  contact sheet → %s_contact.png" % outp.stem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
