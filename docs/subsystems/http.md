# 本机 HTTP 服务

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

[web.rs](../../studio/web.rs) 在 IPv4 回环地址服务前端资源和 JSON 接口，负责请求来源、体积限制、序列化与附件下载。数据集和导出目录由[工作区](workspace.md)管理。

## 接口

| 路径 | 显式方法 | 请求与返回 |
|---|---|---|
| `/` | GET | 返回工作台 HTML |
| `/assets/{*path}` | GET | 按资源名返回 JS、样式、图标和缩略图 |
| `/api/health` | GET | 主程序 `status` 和 `version`，不触发 Python |
| `/api/status` | GET | 调用绘图进程，返回 `engine`、`workspace`、`mcp` |
| `/api/atlas.pdf` | GET | 编译时嵌入的图谱附件 |
| `/api/catalog` | GET | 模板、已解析的示例、分组、色图与版本 |
| `/api/schema` | GET | 由 Request 生成的 JSON Schema，跨字段限制另见[请求解析](catalog.md) |
| `/api/examples/{key}/{index}` | GET | 按模板 ID、从零开始的序号下载合成 NPY 或 CSV |
| `/api/datasets` | GET、POST | GET 列出数据。POST 用 `?name=` 传文件名，正文传原始字节，`X-GFP-Options` 传可选 JSON，返回数据清单 |
| `/api/datasets/{id}` | GET、DELETE | 读取数据清单或删除副本，删除成功返回 204 |
| `/api/preview` | POST | 工作台请求 JSON，返回 `config`、`report`、Base64 主图和可选附图 |
| `/api/exports` | GET、POST | GET 列出摘要。POST 提交绘图请求，返回新导出记录 |
| `/api/exports/{id}` | GET、DELETE | 读取完整清单或删除导出目录，删除成功返回 204 |
| `/api/exports/{id}/{file}` | GET | 读取指定的允许文件，`preview.png` 内联，其他作为下载附件 |

非 GET、HEAD 请求必须带 `X-GFP: studio`。上传正文上限 32 MiB，其他使用受限字节提取器的请求为 64 KiB。上传文件不使用 multipart。预览中的图片字段分别为 `image`、`profile_image`、`residual_image`。

## 数据流

`serve` 绑定 `127.0.0.1` → `local` 检查 Host、可选 Origin、跨站标记和请求头 → 路由提取参数 → 调用目录或 Workspace → 输出 JSON、文件或错误。主机接受 `127.0.0.1` 和 `localhost`，带 Origin 时需匹配请求主机和端口。响应设置同源资源限制和禁用缓存等头。

## 状态管理

路由以共享引用持有工作区。无服务端登录会话。`Ctrl+C` 触发优雅退出。应用错误体含 `error` 与 `status`，框架层对正文过大或路径提取失败的响应可能是文本。

| 状态 | 排查方向 |
|---|---|
| 403、404、413 | 来源和请求头、文件或记录存在性、正文体积 |
| 422、429 | 请求或数据无效、绘图队列已满 |
| 500、502、503、504 | 工作区读写、引擎通信、排队超时、执行超时 |

## 依赖关系

Axum、Tokio、RustEmbed 与 schemars。读取[目录](catalog.md)、[工作区](workspace.md)与[进程桥](engine.md)结果。浏览器通过 [ui.js](../../web/ui.js) 调用接口，MCP 直接调用 Rust，不通过 HTTP。

## 验证

[Rust 测试](../../studio/tests.rs)覆盖资源、Schema 和本机访问约束。[集成验收](../../scripts/verify_studio.py)启动隔离服务，检查非法请求、导入、导出、清单和删除。用缺失的解释器区分存活检查和实际引擎可用性。
