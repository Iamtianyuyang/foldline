# 浏览器工作台

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

[浏览器模块](../../web/) 提供图型检索、上传、预览、审查、导出与重绘。浏览器只维护交互状态，指标和图件来自后端。

## 接口

| 入口 | 实现与职责 |
|---|---|
| 无哈希、`#plot` | [main.js](../../web/assets/js/main.js) 用 `state.lastPlot` 选择最近的图型，新标签页初始值为 `shot_record` |
| `#gallery` | [gallery.js](../../web/assets/js/gallery.js) 按学科、关键词和收藏筛选，切换视图，下载当前筛选的 CSV |
| `#plot/{figure}` | [editor.js](../../web/assets/js/editor.js) 构造表单，校验并提交预览和导出请求 |
| 图件设置 | [inspector.js](../../web/assets/js/inspector.js) 控制页签、收起与展开、配色样带、论文版面和撤销重做。多方法对比和误差图增加“分析”页 |
| 画布 | [viewer.js](../../web/assets/js/viewer.js) 管理缩放、平移、专注预览、坐标读数以及互斥的审查和指标面板 |
| 导入窗口 | [import.js](../../web/assets/js/import.js) 处理拖放、变量和工作表选择、文件参数、切片方向及索引预览 |
| `#data`、`#history` | [records.js](../../web/assets/js/records.js) 管理数据清单、读取参数、下载和删除 |
| `#replay/{id}` | [main.js](../../web/assets/js/main.js) 读取完整导出记录，将 `config` 交给编辑器 |
| 共享服务 | [ui.js](../../web/assets/js/ui.js) 提供同源请求、转义、弹窗、通知和本地偏好读写 |

路由与 HTTP 路径独立。接口列表见[本机 HTTP 服务](http.md)。

## 数据流

1. 启动时读取图型目录，按路由获取数据列表、导出列表或单份重绘配置。打开 MCP 配置时才请求服务状态。`/` 触发检索时，等待图型库控件创建后聚焦搜索框。
2. 第一次打开未编辑的单炮示例时，先展示 [opening.webp](../../web/assets/media/opening.webp)。重绘、导入和已有草稿跳过这张图。引擎返回当前版本的图件和报告后才允许导出。光标按报告中的坐标轴边界换算物理位置，不读取像元值。
3. 普通文件按格式选择直接发送或先传输再选择变量。本机体文件使用短期令牌取图。索引预览仅用于检查方向，最终导入保存完整切面。数据列表和审查面板区分同名文件下的变量、工作表和切片。
4. 导入完成后把数据 ID 绑定到文件槽。所有设置页的字段留在同一表单内，隐藏页的无效输入也会阻止预览和导出，并标记首个无效字段所在的页签。

## 状态管理

- 导入会话绑定当前弹窗。切换入口、更换文件、关闭窗口时丢弃过期响应并释放未使用的令牌。改变固定轴、索引或存储选项会清空缩略图。
- `epoch` 使已离开的页面忽略过期的异步加载结果。切页释放当前编辑器、关闭弹窗。草稿按图型存放在标签页内存中，重绘清单优先于草稿，刷新后未提交的编辑丢失。
- 编辑器保存最近 40 步的配置与活动页签，连续输入或拖动合并为一步。撤销或重做时恢复表单并重新预览。切换路由后重新建立撤销记录，草稿另行保留。
- `sourceKey` 由来源类型与按面板排列的数据 ID 组成。来源变化时立即清空图像、坐标读数、审查、指标和附图入口，重置色限与采样中心缓存。换文件、恢复示例和撤销共用这条路径。
- 参数修改通常延迟 260 ms 提交。定时器、`AbortController` 和版本号共同阻止过期预览写回。等待时隐藏旧报告，失败时清空结果，导出期间锁定编辑。中断页面请求不删除已发布文件。
- `localStorage` 仅保存 `gfp.favorites` 与 `gfp.galleryView` 等界面偏好。导入数据与历史清单保存在[工作区](workspace.md)。浏览器下载副本与工作区记录独立。

## 依赖关系

浏览器原生 ES 模块、DOM 和 Fetch。`web/index.html` 留在资源根，其余文件分放在 `web/assets/js/`、`web/assets/css/`、`web/assets/media/` 与 `web/assets/thumbs/`，页面统一按 `/assets/js/…`、`/assets/css/…`、`/assets/media/…`、`/assets/thumbs/…` 引用。Rust 提供静态资源，`index.html` 先加载 `tokens.css`，再加载 `studio.css` 和 `editor.css`。首屏示例和 [palettes.js](../../web/assets/js/palettes.js) 由[资源生成脚本](delivery.md)提供，样带按 `_r` 后缀反向显示。视觉决策见 [DESIGN.md](../../DESIGN.md)，不依赖 CDN、前端构建框架或 Node 运行时。

## 验证

按[界面与排版](../engineering.md#界面与排版)运行 [verify_browser.py](../../scripts/verify/verify_browser.py) 的真实会话和 [verify_design.py](../../scripts/verify/verify_design.py) 的尺寸检查。测试在冷启动、从导入数据恢复示例及撤销恢复时暂缓预览响应，核对等待期间的图像、报告和导出状态，再验证响应后的结果。[文件选择测试](../../scripts/verify/verify_imports.py)和[大文件核对](../../scripts/verify/verify_volumes.py)检查变量切换、大端和小端输入、取消及切片保存。另测键盘焦点、专注预览、面板收起、版面切换、清单回放和窄屏。
