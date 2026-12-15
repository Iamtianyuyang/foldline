# 工作区与发布

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

管理单个工作区的文件与索引。导入原件、预览临时图和可分享成品各有独立生命周期。管理入口是 [Workspace](../../studio/workspace.rs)。

## 接口

- `open(root, python)` 初始化绝对根路径和绘图引擎。`upload(name, options, bytes)` 与 `import_inbox(name, options)` 分别从字节和收件目录导入。
- `record(kind, id)` 读取清单，`list(kind)` 列出摘要，`remove(kind, id)` 删除单条记录。`file(id, name)` 只允许下载成品白名单内的普通文件。
- `example(key, index)` 临时生成指定的示例输入。`render(request, export)` 在 `export=false` 时返回预览，在 `true` 时发布。

上传文件名必须是独立文件名，禁止路径分隔符、前导点、控制字符等，最长 180 个字符。收件文件必须是普通文件且规范化后的父目录为本工作区的 `inbox`。各格式的 `Options` 见 [MCP 导入示例](../mcp.md#导入真实数据)。

## 数据流

1. 导入时校验名称、大小、扩展名和格式专属选项。在 `tmp` 写入规范化的 `input.<扩展名>`，调用 `inspect` 取得元数据与摘要。补齐清单后将整目录重命名到 `data/<id>`。
2. 绘图时解析请求，从各数据清单取得实际文件位置、导入参数和摘要。路径由服务端组装。进程桥接收解析后的配置和临时输出目录。
3. 预览读取 PNG 并转为 Base64，返回报告，不添加历史。正式导出把 `manifest.json` 和 `bundle.zip` 登记到文件表，写清单，在阻塞线程中打包，最后重命名到 `exports/<id>`。压缩包只收录白名单中的交付文件，不含自身和输入副本。

## 状态管理

`data` 与 `exports` 各自以目录和清单为持久记录，ID 由 UUID 生成，`created` 使用 Unix 毫秒。导出清单含模式版本、ID、时间、已解析配置、报告及原始导入选项。列表按时间倒序，跳过并记录不可读的清单。`inbox` 储存待导入文件，`cache` 供绘图进程使用。

正常失败时临时目录随对象释放。进程被强制终止可能留下临时文件。删除会将已校验的目录移入临时区并清理，没有撤销或级联删除。删除数据后，已有成品仍可下载，按原 ID 重绘将失败。

## 依赖关系

上游为 [CLI](runtime.md)、[HTTP](http.md)、[MCP](mcp.md)。依赖[请求解析](catalog.md)、[绘图进程桥](engine.md)、本机文件系统和 ZIP 写出。多个入口可共享根目录，各进程的绘图队列独立。

## 验证

用 [Rust 集成测试](../../studio/tests.rs)验证导入失败与异常退出不产生记录。运行 [verify_studio.py](../../scripts/verify_studio.py) 核对下载、清单、归档、重绘与读取范围。[使用手册](../studio.md#导出与复现)说明如何迁移原始数据和历史。
