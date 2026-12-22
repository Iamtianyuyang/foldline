# 绘图进程桥

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

让每个 Rust 进程有界地复用一个 Python 子进程，串行执行绘图库调用，隔离耗时计算。该私有管道只有 Rust 与 Python 两端使用。

## 接口

[Engine::call](../../studio/src/domain/engine.rs) 接收 JSON 值。[worker.process](../../src/geophysics_forward_plotting/studio/worker.py) 每读一行处理一个操作，向标准输出写一行 JSON。成功包包含 `result`、`version` 和 `catalog_size`。错误包只有 `error` 或 `failure`，诊断与回溯另写到标准错误。

| 操作 | 请求内的其他字段 | 成功结果 |
|---|---|---|
| `doctor` | 无 | Python、绘图库、包版本和图型数 |
| `probe` | `path` | `choices` 中列出可选数组、逻辑形状或工作表，地震文件另给道数、样本数和可用头段信息 |
| `slice` | `path`、`options`，导入时给 `folder`，预览时给 `preview=true` 并可选 `folder` | 导入返回快照和 `volume` 元数据。预览返回缩略图、形状、方向、色限和范围，同时给出目录时用同一平面写 `input.npy` 并附 `snapshot`。该内部字段不转发至浏览器 |
| `inspect` | `path`、`options` | 文件摘要、形状、类型、数值范围及可用头段信息 |
| `example` | `figure`、`folder` | 生成示例数据文件，在 `files` 中返回文件名 |
| `preview` | `config`、`inputs`、`folder` | 临时预览图与审查报告，由 Rust 读取图像 |
| `render` | 同上 | 报告及正式成品文件列表，由 Rust 发布 |

## 数据流

1. 先取得并发名额，再等互斥锁。取走可复用的子进程，若为空则按[入口选定的解释器](runtime.md)启动 `python -I -B -X utf8 -u -m geophysics_forward_plotting.studio.worker`。
2. 写入请求、换行并刷新管道，读取一行回复。成功时核对软件版本和目录项数。此检查无法识别同版本、同项数但内容不同的目录。
3. 两种绘图操作都写入暂存目录的 `preview.png`。`preview` 按 `SCREEN_DPI` 提供实时主图，曲线与残差附图的预览各用 150 dpi。`render` 按 `PREVIEW_DPI` 生成归档预览，按请求的 `dpi` 导出正式图。具体用途见[使用手册](../studio.md#导出与复现)。
4. Python 每次请求结束时关闭所有 Matplotlib 图并执行垃圾回收。Rust 根据回复类型决定复用或回收，随后释放锁与名额。

## 状态管理

运行中和排队中的请求合计最多 6 个。队满对应 429，等待锁超过 90 秒对应 503，`probe`、`inspect`、`slice` 管道读写上限 300 秒，其他操作 120 秒，超时对应 504。输入错误 `error` 对应 422，可继续复用。意外异常 `failure` 对应 502。收到第 80 次已处理回复后回收，输入错误也计数。

执行中的调用被取消、读写失败或超时、无效 JSON、成功包版本或图型数不符时，取走的子进程随对象释放终止。Windows 有界等待进程退出，以便映射的临时输入解除锁定。之后的新请求再启动新进程，不自动重放失败请求。

## 依赖关系

[工作区](workspace.md)提供临时目录和 `cache`。进程以 Agg 后端运行，设 `MPLCONFIGDIR` 指向该缓存，移除 `MATPLOTLIBRC`，限制 OpenBLAS 为单线程。解释器路径为绝对路径时以其父目录作为工作目录。下游包括[数据准备](data.md)与[科学绘图](science.md)。

## 验证

运行 `cargo test --locked failed_import_and_abnormal_exit_leave_no_records`，再用 [verify_studio.py](../../scripts/verify/verify_studio.py) 验证队列、预览与正式导出。排查依赖先执行 `doctor`，再看服务进程的标准错误。
