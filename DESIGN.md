---
name: GFP Studio
description: 层迹 Foldline，GFP Studio 的白瓷绘图工作台。画纸居中，参数分区，支持论文绘图、方法对照和审查。
colors:
  primary: "#262628"
  deep: "#111113"
  wash: "#e9e9ed"
  red: "#ad2825"
  ink: "#1d1d1f"
  text: "#39393d"
  muted: "#626269"
  hair: "#dedee3"
  border: "#8b8b91"
  ground: "#f5f5f7"
  paper: "#ffffff"
  focus: "#48484d"
  dot: "#cdcdd3"
typography:
  headline:
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "24px"
    fontWeight: 600
    lineHeight: 1.333333
    letterSpacing: "-0.02em"
  plot-title:
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "20px"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "-0.015em"
  wordmark:
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.03em"
  title:
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "0em"
  body:
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.571429
    letterSpacing: "0em"
  navigation:
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "14px"
    fontWeight: 500
    lineHeight: 1.428571
    letterSpacing: "0em"
  label:
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.538462
    letterSpacing: "0em"
  action:
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "13px"
    fontWeight: 600
    lineHeight: 1.538462
    letterSpacing: "0em"
  caption:
    fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, sans-serif'
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "0.01em"
  code:
    fontFamily: 'ui-monospace, "SFMono-Regular", Consolas, "Liberation Mono", monospace'
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.538462
    letterSpacing: "0em"
rounded:
  segment: "4px"
  control: "8px"
  card: "12px"
  dialog: "16px"
spacing:
  micro: "4px"
  icon: "8px"
  pair: "12px"
  compact: "16px"
  gallery: "20px"
  section: "24px"
  gutter: "32px"
  area: "40px"
  block: "48px"
  frame: "64px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.paper}"
    typography: "{typography.action}"
    rounded: "{rounded.control}"
    height: "36px"
    padding: "0px 16px"
  button-primary-hover:
    backgroundColor: "{colors.deep}"
    textColor: "{colors.paper}"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.text}"
    typography: "{typography.action}"
    rounded: "{rounded.control}"
    height: "36px"
    padding: "0px 16px"
  button-danger:
    backgroundColor: "{colors.red}"
    textColor: "{colors.paper}"
    typography: "{typography.action}"
    rounded: "{rounded.control}"
    height: "36px"
    padding: "0px 16px"
  button-icon:
    textColor: "{colors.muted}"
    rounded: "{rounded.control}"
    size: "32px"
  field:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    height: "36px"
    padding: "0px 12px"
  navigation:
    backgroundColor: "{colors.paper}"
    height: "64px"
  dock-link:
    textColor: "{colors.muted}"
    typography: "{typography.caption}"
    rounded: "{rounded.card}"
  filter-selected:
    backgroundColor: "{colors.wash}"
    textColor: "{colors.deep}"
    rounded: "{rounded.control}"
    height: "40px"
    padding: "0px 12px"
  source-selected:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.action}"
    rounded: "{rounded.segment}"
    height: "32px"
  figure-card:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
  audit-toggle:
    textColor: "{colors.muted}"
    typography: "{typography.label}"
  audit:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.text}"
    padding: "16px 24px"
  brand:
    size: "36px"
    typography: "{typography.wordmark}"
  rail:
    width: "224px"
  rail-compact:
    width: "208px"
  panel-min:
    width: "320px"
  panel-max:
    width: "400px"
  dialog:
    width: "512px"
    rounded: "{rounded.dialog}"
---

# 层迹 Foldline 视觉与排版规范

## Overview

**白瓷版 1.0　·　2026-12-15　·　项目默认规范**

**层迹 Foldline** 是界面品牌，工程与发行名称沿用 GFP Studio。启动后先展示单炮记录合成示例，主图居中，工具和参数分列两侧。工作台、图型库、导出记录、数据管理、MCP 配置、帮助页及后续新增界面采用同一套白瓷标志、字体和布局。图内遵循科研规范。可翻阅[图解版](output/pdf/gfp-design-standard.pdf)或打开[可打印的网页](docs/design.html)。

- 变更前读取本文件和 [项目约定](AGENTS.md)。用户指定的视觉或期刊要求适用于对应交付物，保留科学含义，记录例外缘由。
- 上方 YAML 定义界面颜色、字阶、间距、圆角和控件尺寸。`scripts/build/design_tokens.py` 将它编译为 [web/assets/css/tokens.css](web/assets/css/tokens.css)。避免在页面和组件里另起一套样式。
- 所有屏幕尺寸以浏览器初始字号 16 px、100% 缩放为基准。字体、主要间距和固定栏宽使用 rem，断点使用 em。浏览器缩放或改变默认字号时按可用空间重新排布。论文文字以 pt 计，图幅以英寸计。

## Colors

| 角色 | 色值 | 用途 |
|---|---|---|
| 石墨 `primary` | `#262628` | 主操作、当前页标记 |
| 深墨 `deep` | `#111113` | 主操作悬停、选中文字 |
| 银灰 `wash` | `#E9E9ED` | 选中底色、选区 |
| 警示红 `red` | `#AD2825` | 错误、危险操作 |
| 墨黑 `ink` | `#1D1D1F` | 标题、输入值、品牌字标 |
| 正文灰 `text` | `#39393D` | 正文、标签、表格 |
| 次级灰 `muted` | `#626269` | 说明、占位符、单位、时间 |
| 分隔灰 `hair` | `#DEDEE3` | 静态分隔线、次按钮边框 |
| 边框灰 `border` | `#8B8B91` | 输入框、滑块手柄、开关边界 |
| 雾灰 `ground` | `#F5F5F7` | 页面底色、表头、参数页签底色 |
| 瓷白 `paper` | `#FFFFFF` | 纸面、导航、面板、卡片 |
| 焦点灰 `focus` | `#48484D` | 焦点轮廓、键盘操作 |
| 浅灰 `dot` | `#CDCDD3` | 关闭状态的开关底色、滚动条 |

**适用范围**　标志、导航、交互状态和文档装饰不用绿色或青绿色。操作靠明暗、字重、边线、图形与文字共同区分。危险动作和出错提示才用红色，并写出原因或操作。选中收藏用实心星，未收藏用轮廓。科研图件内部保留物理量配色。图例、方法线和色图选择器内的实际色带沿用科研色图。

屏幕普通文本与背景对比度至少 4.5∶1。键盘焦点、可操作轮廓与相邻底色至少 3∶1。分隔线只划分区域。弱化说明用指定灰色，不能靠整体降低透明度来表示正文层级。

## Typography

### 界面字阶

| 用途与样式名 | 字号 / 行高（px） | 字重 | 字距 | 使用位置 |
|---|---:|---:|---:|---|
| 页面标题 `headline` | 24 / 32 | 600 | -0.02em | 图型库、数据管理、导出记录 |
| 工作台标题 `plot-title` | 20 / 28 | 600 | -0.015em | 绘图工作台、对话框、小屏页名 |
| 品牌字标 `wordmark` | 20 / 24 | 700 | -0.03em | 顶栏中的 Foldline |
| 分组标题 `title` | 16 / 24 | 600 | 0 | 图型名称、参数组名、记录标题 |
| 正文 `body` | 14 / 22 | 400 | 0 | 普通说明、操作指引、输入值 |
| 导航 `navigation` | 14 / 20 | 500 | 0 | 参数页签和桌面学科筛选 |
| 标签 `label` | 13 / 20 | 400 | 0 | 表单标签、英文副题、数据单元格 |
| 操作 `action` | 13 / 20 | 600 | 0 | 按钮、文字操作、表头与审查标题 |
| 辅助 `caption` | 12 / 18 | 400 | 0.01em | 主导航图标下的短标签、计数、时间、脚注和坐标读数 |
| 等宽文本 `code` | 13 / 20 | 400 | 0 | MCP 配置、路径和代码 |

- 西文优先采用系统字体。苹果设备用系统界面字体和苹方，Windows 用 Segoe UI 与微软雅黑，其他平台允许 Noto Sans CJK SC 和系统无衬线字体。保持自动光学尺寸，禁止横向压字、伪斜体和下载字体依赖。
- 等宽文本按平台选 ui-monospace、SFMono-Regular、Consolas、Liberation Mono。表格和缩放读数用等宽数字，方法名左对齐，数值右对齐。代码可在容器内换行，保留可复制的原文。
- 一个页面只设一个一级标题。卡片中文名在上、英文原名在下。参数页签选中时由 500 加强至 600。主导航图标下的短标签采用 12/18、400，当前页加重至 600。800 px 及以下，图型库页名改用 20/28，工作台图名改用 16/24，来源另起一行，用 12/18。学科筛选改用 13/20，选中时加重至 600。普通说明采用 14/22，参数旁的说明用 13/20。
- 中文正文用全角标点，数字与拉丁单位间留空格，数字和单位尽量不拆行。范围写作“0.3 至 7.2 km”，尺寸用乘号“7 × 5.7 in”，有负号的测量值清楚区分正负。CSV、配置、API 和代码保持机器可解析的原文。
- 连续帮助文字每行目标 32 至 38 个汉字或约 65 至 75 个拉丁字符。短标题不拉大字距来填满行。英文图名、长路径和文件名允许断行。

### 论文图件

论文版式以[科研绘图主技能](skills/geophysics-forward-plotting/SKILL.md)和[图件审查](skills/figure-review/SKILL.md)为准。这里列出工作台输出的查阅值。科研排版变更先更新对应技能与可执行包，再同步本节和图解手册。

| 元素 | 排印标准 |
|---|---|
| 英文与数字 | Times New Roman 优先，STIXGeneral 备用。数学采用 STIX。中文按已安装字形回退，缺字先解决字体再导出 |
| 总图题、面板标题 | 14 pt、13 pt。面板按行从左到右依次标 (a)、(b)、(c)、(d) |
| 坐标轴、色标标题 | 11 pt。名称跟单位，如 Distance (km)、Time (s) |
| 主刻度、常规标注 | 10 pt。刻度向内，轴线约 0.7 pt |
| 辅助信息 | 图例默认 9 pt。等值线数值、密集图例等确有空间限制时可用 8 pt，最终印刷尺寸复核。正文与主刻度不缩到这个级别 |
| 组图补充标注 | 取线图的差值区副标题 11 pt。三幅对比的统计格标题 12 pt，表格 9.5 pt，表下注释 9 pt。柱端数值 9 pt，基准说明与独立误差公式 10 pt |

## Layout

### 间距和分栏

间距从 **4 px** 起步。4 用于文字内部，8 用于图文和相邻操作，12 用于成对参数，16 用于紧凑内边距，20 用于常规网格，24 用于分区，32 用于内容页边，40、48、64 用于较大的结构尺寸。边线、描边、图标光学修正不套用间距步长。

桌面顶栏高 64，左侧主导航宽 72。以下尺寸单位为 px。W 为基准视口宽度，A 为实际工作区宽度，即扣除主导航和滚动条后的宽度。图型库显示筛选栏，绘图工作台显示参数栏。

| 视口宽度 W | 网格列数 | 图型库筛选栏 | 单侧页边 / 列间距 | 工作台参数栏 |
|---|---:|---:|---:|---|
| W ≥ 2048 | 5 | 224 | 32 / 20 | 400 |
| 1536 ≤ W < 2048 | 4 | 224 | 32 / 20 | 25% A，上限 400 |
| 1152 < W < 1536 | 3 | 224 | 32 / 20 | 25% A，下限 320 |
| 1000 < W ≤ 1152 | 3 | 208 | 24 / 16 | 320 |
| 896 < W ≤ 1000 | 2 | 208 | 24 / 16 | 320 |
| 800 < W ≤ 896 | 2 | 208 | 24 / 16 | 296 |
| 540 < W ≤ 800 | 2 | 横向筛选 | 16 / 16 | 下移到画纸下方 |
| W ≤ 540 | 1 | 横向筛选 | 16 / 12 | 下移到画纸下方 |

**图型库**　搜索位于顶栏中间，清单导出位于右侧。下方的学科筛选与图型区分栏。桌面搜索框和视图切换组高 40，图型区标题行与首排缩略图间隔 24。清单固定单列，长说明换行。

**计算示例**　卡片外宽 = (A − 筛选栏宽 − 2 × 页边 − (列数 − 1) × 列间距) / 列数。无滚动条占位时，1440 宽的卡片为 (1440 − 72 − 224 − 64 − 40) / 3 ≈ 346.67 px。390 宽时筛选栏横排，卡片宽 358 px。

**绘图工作台**　单行顶栏左侧放标志、撤销和重做，中间放图名与来源，右侧收放参数栏并导出。1440 × 900 视口下，主导航右侧可用宽度为 1368，绘图区 1026 × 836、参数栏 342 × 836，宽度比 3∶1。画纸按原比例居中，缩放工具在画纸下方。审查和指标按需展开，最多占绘图区高度的 38%，超长内容局部滚动。收起参数栏后绘图区占满 A。进入专注预览时画布覆盖整个视口，保留缩放与退出操作。

**紧凑布局**　800 及以下，单行顶栏高 60，主导航移到底部，高 60，另加底部安全区。参数移到画纸下方，随页面滚动。审查和指标区高度上限为绘图区的 48%。520 及以下，缩放工具与审查入口分行，审查和指标区高度上限降至 42%。主标题过长时在行末省略，图注和文件名允许折行。数据表、代码和筛选行可独立滚动。整页不得横向溢出。触屏优先采用 44 px 点击区。

**数据和历史**　列表内容宽度为 min(1184 px, 页面宽度 × 94% − 主导航宽度)，在工作区居中。图件预览或文件类型在前，名称和来源置中间，操作在末尾。普通对话框宽 min(512 px, 94vw)，图件对话框宽 min(880 px, 94vw)，高度上限 90dvh。

### 印刷版面与比例

| 图幅 | 物理宽度 | 300 / 450 / 600 dpi 栅格宽度 |
|---|---|---|
| 单栏 | 3.5 in = 88.9 mm | 1050 / 1575 / 2100 px |
| 一栏半 | 5.5 in = 139.7 mm | 1650 / 2475 / 3300 px |
| 双栏 | 7 in = 177.8 mm | 2100 / 3150 / 4200 px |

- 新增单幅图先按高宽比 0.7 至 0.9 试排，长测线、纵向测井、方位图和组图按物理表达调整。工作台既有单幅模板的默认高为 max(2.8, 0.655 × 宽) 英寸，独立误差图另加 0.38 英寸说明区，玫瑰图用正方形。多面板模板按 [render.py](src/geophysics_forward_plotting/studio/figures/render.py) 与[专项技能](skills/multi-method-comparison/SKILL.md)处理。
- 科研技能中的通用图幅建议适用于手工试排。工作台预设为审查摘要、色标和面板标题保留空间，方法对比固定 7 in。两幅为 1 × 2，高 3.45 in。三至四幅为 2 × 2，高 5.7 in。三幅时第四格显示同一选区的误差摘要。附加曲线为 7 × 5.4 in，上下高度比 3∶2。测井、阻抗与耗时对照固定为 7 × 5.7 in。大地电磁响应、重力剖面和并行扩展效率图可以调整图宽，默认图高均为 5.7 in。
- 图幅比例不能代替物理轴比例。地图的局部东、北坐标等比例。时间或深度剖面向下，同组共享坐标范围、全局色限和一条色标。有符号振幅和有符号误差保持对称。独立残差组图在组内共享自己的色限。相对误差写明公式，性能比较写明基准。
- 多方法对比中首幅为参考场 R，其余为预测场 P，独立误差图的输入顺序为 P、R。令 d = P − R，逐点有符号相对误差为 d / max(|R|, 10⁻¹⁰)，整体相对 L2 为 ‖d‖₂ / ‖R‖₂，参考范数为零时标注未定义。耗时加速比 Sᵢ = T₀ / Tᵢ，注明首行基准方法和单位。
- 实时主图使用 240 dpi，导出包内的预览图使用 150 dpi。正式栅格默认 600 dpi，最低 300 dpi。复核 PDF 物理页宽、可读文字、边缘与 PNG 总像素，保留原画幅。图件本体保持直角，绝不将界面圆角、品牌标识或阴影导出。

## Elevation & Depth

画布底色用 sRGB 混合 58% 雾灰与 42% 银灰，纸面用瓷白。层次依靠间距与细线，阴影只用于表示悬停、纸边、浮层与分段选中。可用 1 px 细线和 2 px 焦点环，焦点环偏移 2 px。画布保持纯色。输入即时更新，预览缩放直接跟随操作。普通反馈 160 ms，对话框 200 ms。偏好减少动态效果时取消过渡、位移和动画。

## Shapes

### 标志与字标

[层迹白瓷标志原稿](output/brand/foldline-porcelain.png)为 1254 × 1254 透明 PNG。石墨色 F 的两道横笔沿地层起伏，字形和白瓷方形底座作为整体缩放。使用原稿，不重绘纹理、染色、拉伸、裁切、追加描边或二次套圆角。

- 以完整图标边长 D 为单位。独立展示四边净空至少 D/4。水平组合中，图标与字标留约 D/4，按 4 px 网格取整。成组独立展示时，外围距无关元素至少 D/4。
- 桌面 D = 36，紧凑 D = 32。图标和字标之间固定 8 px。对外展示可使用[矢量字标原稿](output/brand/foldline-wordmark.svg)，工作台顶栏采用系统字体。字标保持 **Foldline**，20/24 px、700，大小写不变，垂直居中。640 px 及以下工作台和图型库隐藏字标，368 px 及以下工作台同时隐藏图标，给编辑命令留空间。数据和记录页在 368 px 及以下使用 16/24 的紧凑字标，304 px 及以下隐藏字标。
- 32 px 及以上使用白瓷原稿。[单色矢量原稿](output/brand/foldline-symbol.svg)采用 100 × 100 坐标，保留 F 的地层曲线。`scripts/build/design_tokens.py` 将其与本规范灰阶合成为[浏览器页签图标](web/assets/media/mark.svg)，最小显示尺寸为 16 px。论文正文和科学图件内不放品牌水印。
- 功能图标统一 24 × 24 坐标，线宽 1.7，圆线帽、圆连接，常规显示为 16 至 21 px，主导航当前项线宽加至 2。分段选项圆角 4，字段和按钮 8，卡片 12，弹窗 16。

## Components

| 组件 | 尺寸、排列与状态 |
|---|---|
| 导航和筛选 | 桌面导航项为 56 × 56，图标在上、短标签在下。当前页加浅灰底，加粗图标与文字。学科行高 40，依次放图标、名称、右对齐计数，选择后用银灰底与半粗体 |
| 图型卡片 | 缩略区域宽高 17∶10，适配方式 contain，含坐标与色标完整可见。白色缩略图下方直接排中英文图注，右侧预留星标空间，标题和副题允许换行 |
| 主操作 | 主要按钮高 36，左右内边距 16，石墨底白字。一个操作组只突出一个主操作。次按钮用白底描边。禁用时不透明度 55%，顶栏图标按钮禁用时为 37% |
| 参数 | 样式与数据分两页，多方法对比和误差图增加分析页。一般字段高 36，标签在上，开关和分辨率与标签同行。分组内边距 24，1152 px 及以下左右减至 20，896 px 及以下再减至 16。两列字段等宽，间隔 12，容器宽度不足 288 px 时改为上下排列 |
| 数据来源 | 分段等分 1∶1，白色选中块，标明合成或导入。不能只靠颜色区分 |
| 审查和错误 | 审查和指标分别展开。切换数据时清空旧图和报告，收到有效结果后开放导出。输入无效时标记对应页签，提示如何修正，保留可见的键盘焦点 |

## Do's and Don'ts

1. **实现前**　先选现有字体角色、分栏和间距。新增规格需说明用途，在此文件统一登记。仅需期刊特例时限定在对应图件，避免影响其他模板。
2. **实现中**　调整 YAML 后执行 `python -m scripts.build.design_tokens`。只修改派生样式会在检查时失败。同步 [.impeccable/design.json](.impeccable/design.json) 的组件样例及[图解源文件](docs/design.html)。
3. **交付前**　执行 `python -m scripts.build.design_tokens --check` 和 `python -m scripts.verify.verify_studio --browser`。检查桌面、临界宽度、窄屏、长文件名、键盘焦点、明暗状态和完整图幅。图件变动另运行 `python -m scripts.verify.verify_layout` 与 `gfp agent-skills validate`。
4. **留证**　有视觉改动时重新截图，运行 `python -m scripts.build.build_design_guide` 更新图解版，同步[工程验收文档](docs/engineering.md)。禁止未经说明在单个页面引入新字号、独立品牌色或随意缩放论文标注。
