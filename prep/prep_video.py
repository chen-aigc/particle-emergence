# -*- coding: utf-8 -*-
"""从源视频选一段 → 裁黑边 → 去烧死字幕（cv2.inpaint）→ 输出作图用的底图。

用法:
    python prep/prep_video.py --src ... --t 0.3 --out work/people_base.png --rect 670,420,1320,575 --rect 820,575,1160,660
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# 1920x1080 下画面有效区域（上下黑边之外）
CROP_Y0, CROP_Y1 = 118, 950
# 中央两行字幕的矩形（x0,y0,x1,y1）
TEXT_RECTS = [(668, 420, 1325, 578), (818, 575, 1165, 662)]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=r"C:\Users\ASUS\Desktop\11月19日.mp4")
    ap.add_argument("--t", type=float, required=True, help="取哪一秒的帧")
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-inpaint", action="store_true")
    ap.add_argument("--crop", action="store_true", default=True)
    args = ap.parse_args(argv)

    cap = cv2.VideoCapture(args.src)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frame_no = int(round(args.t * fps))
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_no)
    ok, bgr = cap.read()
    cap.release()
    if not ok:
        print("读取帧失败", frame_no)
        return 1
    print("  源帧 #%d (%.2fs) %s" % (frame_no, args.t, bgr.shape))
    img = cv2.resize(bgr, (1920, 1080), interpolation=cv2.INTER_AREA)

    if not args.no_inpaint:
        mask = np.zeros((1080, 1920), dtype=np.uint8)
        for (x0, y0, x1, y1) in TEXT_RECTS:
            mask[y0:y1, x0:x1] = 255
        # 膨胀一点，把文字描边/阴影也盖住
        mask = cv2.dilate(mask, np.ones((11, 11), np.uint8))
        img = cv2.inpaint(img, mask, 7, cv2.INPAINT_TELEA)
        print("  已 inpaint 字幕区（%d 像素）" % int((mask > 0).sum()))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.crop:
        img = img[CROP_Y0:CROP_Y1, :, :]
        print("  裁黑边 → %dx%d" % (img.shape[1], img.shape[0]))
    cv2.imwrite(str(out), img)
    print("  写出", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
