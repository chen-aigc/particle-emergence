# -*- coding: utf-8 -*-
"""用 MiDaS DPT_SwinV2_T_256（单目深度估计）给海报/立绘估深度 → work/poster_depth.npy。

跑法： python prep/depth_poster.py --image work/poster.jpg --out work/poster_depth.npy
依赖：D:\tmp\MiDaS（已 clone）、D:\tmp\MiDaS\weights\dpt_swin2_tiny_256.pt（已下 164MB）、timm
"""
import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
import torchvision
from torchvision.transforms import Compose
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
MIDAS = Path(r"D:\tmp\MiDaS")
WEIGHTS = MIDAS / "weights" / "dpt_swin2_tiny_256.pt"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default=r"D:\deepseek文件区\粒子涌现\work\poster.jpg")
    ap.add_argument("--out", default=r"D:\deepseek文件区\粒子涌现\work\poster_depth.npy")
    ap.add_argument("--vis", default=r"D:\deepseek文件区\粒子涌现\work\poster_depth_vis.png")
    a = ap.parse_args(argv)
    t0 = time.time()
    print("  加载模型 ...")
    model = torch.hub.load(str(MIDAS), "DPT_SwinV2_T_256", source="local", pretrained=False)
    sd = torch.load(str(WEIGHTS), map_location="cpu")
    model.load_state_dict(sd)
    model.eval()
    sys.path.insert(0, str(MIDAS))
    from midas.transforms import Resize, NormalizeImage, PrepareForNet
    # swin256_transform（DPT_SwinV2_T_256 对应）：256×256、mean/std=0.5
    tf = Compose([
        lambda img: {"image": img / 255.0},
        Resize(256, 256, resize_target=None, keep_aspect_ratio=False, ensure_multiple_of=32,
               resize_method="minimal", image_interpolation_method=cv2.INTER_CUBIC),
        NormalizeImage(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5]),
        PrepareForNet(),
        lambda sample: torch.from_numpy(sample["image"]).unsqueeze(0),
    ])
    print("  模型加载 %.1fs" % (time.time() - t0))

    img = Image.open(a.image).convert("RGB")
    W, H = img.size
    img_np = np.asarray(img).astype(np.float32)          # uint8→float 0..255（transform 里再 /255）
    inp = tf(img_np)
    with torch.no_grad():
        pred = model(inp)
    print("  raw pred", tuple(pred.shape))
    if pred.dim() == 3:
        pred = pred.unsqueeze(1)
    elif pred.dim() == 2:
        pred = pred[None, None]
    if pred.shape[-2] < 8:          # 有些版本输出 (N, C, H, W) 但被 squeeze 成一维
        pred = pred.reshape(1, 1, int(round(pred.numel() ** 0.5)), -1)
    with torch.no_grad():
        pred = torch.nn.functional.interpolate(pred, size=(H, W), mode="bicubic", align_corners=False)
    depth = pred[0, 0].cpu().numpy().astype(np.float32)
    print("  depth shape", depth.shape, "min %.3f max %.3f mean %.3f" % (depth.min(), depth.max(), depth.mean()))
    np.save(a.out, depth)
    # 可视化：归一化 0..1 → 蓝(近)→红(远) 风格 colormap
    d = (depth - depth.min()) / (depth.max() - depth.min() + 1e-6)
    vis = cv2.applyColorMap((d * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    cv2.imwrite(a.vis, vis)
    print("  saved", a.out, a.vis, "%.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
