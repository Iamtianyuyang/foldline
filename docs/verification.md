# 层迹 Foldline 本机验收记录

## v0.2.0002 发布验收

2026 年 12 月 22 日在 Windows x64 上使用合成数据验收。可在[发布页](https://github.com/Iamtianyuyang/foldline/releases/tag/v0.2.0002)下载程序，按[校验清单](https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0002/SHA256SUMS.txt)复核软件、MP4、三份 ZIP 和两本 PDF。工程命令见[验收流程](engineering.md)。

本次验收的 `GFP-Studio-0.2.0002-windows-x64.zip` 共 114,920,105 字节，SHA-256 为 `c913fa4a07b18a24f3d287e328111a4ca01e3f04e6dced551d45aefabd38ac7b`。此摘要仅适用于这份发行包。下列检查在系统路径没有 Python、含空格和中文的临时目录中完成。

| 项目 | 实测结果 |
|---|---|
| 运行时 | 七档图标与 ICO 原稿一致。程序使用随包的 Python 3.12.11、Matplotlib 3.11.0 和 CIGVis 0.3.2，返回 44 个图型 |
| 服务和输入 | 命令行、绘图引擎和 MCP 握手都返回 `0.2.0002`。独立客户端识别出 `gfp-studio`、层迹 Foldline 和 9 个工具，完成两个 MCP 请求，验证了 46 Hz 谱峰与 1 Pa 有符号偏差 |
| 三维切片与按需读取 | [大体积测试](../scripts/verify/verify_volumes.py)分别建立 32 GiB 的 NPY、BIN、二进制 DAT 和约 33.875 GiB 的 SEG-Y。CLI、MCP 与浏览器各取出末面、跨线面和时间切片，同一格式在三种入口的形状、逻辑字节、快照字节和 SHA-256 全部相同。密集体和容器导入另由[导入验收](../scripts/verify/verify_imports.py)覆盖 37,748,864 字节的数组、变量与工作表选择、预览复用、取消和切片导出 |
| 上传与数组上限 | `verify_imports.py --limits` 通过。浏览器覆盖表格、数组和立方体选择器与快照方向。超出 1 GiB 的分块上传返回 413，多 1 个值返回 422，未留下临时文件或新增记录 |
| 图件与导出 | 44 个图型全部完成 600 dpi 多格式导出，逐包检查 PNG 像素与分辨率、PDF 纸宽与文字、SVG 结构 |
| 工作台 | [Chromium 实测](../scripts/verify/verify_design.py)覆盖 320 至 2048 px 的 18 个视口宽度。[浏览器联调](../scripts/verify/verify_browser.py)覆盖图型库、导入、编辑、取线、导出、重放和手机视图 |
| 截图与演示 | 用本版免安装包与 Chromium 155 重拍 [10 张截图](screenshots/manifest.json)和[两段动图](demos/manifest.json)。比较与发布两段分别录制 23.25 和 17.90 秒，合并 MP4 为 1440 × 900 px、20 帧/秒、823 帧 |
| 排版手册 | [网页版](design.html)通过 8 种屏宽检查。[打印稿](../output/pdf/gfp-design-standard.pdf)共 7 页 A4，含 10 个字阶样张和 3 档图宽标尺，第 3 至 5 页内嵌截图与本版实拍一致 |
| 工程回归 | Windows Rust 测试 21 项通过，Python 3.12 环境通过 419 项。远端 CI 另在 Python 3.11 和 3.12 上运行同一套科学测试与 Linux 浏览器流程 |
| 附件 | 六个文件连同 `SHA256SUMS.txt`（575 字节）一起发布。程序 114,920,105 字节；示例归档 27,525,008 字节，回读 44 个图型的 48 份数据，最大单图平均 RGB 绝对差 2.90 × 10⁻⁷；对比包 6,322,312 字节，13 个文件的四份数组摘要与 15 个指标经[独立复算](#复核四方法示例)通过；演示 MP4 3,619,337 字节；科研图谱 6,275,400 字节；排版手册 2,915,106 字节 |

三维测试体按稀疏文件创建，只写必要头段、目标位置及少量用于排除错位读取的相邻标记。它们用于验证大偏移访问、切片语义和持久化占用；密集数组的整卷吞吐、跨道时间切片的最坏耗时和用户实测数据的几何关系需另外评估。

## v0.2.0001 发布验收（历史）

2026 年 12 月 15 日在 Windows x64 上使用合成数据验收。可在[发布页](https://github.com/Iamtianyuyang/foldline/releases/tag/v0.2.0001)下载程序，按[校验清单](https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0001/SHA256SUMS.txt)复核软件、MP4、两份示例 ZIP 和两本 PDF。工程命令见[验收流程](engineering.md)。

本次验收的 `GFP-Studio-0.2.0001-windows-x64.zip` 共 110,689,830 字节，SHA-256 为 `4a552a61ac516c1d800e9862f639ff08b37897f1b433cd0e1345009f48b3c1f8`。此摘要仅适用于这份发行包。

| 项目 | 实测结果 |
|---|---|
| 运行时 | 在含空格和中文的临时目录解压并移除开发环境路径。七档图标与 ICO 原稿一致。程序使用随包的 Python 3.12.11、Matplotlib 3.11.0、CIGVis 0.3.2。重绘四面板清单后元数据一致 |
| 服务和输入 | 命令行、绘图引擎和 MCP 握手都返回 `0.2.0001`。独立客户端识别出 `gfp-studio`、层迹 Foldline 和 8 个工具。验证了 46 Hz 谱峰与 1 Pa 有符号偏差。大小端 SEG-Y、SU 和带偏移 BIN 与 NPY 的物理坐标、数值一致 |
| 工作台 | [Chromium 实测](../scripts/verify/verify_design.py)覆盖 320 至 2048 px 的 18 个视口宽度。1440 × 900 px 时，顶栏高 64 px、左侧导航宽 72 px、参数栏宽 342 px，画布区为 1026 × 836 px。根字号调至 125% 后正文为 17.5 px |
| 操作与状态 | [浏览器联调](../scripts/verify/verify_browser.py)覆盖冷启动、键盘搜索、切换色图、撤销重做、调整栏宽、收起设置、专注预览、导出与重绘。延迟换源请求时，旧图和报告会清空，当前预览就绪前导出保持禁用 |
| 图件和样例 | CIGVis 和 Matplotlib 兼容路径各验证 121 种图型与纸宽组合，核对 150 和 240 dpi 下的刻度、图例与坐标轴位置。回读 47 份 CSV 和 NPY，43 种图型通过，单图最大平均 RGB 绝对差约为 2.90 × 10⁻⁷，通道范围 0 至 255 |
| 论文导出 | 43 种图型全部完成 600 dpi 导出。逐包检查 PNG 像素与分辨率、PDF 纸宽与文字、SVG 结构、ZIP 和重绘清单，另对四方法示例进行[独立复算](#复核四方法示例) |
| 工程回归 | Rust 7 项通过。Python 3.11.13、3.12.11 的 Matplotlib 兼容环境与 Python 3.12.11 配 CIGVis 0.3.2 的环境各通过 161 项，包含[中英文发布链接检查](../tests/delivery/test_docs.py)和[打包检查](../tests/delivery/test_release.py) |
| 截图与演示 | 用 Windows 免安装包与 Chromium 155 采集当时的 9 张截图和两段动图。比较与导出分别为 23.25 和 17.90 秒。合并 MP4 解码得到 1440 × 900 px、20 帧/秒、823 帧，计算等待已压缩 |
| 排版手册 | [网页版](design.html)通过 8 种屏宽检查。[打印稿](../output/pdf/gfp-design-standard.pdf)共 7 页 A4，含 10 个字阶样张和 3 档图宽标尺。第 3 至 5 页内嵌截图与本版实拍的 RGB 像素一致。未用实体打印机校准 |

## 历史构建

- [层迹本地预览](https://github.com/Iamtianyuyang/foldline/blob/dc5c2b3f78c156e90294d5a2ad14355bb30b7db9/docs/verification.md)沿用首版版本号，未作为正式附件发布。该次的 258 个图型与视口组合检查仅对应预览构建。
- [三维切片本地预览](https://github.com/Iamtianyuyang/foldline/blob/63d4595/docs/verification.md)同样保留 `0.2.0001`，未改变已发布附件。该次的 32 GiB 寻址、按需保存与 115,142,284 字节的预览包只对应预览构建。
- [v0.2.0](https://github.com/Iamtianyuyang/foldline/releases/tag/v0.2.0)以图型库为首页。仓库改名后核对了原有 6 份附件和校验文件，大小和 SHA-256 均与留存文件一致。原始截图、演示与测试环境见[当时的验收记录](https://github.com/Iamtianyuyang/foldline/blob/v0.2.0/docs/verification.md)。

## 复核四方法示例

[示例请求](../examples/studio/comparison.json)使用固定种子的合成波场。第一幅为参考 R，其他三幅为 P。横向 0.3 至 7.2 km，深度 0.3 至 3.3 km，采样间距 0.015 km。两端采样中心均计入，共 201 行、461 列。先取选区，再计算指标和 1.8 km 深度的横向曲线。

下表给出未截幅数据的结果，误差单位为任意振幅单位。相对 L2 是无量纲比值，指标定义见[论文对比](studio.md#论文对比)。示例附图使用有符号误差 P − R。主图使用一个共享色标，色限约为 ±0.885008。残差图独立共享色标，色限约为 ±1.104048。

| 方法 | RMSE | MAE | 平均偏差 | 最大绝对误差 | 相对 L2 |
|---|---:|---:|---:|---:|---:|
| Method A | 0.140013 | 0.069928 | 7.10123 × 10⁻⁷ | 0.873073 | 0.655264 |
| Method B | 0.278406 | 0.141797 | 5.64602 × 10⁻⁶ | 1.738432 | 1.302944 |
| Method C | 0.362466 | 0.190192 | 4.07281 × 10⁻⁵ | 2.246169 | 1.696343 |

[独立复算脚本](../examples/studio/verify_comparison.py)只用 Python 标准库和 NumPy，直接读取合成数据包和四方法导出包。四份数组摘要、每幅 92,661 个采样点的 15 个指标、461 个横向位置与残差、主图和残差色限均复核通过。示例归档包括 13 个文件，600 dpi 主图为 4200 × 3420 像素。将两个样例 ZIP 和完整解压的程序放在 `dist/releases/v0.2.0002/` 后，在仓库根目录用免安装包的解释器复核。

```powershell
$dist = ".\dist\releases\v0.2.0002"
& "$dist\GFP-Studio-0.2.0002-windows-x64\runtime\python.exe" -I -B -X utf8 examples/studio/verify_comparison.py "$dist\GFP-0.2.0002-samples.zip" "$dist\GFP-0.2.0002-comparison.zip"
```

## 适用边界

本记录仅覆盖当前 Windows 单机环境与测试数据。窄屏检查使用桌面浏览器调整视口。未在用户的实测项目、独立物理机或真实移动设备上验收。远端测试范围以 [CI 日志](https://github.com/Iamtianyuyang/foldline/actions/workflows/ci.yml)为准。未验证多租户服务、持续生产负载、灾难恢复或二进制签名。当前工作台的[文件和切片上限](studio.md#规模限制)按输入方式区分。三维流程和 CIGVis 可选依赖见[Python 三维使用说明](quickstart.md#三维和交互切片)。真实投稿仍需人工复核数据配准、单位、公式、图面和期刊要求。
