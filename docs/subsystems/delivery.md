# 构建、文档与验收

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

维护可重复的开发环境、可交付资源和发布前验收。具体命令以[工程规范](../engineering.md)为准，已经测过的构建单独记在[验收记录](../verification.md)。

## 接口

| 入口 | 输入与产物 |
|---|---|
| [build_catalog.py](../../scripts/build/build_catalog.py) | 由图型目录生成 Markdown 和 CSV，支持只检查 |
| [build_gallery.py](../../scripts/build/build_gallery.py) | 读取 Rust 解析的示例请求和可用色图，生成首屏示例、图型缩略图和色带采样表 |
| [build_atlas.py](../../scripts/build/build_atlas.py) | 从示例绘图和目录生成 PDF 图谱 |
| [design_tokens.py](../../scripts/build/design_tokens.py) 与 [build_design_guide.py](../../scripts/build/build_design_guide.py) | 生成和核对样式、白瓷图标与页签标志，验收屏幕排版并逐页比对打印手册的文字和图片摘要 |
| [build_brand.py](../../scripts/build/build_brand.py) | 从矢量小标、白瓷原稿和字标生成双语组合图与 Windows ICO，在同环境复核生成结果 |
| [studio_runtime.py](../../scripts/lib/studio_runtime.py) | 为跨入口验证、样例回读和录制保留虚拟环境解释器路径。`--python auto` 交给工作台自行选择 |
| [verify_studio.py](../../scripts/verify/verify_studio.py) | 启动临时工作台，验证 HTTP、输入格式、MCP，可选浏览器流程和逐图导出 |
| [verify_imports.py](../../scripts/verify/verify_imports.py) | 启动本机服务，验证密集数组、科学容器、表格和切片导出，`--browser` 实测交互，`--limits` 单独验证上传字节数与数组元素个数的上限及清理 |
| [verify_volumes.py](../../scripts/verify/verify_volumes.py) | 逐份创建大偏移稀疏合成体或 `--dense` 密集体，经 CLI 探查、读取末面、跨线面或时间切片并校验快照，可加 `--browser` 比较 MCP、工作台与 CLI 的结果 |
| [measure_volume.py](../../scripts/verify/measure_volume.py) | 复用大文件测试的样本，在单独的 Python 进程内记录探查、切片及复核阶段的进程峰值内存，校验读出的数组 |
| [verify_browser.py](../../scripts/verify/verify_browser.py) 与 [screenshot_manifest.py](../../scripts/release/screenshot_manifest.py) | 浏览器交互通过后按需写出桌面与窄屏 PNG，核对截图、动图与前端及相应采集脚本的摘要 |
| [record_demo.py](../../scripts/release/record_demo.py) | 在临时工作区驱动浏览器，录制两段动图、摘要和连续播放的 MP4 |
| [record_volume.py](../../scripts/release/record_volume.py) | 复用练习包的合成数据和录制工具，核对 NPY 剖面与 SEG-Y 水平切片，另存独立 MP4 |
| [release_version.py](../../scripts/release/release_version.py) | 校验公开版本与两套包元数据，可只读查询下一更新号 |
| [check_docs.py](../../scripts/verify/check_docs.py) | 对照两份包清单与中英文首页的仓库、版本和 Windows 下载地址，核对接口、文档、截图与动图，失败返回非零状态 |
| [package_windows.py](../../scripts/release/package_windows.py) 与 [verify_windows.py](../../scripts/verify/verify_windows.py) | 编译程序图标和便携包，支持单独命名预览包，包外的同名 `.cmd` 用空闲端口启动，可设置环境变量 `FOLDLINE_NO_OPEN` 跳过打开浏览器。解压到独立目录后可逐尺寸验收程序图标 |
| [sample_archive.py](../../scripts/release/sample_archive.py) 与 [verify_roundtrip.py](../../scripts/verify/verify_roundtrip.py) | 样例归档和输入回读验证 |
| [comparison_archive.py](../../scripts/release/comparison_archive.py) | 在临时工作台导出四方法对比包，作为发布附件并供独立复算 |
| [volume_samples.py](../../scripts/verify/volume_samples.py) | 生成同一地震体的 NPY、BIN、DAT、SEG-Y，复核剖面对比和水平切片后调用样例归档程序 |

## 数据流

生成静态资源后重编嵌入它们的 Rust 程序。用调试程序与 Python 环境执行协议和界面检查，确认后再制作发行包。[发布构建](../engineering.md#版本与-github-发布)先重映射编译路径，核对 Python 安装内容与源码。打包时带上内置运行时、示例、许可证、[便携说明](../portable.txt)、工作台及 MCP 手册、切片实拍、图型清单等。便携包内的说明链接应能在解压目录中打开。

[CI](../../.github/workflows/ci.yml) 的 `scientific` 在 Ubuntu 上覆盖 Python 3.11 和 3.12。`studio` 在 Windows 和 Ubuntu 上使用 Python 3.12，Linux 还跑 Chromium。手动触发时增加图幅、回读和全图导出检查。

## 状态管理

`Cargo.lock` 和 `uv.lock` 固定依赖解析。提交受版本管理的公开资源及来源记录。调试构建、临时工作区、本机环境和分发目录与源码分开。验证脚本产生的本机结果不代表远程 CI 已通过。新版发布需另存产物和摘要，避免混用已经分发的包。

## 依赖关系

依赖[图型源](catalog.md)、[科学绘图](science.md)、[浏览器资源](frontend.md)、Rust、uv 和各脚本所需的可选依赖。实机浏览器、中文字体与 Windows x64 打包各有独立环境要求。录制另需 FFmpeg，使用免安装包无需安装录制工具。

## 验证

修改生成器时检查产物差异并运行对应的只读校验。修改阅读入口或图型时从首页按链接实际执行一遍。涉及版面用 [verify_layout.py](../../scripts/verify/verify_layout.py) 和 [verify_design.py](../../scripts/verify/verify_design.py)，涉及分发则执行[免安装包验收](../engineering.md#windows-x64-免安装包)。
