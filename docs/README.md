# GFP Studio 文档索引

第一次使用请从[中文首页](../README.md)进入。维护代码时，先读[统一开发规范](../AGENTS.md)和[工程经验](../LESSONS.md)，再按下表定位实际实现。

## 按任务查找

| 我想做什么 | 去哪里 |
|---|---|
| 判断软件是否适合手头数据 | [产品说明](product.md) · [输入限制](studio.md#选择输入) |
| 启动工作台、选择解释器或排查安装 | [安装说明](install.md) · [常见问题](studio.md#常见问题) |
| 选图、导入、比较方法、导出和复现 | [工作台手册](studio.md) · [图型清单](catalog.md) · [表格下载](catalog.csv) · [图谱](../output/pdf/geophysics-figure-atlas.pdf) |
| 通过客户端或脚本绘图 | [MCP](mcp.md) · [Rust 命令行](subsystems/runtime.md) · [直接使用 Python 与 YAML](quickstart.md) |
| 检查坐标、色限、统计定义和论文版面 | [科研规则索引](conventions.md) · [白瓷版规范](../DESIGN.md) · [图解网页](design.html) · [打印手册](../output/pdf/gfp-design-standard.pdf) |
| 调试、扩展或交接代码 | [架构与边界](architecture.md) · [子系统索引](subsystems/README.md) · [工程规范](engineering.md) · [Agent Skills 安装](agent-skills.md) |
| 核对一次具体构建的结果 | [验收记录](verification.md) · [截图记录](screenshots/manifest.json) · [动图记录](demos/manifest.json) |
| 录制操作或准备新版本 | [演示录制](engineering.md#录制软件演示) · [版本与 GitHub 发布](engineering.md#版本与-github-发布) |

## 维护分工

每个事实只在下表指定的地方维护。其他页面可概述用途、演示一次操作或给出链接。修改实现时核对读者受到的影响，同步调整对应页面和引用关系。

| 变化 | 权威位置 | 关联检查 |
|---|---|---|
| 项目级开发行为、交接顺序 | [AGENTS.md](../AGENTS.md) | [CLAUDE.md](../CLAUDE.md) 和工具规则只引用共享文件 |
| 已知故障的成因与防复发办法 | [LESSONS.md](../LESSONS.md) | 链接可复现测试或实现，去掉过期经验 |
| 用户、场景、能力边界 | [product.md](product.md) | 根目录 PRODUCT.md 保留设计工具所需结构，首页展示入口和真实截图 |
| 跨模块调用、存储边界 | [architecture.md](architecture.md) | 新增拆分、进程或存储时核对[模块归属](subsystems/README.md) |
| 模块接口、状态、失败路径 | [对应子系统](subsystems/README.md) | 复查调用方、下游、示例和测试。MCP 对外参数表统一见 [mcp.md](mcp.md) |
| 安装环境、构建、回归和发布 | [安装说明](install.md)与[工程规范](engineering.md)分别负责使用与开发 | 核对依赖清单、锁文件、CI 和实际脚本 |
| 图型和输入说明 | [catalog.json](../src/geophysics_forward_plotting/studio/catalog.json) | 由脚本生成清单、CSV 和缩略图，人工复核图谱 |
| 科研规范和可执行行为 | [skills/](../skills/)与[绘图包](../src/geophysics_forward_plotting/) | [规则索引](conventions.md)负责指路，[工作台手册](studio.md)负责解释界面中的指标 |
| 视觉与实际截图 | [DESIGN.md](../DESIGN.md)与[真实浏览器验收](../scripts/verify/verify_browser.py) | 更新派生样式、截图与[动图](../scripts/release/record_demo.py)记录和[图解手册](design.html) |
| 历史实测结果 | [verification.md](verification.md) | 只记录实际验证过的构建、环境和样本。分发用的[启动说明](portable.txt)与[样例说明](sample-data.txt)随对应文件交付 |

修改后运行[文档同步检查](engineering.md#文档同步检查)。检查会核对可枚举的事实，研究结论、说明是否准确和截图是否易读仍需人工复核。
