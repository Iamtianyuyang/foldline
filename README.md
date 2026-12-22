<p align="center">
  <img src="output/brand/foldline-lockup.png" width="510" alt="层迹 Foldline，白瓷图标里的 F 由两条地层线组成">
</p>

<h1 align="center">地球物理论文绘图与方法对比</h1>

<p align="center">
  <a href="https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0002/GFP-Studio-0.2.0002-windows-x64.zip"><strong>下载 v0.2.0002 Windows x64 免安装版</strong></a> ·
  <a href="https://github.com/Iamtianyuyang/foldline/releases/tag/v0.2.0002">发布说明</a> ·
  <a href="https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0002/GFP-Studio-0.2.0002-demo.mp4">操作演示 MP4</a> ·
  <a href="README_en.md">English</a>
</p>

**层迹 Foldline** 可以在同一组坐标和色限下比较 2 至 4 个方法，查看残差和横向曲线，再把论文图、误差指标与重绘参数一起导出。工作台在本机运行，覆盖 [9 个方向、44 种图型](docs/catalog.md)。浏览器、Rust 命令行和 MCP 可以共用同一份工作区。

**本次更新**　v0.2.0002 加入[三维体切片和多格式导入](docs/studio.md#选择输入)。几十 GiB 的 NPY、BIN、DAT、SEG-Y、NetCDF、HDF5 与 MATLAB 数据体可按需取出一个面，只保存选中的二维数组和来源信息。

启动后，画布中央会显示一张合成单炮记录。试着在右侧调整色图与论文栏宽，点击画布下方的“专注预览”放大看图，按 `Esc` 返回。按 `/` 可打开图型库搜索其他图型。

![层迹 Foldline 工作台实拍，居中显示单炮记录，右侧调整色图、截幅和论文栏宽](docs/screenshots/workbench.png)

[下载合成数据](https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0002/GFP-0.2.0002-samples.zip) · [浏览科研图谱 PDF](output/pdf/geophysics-figure-atlas.pdf) · [查看输入列与单位](docs/catalog.csv) · [使用手册](docs/studio.md) · [全部文档](docs/README.md)

## 启动工作台

**Windows x64**　下载 [GFP Studio 0.2.0002](https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0002/GFP-Studio-0.2.0002-windows-x64.zip)，可对照 [SHA-256 清单](https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0002/SHA256SUMS.txt)核验文件。完整解压到可写目录，保留 `runtime` 文件夹。双击 `gfp-studio.exe` 即可打开[本机工作台](http://127.0.0.1:8765/)，离线也能绘图。退出时在服务窗口按 Ctrl+C。

**从源码启动**　安装 Rust、uv 和 Python 3.12 后，在仓库根目录执行以下命令。自检应返回 `"status": "ok"`。端口和解释器设置见[安装说明](docs/install.md)。

```bash
uv sync --locked --python 3.12 --extra studio --extra cigvis --extra cli
cargo run --locked --release -- doctor
cargo run --locked --release -- serve --open
```

## 演示一　比较波场，定位差异

点击“图型库”，在“反演与评价”中打开“多方法对比”。点击画布下方的“对比指标”核对三种方法与参考场的误差。在“分析”中选择附加“有符号误差”，再开启“提取横向曲线与残差”。先看差异集中在哪个区域，再看深度 1.8 km 处各方法的振幅变化。

![实际操作动图，从图型库进入多方法对比，生成残差组图并查看深度 1.8 km 的曲线](docs/demos/compare.gif)

第一幅为参考场 R，其他三幅为预测场 P。主图共用一条色标，残差组图按 P − R 计算，单独使用共享色限。误差指标使用选区内未截幅的数据。详见[公式与基准](docs/studio.md#论文对比)。

[四面板原图](docs/screenshots/comparison.png) · [下载对比图与指标 ZIP](https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0002/GFP-0.2.0002-comparison.zip) · [复现压缩包选区的 JSON 请求](examples/studio/comparison.json)

## 演示二　从单炮记录到投稿图件

收起参数栏，进入专注预览，放大单炮记录检查到时。回到“样式”切换灰度色图，开启 SVG，按 600 dpi 导出并下载完整 ZIP。以后可以从“记录”中重新绘图。

![实际操作动图，收起参数栏并专注预览单炮记录，选择灰度和 SVG 后下载完整 ZIP](docs/demos/publish.gif)

正式导出包含 PNG、PDF 和重绘清单，SVG 可选。方法对比还会写出 `metrics.csv`，开启取线后附带 `profile.csv`。**原始输入需单独保管**，详情见[导出与复现](docs/studio.md#导出与复现)。

## 从三维体选一张剖面

在“导入数据”中选择“三维数据体”。打开本机 NPY、BIN、二进制 DAT 或 SEG-Y，确认轴序和索引，先看切片，再将它用于论文制图或多方法对比。工作区只保存选定的二维数组与来源信息。具体格式、实测范围与边界见[操作手册](docs/studio.md#读取三维切片)和[验收记录](docs/verification.md)。

![层迹 Foldline 真实运行截图，按轴和索引预览合成三维地震体](docs/screenshots/volume.png)

## 软件截图

| 图型库 | 频谱分析 |
|---|---|
| ![图型库，按研究方向筛选，缩略图显示完整坐标和色标](docs/screenshots/gallery.png) | ![振幅谱工作台，展示频域曲线与分析参数](docs/screenshots/spectrum.png) |
| **四方法对比与误差指标** | **导出结果和复现参数** |
| ![四方法波场与参考场的误差统计](docs/screenshots/comparison.png) | ![四方法导出完成，提供图件、指标和完整压缩包](docs/screenshots/export.png) |

[三面板示例的残差](docs/screenshots/residuals.png) · [三面板示例的取线](docs/screenshots/profile.png) · [手机工作台](docs/screenshots/workbench-mobile.png) · [手机图型库](docs/screenshots/mobile.png)

截图与动图均来自真实运行的 GFP Studio，使用的是合成示例。动图增加了鼠标指示并缩短计算等待时间，不能用来估算运行性能。另附[截图记录](docs/screenshots/manifest.json)和[演示录制方法](docs/engineering.md#录制软件演示)。

## 选择工作方式

| 需求 | 入口 |
|---|---|
| 使用自己的数组、地震数据、文本表格或 Excel 工作簿 | [数据格式与物理坐标](docs/studio.md#选择输入) |
| 批量出图、按清单重绘 | [Rust 命令行](docs/subsystems/runtime.md) |
| 让科研助手选图、预览和导出 | [MCP 配置与 9 个工具](docs/mcp.md) |
| 直接传数组、执行 YAML、评估方法、查看三维体 | [Python 与 gfp](docs/quickstart.md) |
| 获取标志和字标 | [白瓷图标](output/brand/foldline-porcelain.png) · [矢量小标](output/brand/foldline-symbol.svg) · [英文字标](output/brand/foldline-wordmark.svg) · [Windows 图标](output/brand/foldline.ico) |
| 了解产品边界和论文排版 | [产品说明](docs/product.md) · [排版手册](output/pdf/gfp-design-standard.pdf) |
| 参与开发和验收 | [开发规范](AGENTS.md) · [工程经验](LESSONS.md) · [架构](docs/architecture.md) · [子系统](docs/subsystems/README.md) · [验收记录](docs/verification.md) |

工作台可从三维体提取正交切片。三维场景和多体联动浏览使用独立 Python 工作流。Rust 主程序提供本机服务和 MCP，Python 绘图包使用 [CIGVis](https://github.com/JintaoLee-Roger/cigvis) 与 Matplotlib。项目代码采用 [MIT 许可](LICENSE)，各依赖遵循自己的许可证。
