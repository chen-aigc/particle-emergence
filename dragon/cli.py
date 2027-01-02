# -*- coding: utf-8 -*-
"""dragon CLI —— `python -m dragon <command>`

  list                              列出动作模块（公式 + AI）、配色、管线模块
  rig                               重新自动绑骨架（auto_rig → work/dragon/rig.npz + 预览）
  sample --particles N --palette P  重新采样粒子点云（palette: gold / teal）
  cloud  --src X.bin                生成飞行帧点云（头朝 +x）+ 尾迹
  run    --action NAME ...          渲染动作 → out/<name>.mp4 + gif + 静帧 + 联系表
"""
import argparse
import json
import sys
import time

from . import assets


def cmd_list(args):
    from .actions import list_actions
    from .palettes import PALETTES
    acts = sorted(list_actions(), key=lambda a: (0 if a.kind == "ai" else 1, a.name))
    print("动作模块（--action 可选）:")
    print("  %-12s %-8s %-26s %s" % ("name", "kind", "title", "description"))
    for a in acts:
        print("  %-12s %-8s %-26s %s" % (a.name, a.kind, a.title, a.desc))
    print("\n配色 palette（--palette 可选）:")
    for k, p in PALETTES.items():
        print("  %-8s %s" % (k, p.get("title", "")))
    if args.json:
        print(json.dumps({"actions": [{"name": a.name, "kind": a.kind, "title": a.title, "desc": a.desc,
                                       "camera": a.camera, "source": a.source} for a in acts],
                          "palettes": list(PALETTES)}, ensure_ascii=False, indent=1))
    print("\n管线模块（dragon/）: assets · rig_auto(自动绑骨架) · sampling(采样+配色) · palettes · clouds(飞行帧+尾迹) ·"
          "\n                    kinematics(骨架FK+LBS) · actions(公式+AI动作) · post(grade+星空) · render · cli")
    print("示例: python -m dragon run --action approach --out out/dragon_flight_v6")
    return 0


def cmd_rig(args):
    from .rig_auto import main as rig_main
    argv = []
    if args.ds_thr is not None:
        argv += ["--ds-thr", str(args.ds_thr)]
    return rig_main(argv)


def cmd_sample(args):
    from .sampling import sample_dragon
    sample_dragon(particles=args.particles, out=args.out, palette=args.palette, seed=args.seed, look=args.look)
    return 0


def cmd_cloud(args):
    from .clouds import build_flight_cloud
    build_flight_cloud(args.src, dst=args.dst, trail=args.trail, seed=args.seed, palette=args.palette)
    return 0


def cmd_run(args):
    from .render import render_action
    t0 = time.time()
    res = render_action(args.action, frames=args.frames, fps=args.fps, out=args.out, cloud=args.cloud,
                        threads=args.threads, stars=not args.no_stars, make_gif=not args.no_gif, sheet=not args.no_sheet)
    if res is None:
        return 1
    print("  done in %.1fs" % (time.time() - t0))
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="python -m dragon", description="东方龙粒子飞行 · 模块化管线")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="列出动作模块 / 配色 / 管线模块")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("rig", help="自动绑骨架（auto_rig）")
    p.add_argument("--ds-thr", type=float, default=None)
    p.set_defaults(fn=cmd_rig)

    p = sub.add_parser("sample", help="采样粒子点云（PTC1 + s.u8）")
    p.add_argument("--particles", type=int, default=5_000_000)
    p.add_argument("--palette", default="gold")
    p.add_argument("--look", default="solid", choices=["solid", "star", "star2"], help="粒子质感预设")
    p.add_argument("--out", default=None)
    p.add_argument("--seed", type=int, default=20261220)
    p.set_defaults(fn=cmd_sample)

    p = sub.add_parser("cloud", help="生成飞行帧点云（头朝 +x）+ 尾迹")
    p.add_argument("--src", required=True)
    p.add_argument("--dst", default=None)
    p.add_argument("--trail", type=int, default=120000)
    p.add_argument("--palette", default="gold")
    p.add_argument("--seed", type=int, default=20261220)
    p.set_defaults(fn=cmd_cloud)

    p = sub.add_parser("run", help="渲染动作")
    p.add_argument("--action", default="ai_swoop")
    p.add_argument("--frames", type=int, default=180)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--out", default=None)
    p.add_argument("--cloud", default=None)
    p.add_argument("--threads", type=int, default=16)
    p.add_argument("--no-stars", action="store_true")
    p.add_argument("--no-gif", action="store_true")
    p.add_argument("--no-sheet", action="store_true")
    p.set_defaults(fn=cmd_run)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
