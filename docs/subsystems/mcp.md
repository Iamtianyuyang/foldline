# MCP 适配

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

[mcp.rs](../../studio/src/mcp.rs) 将本机 MCP 客户端的工具调用转换为目录查询与工作区操作，负责协议输入、错误和内容块封装。

## 接口

客户端配置、工具名、参数及调用例子统一在 [MCP 使用说明](../mcp.md) 维护。`Server(Arc<Workspace>)` 用 rmcp 的 `tool_router` 暴露工具，`run` 使用 stdio。`Search`、`Figure`、`Probe`、`Import` 和 `Id` 分别对应查询、模板、探查、导入与记录。预览和正式绘图直接接受平铺的 [Request](catalog.md)。

## 数据流

1. 客户端启动 `gfp-studio mcp`。`ServerHandler::get_info` 通过 `release_version()` 读取公开版本，并声明工具能力。检索和描述走内嵌目录，列举和检查读取磁盘记录。
2. 探查经 `Workspace::inbox_path` 核对文件来源，与 CLI 共享 `probe_file`。导入使用 `Workspace::import_inbox`，可由 `options.slice` 指定二维快照。预览和导出分别调用 `render(request, false)` 与 `render(request, true)`。
3. `result` 从成功对象取出主图、取线和残差的图像字段，按该顺序追加 PNG 内容块，其他字段作为结构化结果。正式导出在返回对象中追加绝对 `directory`，落盘清单不含该临时字段。
4. 工作区返回业务错误时生成工具错误内容。调用方先检查 `isError`，避免把文本错误误当有效记录。

## 状态管理

每个客户端启动的进程拥有自己的引擎和队列。服务不维护“上一次数据集”或全局默认图件。调用链应传递返回的 ID。与网页共用工作区时，可以按同一 ID 交叉核对。协议输出占用标准输出。

## 依赖关系

依赖 rmcp、serde、schemars 和 [Rust 入口](runtime.md)。工作区负责文件约束和持久化，进程桥负责计算。没有 HTTP 依赖，也没有删除工具。

## 验证

[MCP 集成测试](../../scripts/verify/verify_studio.py)使用独立客户端核对服务标识、工具能力和绘图引擎版本，再枚举工具、检查示例与导入、读取图片、核对 46 Hz 频谱峰并从 HTTP 读取同一份清单。`documented_previews` 直接解析公开手册的示例请求，在临时工作区导入一对差值为 1 Pa 的矩阵，验证预览、方向和指标。变更工具名时同步公共参数表和测试。
