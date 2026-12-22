# 程序入口与命令行

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

[main.rs](../../studio/src/main.rs) 解析程序参数、打开工作区并选择一个入口，[cli.rs](../../studio/src/cli.rs) 定义命令行选项与 JSON 输出。[error.rs](../../studio/src/error.rs) 定义跨模块错误。此层不解释科学数组，也不直接计算统计量。

`--version` 显示构建时嵌入的[公开版本](../../src/geophysics_forward_plotting/version.txt)。Python 导入包时从同一文件读取版本。变更后需要重新构建并按[发布流程](../engineering.md#版本与-github-发布)核对。

## 接口

`gfp-studio [--workspace DIR] [--python EXE] <命令>`。全局选项也可放在子命令后。省略子命令会启动默认服务并打开浏览器。显式 `serve` 需要加 `--open` 才会自动打开。

| 命令 | 输入 | 输出与影响 |
|---|---|---|
| `serve` | `--port` 默认 8765，可选 `--open` | 启动[本机 HTTP 服务](http.md)，打印监听地址与工作区 |
| `mcp` | 客户端通过标准输入输出通信 | 启动 [MCP 适配](mcp.md)，持续等待客户端请求 |
| `catalog` | 无 | 打印图型、分组、色图和可运行示例的 JSON。直接返回，无需打开工作区 |
| `doctor` | 当前解释器和工作区 | 实际调用绘图进程，核对版本与图型数量，返回 `status`、`engine`、`root` 和 `python` |
| `probe` | 文件路径 | 检查文件大小、候选变量或工作表、数组形状及可用头段，不保存数据 |
| `import` | 文件路径和可选 `--options` JSON 字符串 | 校验后保存普通文件，带 `slice` 时只提取一个平面，返回含 ID 的数据清单 |
| `render` | 请求 JSON 文件或历史 `manifest.json` | 读取顶层 `config`，不存在时使用整个对象。新建导出并打印记录 |
| `demo` | 一个图型 ID | 用默认合成请求执行正式导出 |

从仓库根目录可用 `cargo run --locked -- render examples/studio/comparison.json` 检查完整请求。`gfp` 是[另一个 Python 入口](python.md)。

## 数据流

参数解析 → 目录命令提前返回，或打开工作区 → 分派长驻服务或一次性命令 → 输出协议消息、JSON 或错误。从[本机原路径读取三维切片](../studio.md#读取三维切片)无需复制原体，渲染把反序列化的请求交给 `Workspace::render`。

## 状态管理

工作区按 `--workspace`、`GFP_WORKSPACE`、当前启动目录的 `.gfp` 依次选择。解释器先查 `--python` 和 `GFP_PYTHON`。未指定时按以下顺序查找。

1. 可执行文件旁 `runtime` 内的 Python。
2. 从可执行文件所在目录开始，向上共检查三层。使用同时含 `Cargo.toml` 与对应 `.venv` 解释器的目录。
3. 当前目录的 `.venv`，最后由 PATH 查找 Windows 的 `python.exe` 或其他平台的 `python3`。

每次进程启动独立决定这些值。切换解释器后重新启动相关进程，不能只刷新网页。

## 依赖关系

Clap 提供参数解析，Tokio 管理异步入口。命令共享[工作区](workspace.md)和[目录契约](catalog.md)。业务错误携带状态码与消息，[HTTP](http.md)和 [MCP](mcp.md) 分别编码。

## 验证

运行 `cargo test --locked`。对照 `cargo run --locked -- --help` 与命令表。分别运行 `catalog` 和 `doctor`，前者成功只能证明目录可用。执行一次示例重绘，核对新旧 ID 不同且输入与配置相同。
