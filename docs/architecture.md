# GFP Studio 系统架构

[产品范围](product.md) · [子系统索引](subsystems/README.md) · [工程规范](engineering.md)

## 系统边界

工作台有三种操作入口，复用同一套 Rust 请求解析和文件处理逻辑。每次启动程序都创建自己的进程。浏览器通过回环 HTTP 访问服务，MCP 客户端通过标准输入输出启动另一进程，命令行按需执行一次任务。独立 Python API 另有任务模型。

```mermaid
flowchart TD
    UI[浏览器工作台] --> HTTP[本机 HTTP]
    Client[MCP 客户端] --> MCP[stdio 工具]
    CLI[Rust CLI] --> WS[Workspace]
    HTTP --> WS
    MCP --> WS
    Catalog[catalog.json] --> R[Request.resolve]
    WS --> R
    WS --> Storage[(本地工作区)]
    WS --> E[Engine]
    E -->|逐行 JSON| Worker[Python worker]
    Catalog --> Worker
    Worker --> Data[读取、校验与裁剪]
    Data --> Draw[模板绘图与指标]
    Draw --> Plot[PlottingAgent 与专用渲染函数]
    Direct[Python API 与 gfp] --> Plot
    Plot --> Backend[CIGVis 适配与 Matplotlib]
    Draw --> Review[审查与附图]
    Review -->|暂存文件与报告| WS
```

模块图表示代码调用与文件交接。`Workspace` 与 `Engine` 在每个 Rust 实例内独立存在。进程间通过相同的工作区路径看到已发布数据和导出记录，内存队列、浏览器草稿和进行中的请求互不共享。只读目录查询无需启动绘图进程。

## 从一次请求到一份清单

1. **选图**　Rust 编译时嵌入图型目录，Python 从包资源读取同一份源数据。工作台取目录和示例请求，MCP 先检索再描述图型。引擎通信校验包版本和目录条数，条数相同不能保证模板内容相同。
2. **接收输入**　浏览器可流式上传普通文件，或凭短期令牌使用系统选择器选定的文件或收件目录中的三维体。MCP 只用收件目录中的文件名，命令行可给本地路径。三者汇合到 [Workspace](subsystems/workspace.md)。[数据层](subsystems/data.md)核对所选内容后，工作区保存文件副本或二维快照和清单。
3. **准备绘图**　[请求解析](subsystems/catalog.md)校验来源、模板和参数。工作区按 ID 解析输入，仅向[本机工作进程](subsystems/engine.md)传入可信路径、读取参数与暂存路径。真实数据复查哈希，合成数据走确定性示例路径。
4. **计算与审查**　[数据层](subsystems/data.md)规范化数组。[科学绘图](subsystems/science.md)按图型选择绘图路径，生成坐标、指标与审查结果。屏幕光标使用测量后的轴位置。文件留在本次请求的暂存目录。
5. **返回或发布**　图件预览读取图像后清理暂存区。导入时的切片预览可以暂存所选平面供确认时复用。导出先写清单、打包，再把整个目录重命名到最终位置。重绘复用配置并创建新 ID。一次工作进程成功回复不代表归档已经完成。

## 状态和故障边界

| 边界 | 长期保存 | 仅在运行时存在 | 出错时优先核对 |
|---|---|---|---|
| 浏览器 | 当前站点的星标和显示方式 | 当前标签页草稿、预览、请求版本 | 路由、过期响应、服务与工作区是否切换 |
| Rust 进程 | 已发布的数据、清单和图件保存在磁盘 | 队列许可、进程句柄、选择令牌、暂存目录 | 参数解析、排队、工作区权限与剩余空间 |
| Python 进程 | 字体缓存及交给 Rust 发布的文件 | 数组、画布、后端设置、每次请求的审查结果 | 依赖、头段、形状、坐标与图件边界 |
| Python 直接调用 | 调用方选择的输出路径 | 执行技能注册表、任务和结果对象 | 任务类型、工作目录和显式数据布局 |

没有跨进程全局调度器或数据库事务。多人并发编辑、自动备份与灾难恢复不在当前支持范围。发布与删除的具体顺序见[工作区说明](subsystems/workspace.md)。

## 区分两套调用方式

| 项目 | Studio 工作台 | 独立 Python 包 |
|---|---|---|
| 入口 | 浏览器、`gfp-studio`、MCP | `gfp` 或直接调用类 |
| 输入契约 | [Request](subsystems/catalog.md)，JSON 的 `figure` 和 `source` | [FigureTask](subsystems/python.md)，YAML 或对象中的 `task_type` |
| 数据引用 | 导入后用数据 ID，或明确选择示例 | 路径及读取选项，或内存中的 `DataContext` |
| 输出 | 工作区中的清单、归档及可选附图 | `FigureResult` 和所选文件，方法评估返回 `EvaluationReport` |
| 三维与切片 | 从本机体数据按索引读取二维切片，独立制图或与其他输入对比 | 由专用技能和可选 CIGVis 能力提供 |

同名研究任务可能拥有不同输入字段、输出目录和图件布局。跨入口迁移时依据各自契约重新构造请求。文本 Agent Skills 负责引导 Agent 选择任务，其安装不会增加 Studio 图型或注册新的可执行类。
