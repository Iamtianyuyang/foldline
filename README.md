<p align="center">
  <img src="web/porcelain.png" width="88" height="88" alt="GFP Studio 白瓷标志">
</p>

<h1 align="center">GFP Studio</h1>

<p align="center"><strong>地球物理论文绘图与方法对比工作台</strong></p>

<p align="center">
  <a href="https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/GFP-Studio-0.2.0-windows-x64.zip"><strong>下载 Windows x64 免安装版</strong></a> ·
  <a href="https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/tag/v0.2.0">v0.2.0 发布说明</a> ·
  <a href="https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/GFP-Studio-0.2.0-demo.mp4">高清演示 MP4</a> ·
  <a href="README_en.md">English</a>
</p>

在同一组坐标和色限下比较 2 至 4 个方法，查看残差和横向曲线，再把论文图、误差指标与重绘参数一起导出。工作台在本机运行，覆盖 [9 个方向、43 种图型](docs/catalog.md)。浏览器、Rust 命令行和 MCP 可以共用同一份工作区。

![GFP Studio 图型库实拍，左侧按研究方向筛选，右侧为速度模型、炮集、布格异常、波场快照和方法对比等合成示例](docs/screenshots/gallery.png)

[下载合成数据](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/GFP-0.2.0-samples.zip) · [浏览科研图谱 PDF](output/pdf/geophysics-figure-atlas.pdf) · [查看输入列与单位](docs/catalog.csv) · [使用手册](docs/studio.md) · [全部文档](docs/README.md)

## 启动工作台

**Windows 用户**　下载 [GFP Studio 0.2.0](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/GFP-Studio-0.2.0-windows-x64.zip)，完整解压到可写目录，保留 `runtime` 文件夹。双击 `gfp-studio.exe` 即可打开[本机工作台](http://127.0.0.1:8765/)。包内带有绘图运行时，可以离线使用。退出时在服务窗口按 Ctrl+C。

**从源码启动**　安装 Rust、uv 和 Python 3.12 后，在仓库根目录执行以下命令。自检应返回 `"status": "ok"`。端口和解释器设置见[安装说明](docs/install.md)。

```bash
uv sync --locked --python 3.12 --extra studio --extra cigvis --extra cli
cargo run --locked --release -- doctor
cargo run --locked --release -- serve --open
```

## 演示一　比较波场，定位差异

在“反演与评价”中打开“多方法对比”。保留参考场和三个方法，选择“有符号误差”，再勾选“提取横向曲线与残差”。先看差异集中在哪个区域，再看深度 1.8 km 处各方法的振幅变化。

![实际操作动图，从图型库进入多方法对比，生成残差组图并查看深度 1.8 km 的曲线](docs/demos/compare.gif)

第一幅为参考场 R，其他三幅为预测场 P。主图共用一条色标，残差组图按 P − R 计算，单独使用共享色限。误差指标使用选区内未截幅的数据。详见[公式与基准](docs/studio.md#论文对比)。

[四面板原图](docs/screenshots/comparison.png) · [下载对比图与指标 ZIP](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/GFP-0.2.0-comparison.zip) · [复现压缩包选区的 JSON 请求](examples/studio/comparison.json)

## 演示二　从单炮记录到投稿图件

打开“单炮记录”，放大检查到时，切换灰度色图，勾选 SVG，按 600 dpi 导出并下载完整 ZIP。后续可以从“导出记录”重新绘图。

![实际操作动图，筛选地震勘探图型，放大单炮记录，选择灰度和 SVG 后下载完整 ZIP](docs/demos/publish.gif)

正式导出包含 PNG、PDF 和重绘清单，SVG 可选。方法对比还会写出 `metrics.csv`，开启取线后附带 `profile.csv`。**原始输入需单独保管**，详情见[导出与复现](docs/studio.md#导出与复现)。

## 软件截图

| 单炮记录 | 频谱分析 |
|---|---|
| ![单炮记录，横轴为偏移距，时间向下](docs/screenshots/workbench.png) | ![振幅谱工作台，展示频域曲线与分析参数](docs/screenshots/spectrum.png) |
| **四方法对比与误差指标** | **导出结果和复现参数** |
| ![四方法波场与参考场的误差统计](docs/screenshots/comparison.png) | ![四方法导出完成，提供图件、指标和完整压缩包](docs/screenshots/export.png) |

[三面板示例的残差](docs/screenshots/residuals.png) · [三面板示例的取线](docs/screenshots/profile.png) · [查看窄屏布局](docs/screenshots/mobile.png)

截图与动图均来自真实运行的 GFP Studio，使用的是合成示例。动图增加了鼠标指示并缩短计算等待时间，不能用来估算运行性能。另附[截图记录](docs/screenshots/manifest.json)和[演示录制方法](docs/engineering.md#录制软件演示)。

## 选择工作方式

| 需求 | 入口 |
|---|---|
| 使用自己的 NPY、CSV、BIN、SEG-Y 或 SU 文件 | [数据格式与物理坐标](docs/studio.md#选择输入) |
| 批量出图、按清单重绘 | [Rust 命令行](docs/subsystems/runtime.md) |
| 让科研助手选图、预览和导出 | [MCP 配置与 8 个工具](docs/mcp.md) |
| 直接传数组、执行 YAML、评估方法、查看三维体 | [Python 与 gfp](docs/quickstart.md) |
| 了解产品边界和论文排版 | [产品说明](docs/product.md) · [排版手册](output/pdf/gfp-design-standard.pdf) |
| 参与开发和验收 | [开发规范](AGENTS.md) · [工程经验](LESSONS.md) · [架构](docs/architecture.md) · [子系统](docs/subsystems/README.md) · [验收记录](docs/verification.md) |

工作台面向一维和二维数据，三维体与交互切片使用独立 Python 工作流。Rust 主程序提供本机服务和 MCP，Python 绘图包使用 [CIGVis](https://github.com/JintaoLee-Roger/cigvis) 与 Matplotlib。项目代码采用 [MIT 许可](LICENSE)，各依赖遵循自己的许可证。
