# GFP Studio 0.2.0 本机验收记录

2026 年 12 月 15 日在 Windows x64 上复核 [v0.2.0 发布包](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/tag/v0.2.0)。本页数字对应本次 GitHub 发行及其源码。演示和数值测试使用合成数据，复核命令见[工程规范](engineering.md)。

## 发行包与演示

- 程序压缩包为 `GFP-Studio-0.2.0-windows-x64.zip`，共 111,147,154 字节。SHA-256 为 `2831233ecfbc5313241628aceb95010234c973d586ba5156a71839dbc25fb06c`。所有附件见[校验清单](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/SHA256SUMS.txt)。早期本地预览包可能同名，请按摘要区分。
- [8 张截图](screenshots/manifest.json)从独立解压的程序采集，覆盖图型库、炮集、频谱、四面板对比、残差、曲线、导出和窄屏。桌面为 1440 × 900 px，窄屏为 390 × 844 px。
- [两段 GIF](demos/manifest.json)在同一构建上录制，分别为 18.75 秒和 17.30 秒，画面为 1280 × 800 px。[MP4](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/GFP-Studio-0.2.0-demo.mp4) 为 1440 × 900 px，20 帧/秒，共 721 帧。指针由录制脚本标出，等待时间经过压缩。
- 运行[同步检查](engineering.md#文档同步检查)，核对 58 个入口及页面、13 个子系统、公开接口、科研技能与媒体记录。对照源码核实安装的 Python 绘图包和技能文件，逐一读取三个 ZIP 内的文件，检查校验值和构建者本机目录残留。

## 白瓷界面与排版

[排版规范](../DESIGN.md)、[网页手册](design.html)和[打印版](../output/pdf/gfp-design-standard.pdf)共用工作台字阶。界面颜色与科研色标分别管理。

| 检查 | 本机结果 |
|---|---|
| 界面 | Windows Chromium 实测 320、390、520、540、541、800、801、896、897、1000、1001、1152、1153、1440、1535、1536、2047、2048 px。核对字号、行高、字距、Logo、1 至 5 列卡片、页边、参数栏、预览比例与键盘焦点 |
| 基准尺寸 | 1440 × 900 px 下预览与参数为 1080 / 360 px。390 px 下单列卡片宽 358 px。根字号放大到 125% 后，正文 17.5 px、桌面侧栏 280 px |
| 对比度 | 次级灰在瓷白上约 6.05∶1，在银灰选中底色上约 5.00∶1。输入框轮廓在白纸上约 3.39∶1，在雾灰底上约 3.11∶1 |
| 版面 | 图解手册 7 页 A4，10 个字阶样张、3 条图宽标尺、8 个网页视口通过。逐页查看手册与 20 页科研图谱。PDF 宽度按文件验证，未使用实体打印机校准 |

## 程序与图件

| 项目 | 本机结果 | 主要依据 |
|---|---|---|
| 安装和迁移 | 通过 | 校验压缩包摘要，在含中文和空格的独立路径解压。清除开发环境变量，PATH 仅保留系统目录。自检选用随包解释器 |
| 命令行 | 通过 | 从四方法配置生成图件，再以清单重绘。输出 ID 不同，原始图件元数据一致 |
| HTTP 与工作区 | 通过 | 同源限制、请求体与文件名、临时区清理、原始文件变更拒绝、裁剪、并发预览、导出及删除 |
| stdio MCP | 8 个工具通过 | 独立 Python MCP 客户端检索、描述、检查和导入数据，预览图像、导出、与 HTTP 比对同一记录。两份矩阵相差 1 Pa，测得 RMSE 和平均偏差均为 1 Pa。输入 46 Hz 正弦波，谱峰为 46 Hz |
| 浏览器 | 通过 | Chromium 测试图型库、筛选、星标、CSV、PDF、导入、绘图、取线、残差、下载和重绘。检查 1440、1024、800、390 与 320 像素视口 |
| 图型覆盖 | 9 个方向，43 种 | 与目录、图谱和每张缩略图核对。此计数描述当前模板种类 |
| 出版导出 | 43/43 | 在解压副本中逐一生成 600 dpi PNG、PDF、SVG 和 ZIP，检查 PNG 尺寸与非空内容、PDF 页宽与可读文字、SVG XML、ZIP 和清单 |
| 版面 | 每套环境 121/121 | 分别使用 CIGVis 和 Matplotlib 兼容路径。39 种图各用 3 个栏宽，4 种并排图仅用 7 英寸。检查相邻主刻度、图例边界、审查信息和保存时轴位置 |
| 示例回读 | 47 份文件，43/43 种图 | 将下载的 CSV 与 NPY 经导入接口重新绘图。逐图比对坐标、刻度类型、色限、指标和图像。RGB 各通道以 0 至 255 表示，单图平均绝对差最大约 0.000235 |
| 二进制数据 | 通过 | 大小端 SEG-Y 和 SU、带偏移的大端列优先 int16 BIN 对照同一 NPY，64 × 12 个值的 RMSE 为零。头段为 2 ms 时拒绝用户输入的 4 ms |
| Python | 三套环境各 157 项通过 | CPython 3.11.13 和 3.12.11 的兼容路径，以及 3.12.11 配 CIGVis 0.3.2。包含[版本递增与发布构建](../tests/test_release.py)、[文档与示例](../tests/test_docs.py)的回归检查 |
| Rust 和工程检查 | 7 项通过 | cargo test、fmt、Clippy 严格模式、Ruff、uv 锁文件、图型清单生成检查及 14 项 Agent Skills 校验 |

Rust 编译器为 1.99.0。发行包使用 CPython 3.12.11、Matplotlib 3.11.0、NumPy 2.4.6、segyio 1.9.16 和 CIGVis 0.3.2。独立 MCP 测试客户端版本为 1.30.0。截图见[图型库](screenshots/gallery.png)、[方法对比](screenshots/comparison.png)、[残差](screenshots/residuals.png)、[取线](screenshots/profile.png)与[窄屏](screenshots/mobile.png)。

## 复核四方法示例

[示例请求](../examples/studio/comparison.json)使用固定种子的合成波场。第一幅为参考 R，其他三幅为 P。横向 0.3 至 7.2 km，深度 0.3 至 3.3 km，采样间距 0.015 km。两端采样中心均计入，共 201 行、461 列。先取选区，再计算指标和 1.8 km 深度的横向曲线。

下表给出未截幅数据的结果，误差单位为任意振幅单位。相对 L2 是无量纲比值，指标定义见[论文对比](studio.md#论文对比)。示例附图使用有符号误差 P − R。主图使用一个共享色标，色限约为 ±0.885008。残差图独立共享色标，色限约为 ±1.104048。

| 方法 | RMSE | MAE | 平均偏差 | 最大绝对误差 | 相对 L2 |
|---|---:|---:|---:|---:|---:|
| Method A | 0.140013 | 0.069928 | 7.10123 × 10⁻⁷ | 0.873073 | 0.655264 |
| Method B | 0.278406 | 0.141797 | 5.64602 × 10⁻⁶ | 1.738432 | 1.302944 |
| Method C | 0.362466 | 0.190192 | 4.07281 × 10⁻⁵ | 2.246169 | 1.696343 |

[独立复算脚本](../examples/studio/verify_comparison.py)只用 Python 标准库和 NumPy，直接读取合成数据包和四方法导出包。四份数组摘要、每幅 92,661 个采样点的 15 个指标、461 个横向位置与残差、主图和残差色限均复核通过。示例归档包括 13 个文件，600 dpi 主图为 4200 × 3420 像素。将两个样例 ZIP 和完整解压的程序放在 `dist/releases/v0.2.0/` 后，在仓库根目录用免安装包的解释器复核。

```powershell
$dist = ".\dist\releases\v0.2.0"
& "$dist\GFP-Studio-0.2.0-windows-x64\runtime\python.exe" -I -B -X utf8 examples/studio/verify_comparison.py "$dist\GFP-0.2.0-samples.zip" "$dist\GFP-0.2.0-comparison.zip"
```

## 适用边界

本记录仅覆盖当前 Windows 单机环境与测试数据。窄屏检查使用桌面浏览器调整视口。未在用户的实测项目、独立物理机或真实移动设备上验收。远端测试范围以 [CI 日志](https://github.com/Iamtianyuyang/geophysics-forward-plotting/actions/workflows/ci.yml)为准。未验证多租户服务、持续生产负载、灾难恢复或二进制签名。工作台接受一维和二维数据，每份最多 32 MiB、800 万个数值。三维流程和 CIGVis 可选依赖见[Python 三维使用说明](quickstart.md#三维和交互切片)。真实投稿仍需人工复核数据配准、单位、公式、图面和期刊要求。
