# 子系统索引

先由[架构图](../architecture.md)确认请求经过哪些模块，再阅读对应的职责、接口、数据流、状态管理、依赖关系和验证方法。对外使用步骤在[产品文档索引](../README.md)维护。

## 代码归属

路径以链接目标为准，Python 包内文件省略前缀 `src/geophysics_forward_plotting/`。目录覆盖其子目录，路径更具体的条目优先。例如 `studio/worker.py` 归绘图进程桥，其他没有单列的 Python 工作台文件归科学绘图。同步检查直接读取下表。

| 子系统 | 实现路径 | 具体问题 |
|---|---|---|
| [浏览器工作台](frontend.md) | [`web/`](../../web/) | 选图、文件表单、草稿、预览、坐标读数和历史页面 |
| [程序入口与命令行](runtime.md) | [`studio/src/main.rs`](../../studio/src/main.rs) · [`studio/src/cli.rs`](../../studio/src/cli.rs) · [`studio/src/error.rs`](../../studio/src/error.rs) · [`studio/src/domain/mod.rs`](../../studio/src/domain/mod.rs) | 子命令、默认工作区、解释器选择和统一错误类型 |
| [本机 HTTP 服务](http.md) | [`studio/src/http/`](../../studio/src/http/) | 资源、路由、同源约束、上传和下载 |
| [MCP 适配](mcp.md) | [`studio/src/mcp.rs`](../../studio/src/mcp.rs) | stdio、工具参数、结构化结果和图像块 |
| [图型目录与请求解析](catalog.md) | [`studio/src/domain/catalog.rs`](../../studio/src/domain/catalog.rs) · [`studio/catalog.json`](../../src/geophysics_forward_plotting/studio/catalog.json) | 模板定义、默认参数与跨字段约束 |
| [工作区与发布](workspace.md) | [`studio/src/domain/workspace/`](../../studio/src/domain/workspace/) · [`studio/src/domain/volume.rs`](../../studio/src/domain/volume.rs) | 文件、清单、导入、预览、发布和删除 |
| [绘图进程桥](engine.md) | [`studio/src/domain/engine.rs`](../../studio/src/domain/engine.rs) · [`studio/worker.py`](../../src/geophysics_forward_plotting/studio/worker.py) | 队列、子进程、逐行消息和故障恢复 |
| [数据读取与准备](data.md) | [`core/io.py`](../../src/geophysics_forward_plotting/core/io.py) · [`studio/datasets/data.py`](../../src/geophysics_forward_plotting/studio/datasets/data.py) · [`studio/datasets/volumes.py`](../../src/geophysics_forward_plotting/studio/datasets/volumes.py) · [`studio/datasets/seismic.py`](../../src/geophysics_forward_plotting/studio/datasets/seismic.py) · [`studio/datasets/sparse.py`](../../src/geophysics_forward_plotting/studio/datasets/sparse.py) · [`studio/datasets/containers.py`](../../src/geophysics_forward_plotting/studio/datasets/containers.py) · [`studio/datasets/tables.py`](../../src/geophysics_forward_plotting/studio/datasets/tables.py) · [`studio/datasets/samples.py`](../../src/geophysics_forward_plotting/studio/datasets/samples.py) | 文件解码、样例生成、网格与表格校验 |
| [工作台科学绘图](science.md) | [`studio/`](../../src/geophysics_forward_plotting/studio/) | 选区、领域计算、图件组合、审查与坐标测量 |
| [Python 任务与方法评估](python.md) | [`Python 包`](../../src/geophysics_forward_plotting/) · [`示例配置`](../../examples/configs/) · [`示例脚本`](../../examples/scripts/) · [`示例输入`](../../examples/data/) | 任务模型、YAML、执行技能、方法评估和 Python CLI |
| [绘图后端与导出](backend.md) | [`backend/`](../../src/geophysics_forward_plotting/backend/) · [`utils/axes.py`](../../src/geophysics_forward_plotting/utils/axes.py) · [`utils/colors.py`](../../src/geophysics_forward_plotting/utils/colors.py) · [`utils/export.py`](../../src/geophysics_forward_plotting/utils/export.py) | CIGVis、Matplotlib、轴序、颜色范围和图像写出 |
| [Agent Skills 目录](skills.md) | [`skills/`](../../skills/) · [`agent_skills.py`](../../src/geophysics_forward_plotting/agent_skills.py) · [`scripts/agent/manage_agent_skills.py`](../../scripts/agent/manage_agent_skills.py) | 文本技能发现、校验、安装与工具副本 |
| [构建、文档与验收](delivery.md) | [`scripts/`](../../scripts/) · [`version.txt`](../../src/geophysics_forward_plotting/version.txt) · [`工作台示例与复算`](../../examples/studio/) · [`tests/`](../../tests/) · [`studio/src/tests/`](../../studio/src/tests/) · [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) · [`Cargo.toml`](../../Cargo.toml) · [`Cargo.lock`](../../Cargo.lock) · [`pyproject.toml`](../../pyproject.toml) · [`uv.lock`](../../uv.lock) · [`environment.yml`](../../environment.yml) | 依赖、派生资源、软件包、检查脚本和 CI |

## 从故障入手

- 图型库可见但无法预览，先比较 [HTTP](http.md) 的存活与运行时状态，再查[进程桥](engine.md)。
- 同一请求在网页与 MCP 中生成不同记录，先看[程序入口](runtime.md)的工作区与解释器，再对照[请求解析](catalog.md)和[工作区](workspace.md)保存的配置。
- 坐标或指标有偏差，沿[数据读取](data.md) → [工作台科学绘图](science.md) → [绘图后端](backend.md)复查采样、选区和渲染。
- 直接执行 YAML 时找不到技能，区分[Python 注册表](python.md)与[文本技能目录](skills.md)。新增文本说明不会自动注册执行类。
