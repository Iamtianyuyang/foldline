# GFP Studio 本机验收记录

2026 年 12 月 15 日于 Windows x64 验收。演示和测试采用合成数据。命令见[工程规范](engineering.md)。当前工作台的界面名为层迹 Foldline，工程与发行包沿用 GFP Studio。

## 层迹 Foldline 本地预览

预览包 `GFP-Studio-0.2.0-Foldline-preview-windows-x64.zip` 共 110,890,580 字节，SHA-256 为 `5266897dc9b491f0436d0eafac65e15e781c120b5ad2e41c67d355550cb4c99d`。本地构建沿用源码版本，不占用下次发布的更新号。摘要仅对应这次构建，重新打包时以同目录的 `.zip.sha256` 为准。

| 项目 | 实测结果 |
|---|---|
| 图标和可移植性 | 在含空格和中文的独立目录中解压并清除开发环境路径。七档程序图标均与 ICO 原稿相同。程序使用随包的 Python 3.12.11、Matplotlib 3.11.0、CIGVis 0.3.2。四面板请求与清单重绘得到相同元数据 |
| 界面结构 | [浏览器测量](../scripts/verify_design.py)覆盖 320 至 2048 px 的 18 个宽度。1440 × 900 px 下，单行顶栏高 64 px，左侧导航宽 72 px，画布区与参数栏分别为 1026 × 836 和 342 × 836 px。根字号调至 125% 后正文 17.5 px，导航 90 px，学科栏 280 px |
| 操作与状态 | [真实会话](../scripts/verify_browser.py)检查冷启动、键盘选页、反转色图、撤销重做、调整栏宽、收起设置、专注预览和跨页草稿。延迟返回预览，恢复示例后再撤销，确认等待期间看不到旧图和旧报告，导出保持禁用。随包首屏图与本机引擎的默认单炮预览均为 1680 × 1100 px，RGB 通道逐像素一致 |
| 图型与屏宽 | 另用 Chromium 155 逐一打开 43 种图型，在 320、390、800、801、1280、1440 px 下检查共 258 个视图。19 种可换色模板反转后色限保持，撤销恢复原预览 PNG。320 px 下 5 个长图名在工具栏末尾省略，浏览器页签保留全名 |
| 图件和样例 | CIGVis 和 Matplotlib 兼容路径各验证 121 种图型与纸宽组合，150 和 240 dpi 下的刻度、图例与坐标轴位置均通过检查。用预览包导出并重新导入 47 份 CSV 和 NPY，43 种图型均通过，单图最大平均 RGB 绝对差约为 2.90 × 10⁻⁷，通道范围 0 至 255 |
| 论文导出 | 从独立解压的预览包导出 43/43 种图型，逐包检查 600 dpi PNG 的尺寸和有效内容、PDF 页宽与文字、SVG 结构、ZIP 和清单。四方法样例的 15 个指标、461 个取线位置、两组色限与[独立复算](#复核四方法示例)一致 |
| 服务接口 | HTTP 输入校验和并发测试通过。大小端 SEG-Y、SU 和带偏移 BIN 与 NPY 的坐标及数值一致。8 个 MCP 工具通过，复核 46 Hz 谱峰和有符号偏差 1 Pa |
| 工程回归 | Rust 7 项，Python 3.11.13 和 3.12.11 的兼容路径，以及 Python 3.12.11 配 CIGVis 0.3.2 的环境各 159 项。包含[资源编译和发布测试](../tests/test_release.py)与[文档同步测试](../tests/test_docs.py) |
| 截图与演示 | [9 张实拍](screenshots/manifest.json)和[2 段 GIF](demos/manifest.json)来自调试程序、CIGVis 0.3.2 和 Chromium 155。两段演示分别为 23.25 秒和 17.90 秒。合并 MP4 为 1440 × 900 px、20 帧/秒、823 帧，计算等待已压缩 |
| 版式 | [图解手册](design.html)与[打印稿](../output/pdf/gfp-design-standard.pdf)共 7 页 A4，10 个字阶样张、3 条图宽标尺、8 种网页宽度均通过。检查了 PDF 版面，尚未使用实体打印机校准 |

## 已发布的 v0.2.0

[GitHub 发行包](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/tag/v0.2.0)以图型库为首页。复算公开校验清单中的 6 份原始附件，摘要全部匹配。原始 ZIP 为 `GFP-Studio-0.2.0-windows-x64.zip`，111,147,154 字节，SHA-256 为 `2831233ecfbc5313241628aceb95010234c973d586ba5156a71839dbc25fb06c`。发行时的 8 张截图、两段动图、721 帧演示视频及其他测试结果见[标签下的验收记录](https://github.com/Iamtianyuyang/geophysics-forward-plotting/blob/v0.2.0/docs/verification.md)和[附件校验清单](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/SHA256SUMS.txt)。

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
