# 浏览器工作台

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

[浏览器模块](../../web/) 提供图型检索、上传、预览、审查、导出与重绘。浏览器只维护交互状态，指标和图件来自后端。

## 接口

| 入口 | 实现与职责 |
|---|---|
| `#gallery` | [gallery.js](../../web/gallery.js) 按学科、关键词和收藏筛选，切换视图，下载当前筛选的 CSV |
| `#plot/{figure}` | [editor.js](../../web/editor.js) 构造表单和请求，[viewer.js](../../web/viewer.js) 展示图像与审查、缩放和换算光标坐标 |
| `#data`、`#history` | [records.js](../../web/records.js) 管理数据清单、读取参数、下载和删除 |
| `#replay/{id}` | [main.js](../../web/main.js) 读取完整导出记录，将 `config` 交给编辑器 |
| 共享服务 | [ui.js](../../web/ui.js) 提供同源请求、转义、弹窗、通知和本地偏好读写 |

路由与 HTTP 路径独立。接口列表见[本机 HTTP 服务](http.md)。

## 数据流

页面启动读取服务状态和目录 → 根据哈希加载对应列表或表单 → 用户修改后延迟提交预览 → 展示报告与图像 → 成功后允许正式导出。导入先获得数据 ID，再绑定到文件槽。光标依据报告中的坐标轴边界换算物理位置，不反推像素数值。

## 状态管理

- `epoch` 使已离开的页面忽略过期的异步加载结果。切页释放当前编辑器、关闭弹窗。草稿按图型存放在标签页内存中，重绘清单优先于草稿，刷新后未提交的编辑丢失。
- 编辑器用版本号、定时器和 AbortController 处理过期预览，默认延迟 260 ms。预览失败时隐藏旧图，导出期间锁定编辑。中断页面请求不等于删除已发布文件。
- `localStorage` 仅保存 `gfp.favorites` 与 `gfp.galleryView` 等界面偏好。导入数据与历史清单保存在[工作区](workspace.md)。浏览器下载副本与工作区记录独立。

## 依赖关系

浏览器原生 ES 模块、DOM 和 Fetch。资源由 Rust 提供。`index.html` 先加载 `tokens.css`，再加载 `studio.css` 和 `editor.css`。视觉决策见 [DESIGN.md](../../DESIGN.md)，不依赖 CDN、前端构建框架或 Node 运行时。

## 验证

按[界面与排版](../engineering.md#界面与排版)运行 [verify_browser.py](../../scripts/verify_browser.py) 的真实会话和 [verify_design.py](../../scripts/verify_design.py) 的尺寸检查。验证清单回放、切页草稿、长文件名、键盘焦点和窄屏。
