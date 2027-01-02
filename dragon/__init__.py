# -*- coding: utf-8 -*-
"""dragon —— 东方龙粒子飞行「模块化」管线

模块划分（每一层都能单独替换 / 新增，见 dragon/README.md）：
  assets      路径与资产定位
  rig_auto    自动绑骨架（mesh → 41 关节骨架 + top-4 蒙皮权重）        `python -m dragon rig`
  sampling    2 亿 / 500 万 粒子采样 + 配色（palette 模块化）             `python -m dragon sample`
  palettes    配色方案注册表：gold（赤金/朱红/青蓝）· teal（青绿参考色）
  kinematics  骨架 FK + LBS 蒙皮（把参数化动作变成每粒坐标）
  actions     动作模块：公式动作（flyby / approach） + AI 动作（dragon/actions/*.json 关键帧）
  render      相机/曝光 + 渲染器调用 + grade/星空后期 → mp4/gif/静帧
  cli         `python -m dragon list | sample | rig | run`
"""
__version__ = "1.0"
