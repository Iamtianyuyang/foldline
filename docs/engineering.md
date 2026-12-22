# 工程规范与验收

开发与交接统一遵循 [AGENTS.md](../AGENTS.md)。已验证的 Windows x64 构建、校验值和适用边界见[本机验收记录](verification.md)。

## 工作站开发环境

需要可用的 Rust 工具链、uv 和 Python 3.12。使用 `Cargo.lock` 与 `uv.lock` 固定解析结果。Windows 发布流程使用 x64 MSVC 目标和 uv 管理的独立 CPython 3.12。以下命令在仓库根目录执行。

```bash
uv sync --locked --python 3.12 --extra studio --extra cli --extra dev --extra e2e --extra atlas --extra cigvis
cargo build --locked
cargo run --locked -- doctor
cargo run --locked -- serve --open
```

不带 `--extra cigvis` 可测试现有 Matplotlib 兼容路径。若修改了依赖，请在提交前审阅新锁文件。服务可传全局 `--workspace` 与 `--python`，或使用 `GFP_WORKSPACE`、`GFP_PYTHON`。启动目录不是仓库根时建议显式给出路径。Python 工作进程以隔离方式运行，需要将项目安装到所选解释器。

## 按模块修改代码

从[子系统索引](subsystems/README.md)定位实现，再找最接近的失败用例。先使问题在独立工作区可复现，保留触发它的最小输入和预期结果。

| 修改位置 | 实现约定 | 提交前检查 |
|---|---|---|
| Rust 类型或服务入口 | 在共享类型和 `resolve` 中表达参数约束。业务失败沿 `crate::error::Result` 返回，外部输入错误不能触发进程崩溃。保持错误消息可定位且不泄漏原始路径 | 正确请求、缺字段、非法组合、旧清单重放。核对生成的 Schema 描述与实际校验 |
| Python 科学算法 | 在数组进入算法时明确布局、单位、形状和允许值。测试使用独立算出的预期值。对未知采样、未配准输入和零分母分别处理 | 非方形数组、非零原点、不同采样间距、含负值和零的场。检查数组、实际绘图对象与序列化报告 |
| 浏览器交互 | 保持原生 ES 模块边界，复用 [ui.js](../web/assets/js/ui.js) 的接口与转义函数。文件名、标题和服务器消息作为文本显示。页面切换和参数编辑时丢弃过期响应 | 键盘、焦点、长文件名、窄屏、慢响应、失败后恢复和正式导出 |
| 文件和进程 | 让工作区拥有路径与生命周期。临时文件由创建者清理。协议输出与诊断日志分流，明确关闭和取消后的状态 | 导入失败、超时、部分结果、重复请求、删除后重绘和不同进程共享记录 |
| 脚本与派生资源 | 生成模式与只读检查分开。避免依赖本机绝对路径。按需指定解释器、二进制和输出目录 | 用临时目录验证命令，确认无关文件、原始数据和已分发的包没有变化 |

涉及多层的改动，先确认数据经过的每一次转换。例如增加一种输入格式时，需把文件选择、选项校验、读取、元数据、清单重放和错误提示连起来测。安装包额外核对依赖是否随包携带。

## 回归流程

```bash
uv lock --check
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
uv run --no-sync ruff check src tests scripts
uv run --no-sync gfp agent-skills validate
uv run --no-sync python -m scripts.build.build_catalog --check
uv run --no-sync python -m scripts.verify.check_docs
uv run --no-sync python -m scripts.build.design_tokens --check
uv run --no-sync python -m pytest -q
cargo build --locked
uv run --no-sync python -m scripts.verify.verify_studio
```

跨入口测试在临时工作区启动应用，验证非法请求、数据变更、记录清理、并发、裁剪、取线、误差与归档。在中文路径下将同一个矩阵分别编码为大端和小端 SEG-Y、SU 以及带偏移的列优先 BIN，对照 NPY 的数值、采样中心和物理范围。随后使用独立 Python MCP 客户端连接 Rust stdio 服务，验证工具、图像内容、46 Hz 信号和共享历史。运行浏览器检查前，安装 Playwright Chromium，或将 `CHROMIUM_BIN` 设为可用 Chromium 的绝对路径。

```bash
uv run --no-sync python -m playwright install chromium
uv run --no-sync python -m scripts.verify.verify_studio --browser
uv run --no-sync python -m scripts.verify.verify_imports --browser
uv run --no-sync python -m scripts.verify.verify_volumes --browser
uv run --no-sync python -m scripts.verify.verify_volumes --browser --crossline
uv run --no-sync python -m scripts.verify.verify_volumes --browser --time-slice
uv run --no-sync python -m scripts.verify.volume_samples --out build/Foldline-volume-samples.zip
uv run --no-sync python -m scripts.verify.verify_layout
uv run --no-sync python -m scripts.verify.verify_roundtrip
uv run --no-sync python -m scripts.verify.verify_studio --all
```

- `verify_imports.py` 把 3072 × 3072 的 float32 密集矩阵传入服务，核对摘要和绘图。另测容器、地震文件、中文工作表、误选重试、切片复用、暂存文件与原文件变化和取消。`--browser` 验证实际的文件和变量选择表单。可另加 `--limits` 实测分块上传 1 GiB、绘制 8000 × 8000 个双精度值、超限 1 字节或 1 个值时拒绝并清理。该项连续发送两次约 1 GiB 的请求，临时盘至少预留 2 GiB，还需为整幅绘图留出内存。
- `verify_volumes.py` 先确认临时文件系统支持稀疏分配，再顺序构造逻辑大小至少 32 GiB 的 NPY、BIN、二进制 DAT、SEG-Y 和 NetCDF。逐一核对探查信息、末端偏移、快照数值、SHA-256 与工作区持久化。加 `--browser` 后，还会以同一合成体核对 MCP 和浏览器的快照与命令行完全一致。`--crossline` 对 NPY、BIN、DAT 和 SEG-Y 跨线取道。`--time-slice` 从 NPY 和 SEG-Y 的 524,288 道各取一个样本，先用同一程序试读 512 MiB 文件并监测磁盘余量。稀疏测试至少预留 1.5 GiB。单独加 `--dense` 会依次写出四种每份含 1,088 MiB 振幅的密集体，核对同一时刻的整张切片。写入前核对待写总量，之后每 16 个测线面复查待写余量，两处都要求另有至少 1 GiB 可用空间。每个临时文件验收后立即清理。合成文件用于验证寻址和选面，不能推算整盘吞吐。这两项脚本都支持 `--bin` 与 `--python auto`。Windows 解包验收默认运行 `verify_imports.py`，`--all` 增加三种方向的大体积检查。
- `uv run --no-sync python -m scripts.verify.measure_volume` 逐个生成测试体，在新进程内调用工作台探查、预览快照和复核接口，输出格式、数据体逻辑字节数、文件长度、快照字节数和峰值内存。默认测七种稀疏或分块样本，`--dense` 改为四种密集体，默认 272 条测线。可另指定 2 至 272 条测线，每条测线占 4 MiB。例如 `--dense 16` 复测 64 MiB 密集体。`--runtime` 指定待测解释器，例如解压目录中的 `runtime/python.exe`，默认沿用当前解释器。测量不覆盖图件绘制、服务和浏览器。
- `volume_samples.py` 接受 `--bin` 和 `--python auto`。将同一合成体按四种存储方式编码，经真实服务检查剖面的逐值对齐和地震时间切片，再打包文件、预览、[操作说明](volume-samples.txt)、参数与摘要。`--out` 需为新 ZIP 路径。
- `verify_layout.py` 调用 Rust 目录返回的默认请求，在 150 dpi 归档预览及 240 dpi 实时预览下逐一检查各纸宽的审查提示、相邻主刻度重叠、图例出界与坐标轴偏移。支持在命令末尾指定若干图型 ID。
- `verify_roundtrip.py` 将全部可下载的合成文件经由数据导入接口重新绘图，比对文件哈希、维度、数值范围、表头、物理轴与逐图预览差异。增加 `--samples` 并指定新 ZIP 路径，可将已通过检查的文件、预览图、JSON 请求、[导入说明](sample-data.txt)和索引表打成练习包。
- `verify_studio.py --all` 在发布分辨率逐图生成 PNG、PDF、SVG 和 ZIP。检查 PNG 的像素、DPI 和非空内容，解析 PDF 页宽与文字、SVG XML、ZIP 完整性和清单。对有指标的图件检查 CSV。
- `--browser --captures docs/screenshots` 使用真实浏览器记录界面，刷新文档截图。默认不重写仓库截图。
- `--bin` 可指定另一可执行文件。验收、回读和录制脚本默认沿用当前虚拟环境，`--python` 接受解释器路径，保留符号链接。`--python auto` 测试程序自己的运行时查找逻辑。应至少执行一次发布构建的完整验收。
- 仓库的 CI 配置在 Linux 检查两种 Python 版本和浏览器流程，在 Windows 与 Linux 构建 Rust 并运行 CIGVis 联调。手动触发流程还会检查版面、回读示例并逐图导出。实际运行状态应以 CI 日志为准。

## 文档同步检查

先按[维护分工](README.md#维护分工)确定哪个页面负责解释改动。检查[代码归属表](subsystems/README.md#代码归属)中改动所在的模块，然后沿调用链检查受影响的入口、样例和下游。接口调整应在同一变更中更新契约、调用示例、失败场景和相应测试。只改内部写法且语义不变时，复核原文是否仍然正确。

```bash
python -m scripts.verify.check_docs
python -m scripts.verify.check_docs --base HEAD
git diff --check
```

第一条只读检查使用 Python 3.11 或以上的标准库，可在没有 Git 历史的源码目录里执行。第二条适合提交前使用，额外列出相对指定 Git 基线有改动的子系统文档，包括未跟踪且未被忽略的实现文件。将 `HEAD` 换成评审起点可以检查多个提交。清单用于提示复核，仍需考虑间接调用方。

| 检查对象 | 自动核对 | 人工复核 |
|---|---|---|
| 交接入口与导航 | Claude 两行引用、其余工具引用、本地 Markdown 链接与小节、跨页重复长段落、有 GFP 安装标记的技能副本与源文件 | 含义重复、旧说法、链接的目标是否适合读者 |
| 子系统 | 文件与索引对应、实现路径归属、规定章节的顺序与内容是否为空 | 状态所有者、并发与异常处理、跨边界数据的语义 |
| 可枚举接口 | HTTP 路径与方法、MCP 工具名、Rust 与 Python 子命令、请求字段、工作进程操作、技能安装路径与目录、图型和学科数 | 默认值、单位、跨字段组合、示例是否实际运行、错误是否有指导意义 |
| 版本与演示 | 包版本、Cargo 与 Python 的仓库地址、中英文首页的发布地址和 Windows 文件名、PNG 和循环 GIF 的尺寸与摘要、界面及采集流程的摘要 | 发布附件能否下载、页面状态、图中数据来源、读数、裁切、清晰度与隐私 |

[scripts/verify/check_docs.py](../scripts/verify/check_docs.py) 直接读取表格和源码声明。调整声明形式或表格结构时，要让提取逻辑和回归用例一起适配。CI 的 `scientific` 任务运行只读检查。[文档回归测试](../tests/delivery/test_docs.py)还验证了时间域误差配置的采样原点和多方法面板编号。检查通过只说明自动覆盖的事实一致，科研结论仍需作者复核。

截图采集命令见下节。用当前源码重编后在临时工作区运行完整浏览器流程。验证成功才会保存页面和 [manifest.json](screenshots/manifest.json)。记录覆盖 `web/`、图型定义、公开版本和相应的浏览器采集脚本，文本换行统一后计算摘要。后端绘图逻辑、运行时字体或依赖改变也可能影响图片，需主动重拍复核。禁止手改截图记录绕过检查。

## 界面与排版

阅读 [DESIGN.md](../DESIGN.md) 和[图解版](design.html)。视觉规则集中在规范中，工作台和图解手册从同一个来源读取颜色与字阶，图谱装饰也读取其中的颜色。科学图件的字体、轴方向和色标另由 `skills/`、绘图包与科研测试约束。

1. 修改视觉规范时先编辑 `DESIGN.md`。同步正文中的用途表和 `.impeccable/design.json` 中的组件示例。运行 `python -m scripts.build.design_tokens` 生成 `web/assets/css/tokens.css`，将[白瓷原稿](../output/brand/foldline-porcelain.png)同步到 `web/assets/media/porcelain.png`，再按[单色标志](../output/brand/foldline-symbol.svg)和规范中的配色生成 `web/assets/media/mark.svg`。这三个文件由脚本维护。
2. 检查主色和背景对比度、字号来源、组件引用和原稿是否一致。工作台验收通过 Chromium 测量 320 至 2048 px 的 18 个视口，包含所有主网格边界，检查字重、行高、等宽数字、栏宽、焦点、按钮、画纸比例和横向溢出。另在 1440 px 下把根字号放大至 125% 检查排版。重新截图后人工复核标题、图例和长文件名。
3. 修改 `docs/design.html`，再从同一源生成 A4 图解版。使用安装好微软雅黑、Segoe UI、Times New Roman 和中文回退字体的 Windows 工作站。先运行上文的 Chromium 安装命令，或设置 `CHROMIUM_BIN`。手册构建调用 [Playwright 的 PDF 打印接口](https://playwright.dev/python/docs/api/class-page#page-pdf)，按 CSS 纸型导出背景、目录与链接。检查七页正文和页脚净空、图片尺寸、十个字阶样张、栏宽标尺和八种屏幕宽度。用 PDF 阅读器按实际大小或 100% 打印第 6 页，避免适应纸张时缩放标尺。
4. 若修改图型或示例，先完成下方“更新图型”的流程，再刷新截图和手册。图谱随 Rust 程序嵌入，排版手册由 Windows 打包脚本随包提供。二者都需检查最终文件。

```bash
uv run --no-sync python -m scripts.build.design_tokens --check
cargo build --locked
uv run --no-sync python -m scripts.build.build_gallery --check-palettes
uv run --no-sync python -m scripts.verify.verify_studio --browser --captures docs/screenshots
uv run --no-sync python -m scripts.build.build_design_guide
uv run --no-sync python -m scripts.build.build_design_guide --check
```

更新品牌时，先通过 `scripts/build/design_tokens.py` 同步白瓷原稿和页签矢量图，再在配好 Chromium 和中文字体的 Windows 工作站执行 `python -m scripts.build.build_brand`。它将[英文字标](../output/brand/foldline-wordmark.svg)与白瓷原稿排成[中英文组合图](../output/brand/foldline-lockup.png)，并把七档透明 PNG 封装进 [Windows 图标](../output/brand/foldline.ico)。16 和 24 px 使用矢量小标，32、48、64、128 和 256 px 使用白瓷原稿。`python -m scripts.build.build_brand --check` 在同一构建环境逐字节复核。中文系统字体或浏览器不同会影响栅格化结果。

需要独立阅读网页时，先生成打印版，再调用 `uv run --no-sync python -m scripts.build.build_design_guide --standalone`。输出 `dist/porcelain/GFP-Studio-design-1.0.html`，内嵌全部图标、界面截图和样式，可单独复制到其他电脑。加上 `--check` 会比较离线版与源文件，并逐页核对打印版的文字和内嵌图片。网页按设备系统字体显示，核对印刷尺寸请使用 PDF。

仅复核时省略截图参数和不带 `--check` 的生成命令。科研版面的测试还会验证双栏方法对比的高度、总图题和面板标题字号、轴标和刻度，以及附加曲线的上下比例。

## 录制软件演示

使用 `e2e` 环境、Chromium 和带 `libx264` 的 FFmpeg。将 `ffmpeg` 加入 PATH。使用下列命令录制待发布的 Windows 版本前，先按下文构建免安装包。`--python auto` 让程序选择内置解释器，`--out` 明确指定本次发布的新目录。不要将已发布目录作为输出目标。

```powershell
$version = python -m scripts.release.release_version
$dest = "dist/releases/v$version"
$app = "$dest/GFP-Studio-$version-windows-x64"
uv run --no-sync python -m scripts.verify.verify_windows "$app.zip" --all --browser --captures docs/screenshots
uv run --no-sync python -m scripts.release.record_demo --bin "$app/gfp-studio.exe" --python auto --out $dest
python -m scripts.verify.check_docs
```

[录制脚本](../scripts/release/record_demo.py)在临时工作区从合成单炮记录开始。第一段从图型库进入多方法对比，展示指标、残差和取线。第二段收起设置、进入专注预览，调整单炮记录的色图后导出。脚本标出实际鼠标位置和点击动作，压缩计算等待时间。

开发时可以用 `--bin` 指定工作台程序，省略 `--python` 沿用录制脚本的解释器。MP4 默认写入 `build/demo-preview/`。两段 GIF 和[录制记录](demos/manifest.json)默认写入 `docs/demos/`，试录时可加 `--demos build/demo-preview/demos` 以免覆盖首页演示。

需要单独演示三维导入时运行 `uv run --no-sync python -m scripts.release.record_volume --out build/Foldline-volume-preview.mp4`。脚本与练习包共用合成地震体，演示从工作区 `inbox` 选取 NPY 测线和 SEG-Y 时间切片、预览、填物理坐标并绘图，逐点比对两个快照。可传入同样的 `--bin` 和 `--python auto`，输出文件须为新路径。

录制后检查完整播放和换页，确认物理单位、色标、指标和下载动作清晰可辨，画面无本机路径。若界面、采集脚本或公开版本变动，重新生成对应记录并复核手册。MP4 仅作为预览或发布附件，仓库保留可在首页播放的 GIF。

## 更新图型

1. 在 `src/geophysics_forward_plotting/studio/catalog.json` 声明完整输入、单位、学科和注记。将科学规范留在 `skills/` 和可执行包中。需要新字段时同时更新 Rust 请求校验、前端和测试。
2. 添加固定种子的合成数据、实际渲染、异常输入和独立数值测试。检查 `figure-review`，并目视检查各适用栏宽下的刻度、图例、色标与面板。
3. 构建临时调试程序后重新生成预览、清单和图谱。报告图谱使用 ReportLab，默认字体为 Windows 微软雅黑。其他平台使用 `--font` 和 `--bold` 指定具有完整中文字形的 TrueType 文件。

```bash
cargo build --locked
uv run --no-sync python -m scripts.build.build_gallery
uv run --no-sync python -m scripts.build.build_catalog
uv run --no-sync python -m scripts.build.build_atlas
cargo build --locked --release
```

`src/geophysics_forward_plotting/studio/datasets/samples.py` 提供合成输入。缩略图、首屏单炮示例和图谱均调用 `draw` 和图件审查。修改默认请求、示例、字体或渲染密度后，重新生成相应资源并复核首屏与实时预览的坐标、图题和色标。`scripts/build/build_gallery.py` 支持分项操作。

| 参数 | 作用 |
|---|---|
| `--opening` | 仅重建 `web/assets/media/opening.webp`，保留单炮记录的默认图题，按实时主图密度无损保存 |
| `--only shot_record` | 更新单炮缩略图及首屏示例。指定其他图型 ID 时仅更新所选缩略图 |
| `--palettes` | 从 Rust 目录列出的 Matplotlib 色图各取 33 个等距样点，写入 `web/assets/js/palettes.js`。反向色图复用同一组样点 |
| `--check-palettes` | 只读比较采样结果与已提交文件，发现差异时失败 |

PDF 图谱存放在 `output/pdf`，含目录、示例和公式。图型目录、Web 资源和图谱随 Rust 程序发布，改动后重新构建。设计依据见 [DESIGN.md](../DESIGN.md)。

## Windows x64 免安装包

```powershell
$version = python -m scripts.release.release_version
$dest = "dist/releases/v$version"
$app = "$dest/GFP-Studio-$version-windows-x64"
uv run --no-sync python -m scripts.release.package_windows --out $dest
uv run --no-sync python -m scripts.verify.verify_windows "$app.zip" --check-icon --browser --all
uv run --no-sync python -m scripts.verify.verify_roundtrip --bin "$app/gfp-studio.exe" --python auto --samples "$dest/GFP-$version-samples.zip"
```

打包机需安装 Windows SDK。脚本依次从 PATH、`WindowsSdkDir` 和默认 Windows Kits 目录查找 x64 版 `rc.exe`。它把图标编译为按内容摘要命名的资源，只链接到打包用的 Rust 程序。普通 `cargo build` 仍可跨平台运行。`--check-icon` 逐一比较解压后程序内嵌的七档图标与 ICO 原稿，复核尚未内嵌图标的历史归档时省略此参数。

本地试用可执行 `python -m scripts.release.package_windows --preview --out dist/previews/foldline`。目录名、ZIP 和校验文件带有 `-Foldline-preview`，程序保留当前源码的版本号。预览目录旁另有同名 `.cmd`，双击可在空闲端口启动，保留正在运行的旧版。它使用旁边的同名目录和内置解释器。仅分发 ZIP 时，在解压目录执行 `.\gfp-studio.exe serve --port 0 --open` 效果相同。验证时用 `python -m scripts.verify.verify_windows` 指定实际生成的 ZIP 路径。

打包脚本单独创建非编辑式环境，不引用开发虚拟环境中的项目源码。它复制指定的解释器和标准库、运行依赖、Rust 程序、示例、使用手册、排版规范、许可证和依赖清单。首次打包需下载 GNU 许可证文本并验证 SHA-256。项目环境位置与非编辑安装见 [uv 配置](https://docs.astral.sh/uv/concepts/projects/config/) 和 [uv 同步](https://docs.astral.sh/uv/concepts/projects/sync/)。SEG-Y 和 SU 由 [segyio](https://pypi.org/project/segyio/1.9.16/) 读取。相关版本与声明在包内 `notices`。

目标目录中已有同名文件时，使用 `--out dist/next` 指定新目录，避免覆盖正在使用的程序或工作区。`--light` 可构建不带 CIGVis 的二维精简包。运行时不需要网络，使用系统字体。发行脚本不包含代码签名、自动更新、遥测或公网发布。

`verify_windows.py` 核对 ZIP 摘要，在含空格和中文的新目录解压，移除开发环境路径，验证内置运行时、CLI 渲染和重绘，再调用接口与可选的浏览器和全图型验收。摘要用于发现损坏或误传，不能替代代码签名。

## 版本与 GitHub 发布

遵循[版本约定](../AGENTS.md#版本约定)。[version.txt](../src/geophysics_forward_plotting/version.txt) 是用户看到的版本号。`python -m scripts.release.release_version` 核对它与 Cargo 和 Python 包元数据的一致性，加 `--next` 只显示下一维护版。程序版本、Git 标签、发布页、文档和文件名保留前导零。两个包管理器的补丁号使用整数，例如公开版本 `0.2.0001` 对应包版本 `0.2.1`。

1. 确认新版本未发布。一起更新版本文件、两份项目清单、锁文件、示例、下载地址和版本敏感的实拍记录。运行[回归流程](#回归流程)和[文档检查](#文档同步检查)。
2. 先用新版本实拍界面，按[界面与排版](#界面与排版)重新生成随包手册。图型库截图中包含版本号。使用新目录打包，构建过程替换 Rust 诊断中的本机目录，强制重新安装当前 Python 项目，再对照源码核实打包文件。按上文[录制软件演示](#录制软件演示)验证最终发行包，再运行 `python -m scripts.build.build_design_guide --check`。用 `python -m scripts.release.comparison_archive --bin "<解压目录>/gfp-studio.exe" --python auto --out <新路径>.zip` 重新导出四方法对比包，检查样例回读、对比包复算和每个附件的 SHA-256。
3. 推送经复核的提交，检查远端 CI。对通过验证的提交创建带 `v` 前缀的标签并推送。先建立草稿，上传软件、演示、示例、手册和 `SHA256SUMS.txt`，按文件名、长度与摘要逐一核对。
4. 发布后从公开入口复查首页图片、下载链接和标签对应的提交。保留已发布的文件和摘要，后续修订用新的维护版。

## 维护

工作区数据、导出、收件箱与缓存均为本机文件。定期备份整个工作区，并保留原始文件。删除操作只影响选中的本地记录。工作区尚无配额与自动过期机制，需要自行管理磁盘空间。应用没有公共网络、多用户并发或容灾部署的验收结论。所有测试通过也不能代替针对具体数据集和期刊的人工科学复核。
