<script setup>
const steps = [
  {
    n: '01', t: 'Python 生成点云', d: '每个镜头一个生成器（星海 / 光树 / 文字 / 蝴蝶 / 海报…）→ PTC1 二进制：24B 头 + pos f32 + color u8 + size f32，19 字节/粒。',
    s: '500M 粒 → 8.85 GB，memmap 流式 180s',
  },
  {
    n: '02', t: 'C++17 粒子渲染器', d: '16 线程 CPU：双线性 / 高斯 splat → 1/4 降采样 bloom ×2 → 1−e^(−v) 色调映射 → gamma 2.2。相机 / 自转差速 / 扇翅 / 大爆炸 / 三层冲击环 / 蓄能 / mmap。',
    s: '单帧：20M 0.55s · 100M 4.1s · 200M 10.2s · 500M 20.6s',
  },
  {
    n: '03', t: 'Go 调度器', d: '读 manifest → worker 池逐帧渲染（断点续渲、失败重试）→ ffmpeg libx264 crf16 编码 → 多镜头按序 concat。',
    s: '500M 120 帧 = 29.4 分钟（mmap 2×8 线程）',
  },
  {
    n: '04', t: '后期：HUD / 光斑 / 色散', d: 'R/B 通道 ±0.16% 色散、横向 anamorphic 拉丝 + 6 个 ghost + 星芒；雷达 / 数据流 / 波形 / SCAN / LOCKED 闪白逐帧合成。坐标真算：点云里的 4 个地标粒子（核心 / 两条旋臂 / 外缘）复刻 gather→spin→bang→相机投影，每帧输出 x,z,r,px 与准星；雷达 6 个 blip 来自真实亮点。',
    s: '色散 + 光斑 + HUD：120 帧 ≈ 40s · 地标投影 60 行 Python',
  },
  {
    n: '05', t: '模块 & 配方', d: '15 个模块 = 15 个可插拔片段；配方 = 模块 id 序列 + 每处 xfade 转场 + 淡入淡出 + crf。改 JSON 即可重拼，不重渲。',
    s: 'final_3d 21.8s · final_all 32.6s · 拼片 40–90s',
  },
  {
    n: '06', t: 'Vue 3 前端', d: '这个页面：模块库（悬停预览 / 点击播放）、成片时间线、拼片器（排序 / 换转场 / 导出配方 / 复制渲染命令）。Vite 直接服务 out/ 里的成片（Range seek）。',
    s: 'Vue 3.5 + Vite 6 · 无 UI 框架 · 零外部字体',
  },
]
const nums = [
  { v: '15', s: '模块 MODULES' },
  { v: '3', s: '成片 RECIPES' },
  { v: '500,000,000', s: '最大粒子峰值' },
  { v: '18.5 GB', s: '点云数据（shots/）' },
]
</script>

<template>
  <section class="sec" id="pipeline">
    <div class="container">
      <div class="sec-head">
        <div>
          <div class="eyebrow">04 // UNDER THE HOOD</div>
          <h2 class="sec-title">幕后 <em>从 5 亿粒到一个网页</em></h2>
          <p class="sec-desc">一台 15.2GB 内存 / 16 线程 / RTX 3060 6GB 的机器（没用 CUDA，纯 CPU）：Python 造粒 → C++ 渲 → Go 调度 → 后期 → 配方拼片 → Vue 呈现。</p>
        </div>
        <div class="sec-index">PIPELINE · 6 STAGES</div>
      </div>

      <div class="pipe">
        <div class="pstep" v-for="s in steps" :key="s.n">
          <div class="pn">STAGE {{ s.n }}</div>
          <h4>{{ s.t }}</h4>
          <p>{{ s.d }}</p>
          <div class="pstat">{{ s.s }}</div>
        </div>
      </div>

      <div class="pnums">
        <div class="pnum" v-for="n in nums" :key="n.s"><b>{{ n.v }}</b><span>{{ n.s }}</span></div>
      </div>
    </div>
  </section>
</template>
