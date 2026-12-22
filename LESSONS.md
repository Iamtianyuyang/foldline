# GFP Studio 工程经验

这里记录可复现的问题及其成因。按现象查找，右栏指向验证依据。工作流程统一见 [AGENTS.md](AGENTS.md)。

## 数据和方法对比

| 现象 | 根因 | 长期做法与验证依据 |
|---|---|---|
| 剖面上下正确，取线或裁剪却偏半格 | 把首采样中心当作图像边界，或在读取和渲染时重复转置 | 用非零原点、不同横纵间距和转置文件核对首末中心。图像边界另外外扩半格。见[科学不变量](tests/core/test_scientific_invariants.py)和[对比回归](tests/studio/test_studio_figures.py) |
| 换方法后残差符号相反，零参考显示成零误差 | 独立误差图与多方法对比的入参顺序不同，逐点比值和整体范数的零处理也不同 | 构造已知正负偏差和全零参考，同时核对图、清单与数值表。见[对比回归](tests/studio/test_studio_figures.py)和[指标定义](docs/studio.md#论文对比) |
| 工作台为选一张剖面复制整卷，或导入后失去采样信息 | 将字节传输、数组解码与复现凭据当作同一件事。仅保存 NPY 又会丢失地震文件头 | 普通文件流式暂存，三维体按文件顺序取一个平面，清单单独保存原形状、显示轴和头段。用[大偏移实测](scripts/verify/verify_volumes.py)和[移走原件后的切片测试](tests/studio/test_studio_volumes.py)核对 |
| 预览后导入相同的时间切片又要跨道读取 | 仅返回缩略图，确认操作必须重新提取全部原始样本 | 本机限量暂存刚校验的平面，确认时核对选项、源文件状态与快照摘要。用[单次读取测试](tests/studio/test_studio_volumes.py)和[临时文件改动与取消测试](scripts/verify/verify_imports.py)验证 |
| Windows 读取稀疏体时，文件分配字节数很小，磁盘可用空间却下降 | 在本机按 64 KiB 步长访问空洞会临时占用空间，普通定位读取和只读映射都可复现，仅看文件占用不能反映该开销 | 按[系统分配区间](src/geophysics_forward_plotting/studio/datasets/sparse.py)与目标行的字节交集取数。保留[分片与道头回归](tests/studio/test_studio_sparse.py)，用[时间切片预检](scripts/verify/verify_volumes.py)监测剩余空间再运行大样本 |
| 密集切片逐点匹配，验收却报告快照字节数错误 | 参考数组由 `np.fromfunction` 默认生成 float64，拿它的 `nbytes` 核对保留 float32 的输入会高估一倍 | 按已知输入精度构造参考数组，分别验证值、存储字节与 NPY 文件头长度。见[密集体检查](scripts/verify/verify_volumes.py) |
| SEG-Y 长采样间隔被当成负值 | 读取器可能按有符号短整数返回 16 位微秒值 | 二进制头和道头按无符号值比较。普通文件与选面复用校验。见[地震头段回归](tests/studio/test_studio_seismic.py) |
| 模拟读取能通过，小型 SU 文件却失败 | 把 SEG-Y 的全局二进制头假设带进 SU 读取路径 | 分开核对头段，保留大小端、采样冲突和偏移 BIN 的真实字节样例。以同一 NPY 的物理范围和零误差作对照。见[跨入口验收](scripts/verify/verify_studio.py) |
| 同一数据 ID 的历史请求不再代表原始实验 | 清单只记录输入摘要，磁盘副本可能被替换或移除 | 重绘前复查 SHA-256，发生变化时重新导入。迁移时保留整个工作区及独立原件。见[工作区](docs/subsystems/workspace.md)和[数据测试](tests/studio/test_studio_data.py) |

## 图件与界面

| 现象 | 根因 | 长期做法与验证依据 |
|---|---|---|
| 对数刻度把排版指令作为原文画出来 | 用户标题需要按纯文本显示，绘图库自动生成的指数标签需要数学排版 | 只对渲染器生成的数学刻度启用解析，核对实际文字对象及导出的 PDF 文字。见[图件测试](tests/studio/test_studio_figures.py) |
| 预览坐标与导出图位置偏离 | 保存时再次执行自动布局，等比例地图和窄栏图对这一变化尤其敏感 | 绘制后再测量并固定轴位置，比较保存前后边界。见[纸宽验收](scripts/verify/verify_layout.py) |
| 换数据后新来源标签下仍有旧图或旧指标 | 取消请求和检查版本只能阻止过期响应写回。已经展示的审查与附图入口即使禁用也仍然可见 | 按来源类型和有序文件 ID 判断换源，立即清空整组结果。保留路由、编辑版本和导出锁。用导入文件展开报告，延迟恢复示例及撤销时的响应，核对空白状态和新结果。见[编辑器](web/assets/js/editor.js)与[浏览器验收](scripts/verify/verify_browser.py) |
| 按 `/` 已打开图型库，键入文字却没有搜索 | 路由切换和浏览器绘制的先后不固定，下一帧回调可能早于搜索框创建 | 由路由记录聚焦请求，图型库创建搜索框后再聚焦。在[浏览器验收](scripts/verify/verify_browser.py)中从绘图页按键并检查实际焦点 |
| 打印页脚被正文顶到纸边，手机阅读时整页横向滚动 | 固定纸高掩盖页脚净空不足，真实英寸标尺和表格撑开窄容器 | 分开测量正文、页脚和纸边，窄屏约束标尺并允许表格局部滚动。见[手册检查](scripts/build/build_design_guide.py) |

## 进程和发布

| 现象 | 根因 | 长期做法与验证依据 |
|---|---|---|
| Windows 退出服务后临时工作区仍无法清理 | 子进程把工作区当作当前目录，持有目录句柄 | 使用绝对解释器路径时从解释器目录启动，按请求传入绝对数据路径。用含空格和中文的独立路径验收。见[引擎实现](studio/src/domain/engine.rs)和[迁移测试](scripts/verify/verify_windows.py) |
| Windows 取消导入后仍残留临时数组，或切片在取消后发布 | 发送终止请求时文件映射还可能存活。只移除令牌无法阻止已经拿到来源的任务提交 | 有界等待子进程退出，清理受控临时目录时检查结果。取消与发布共享最后的令牌检查。用[进程锁测试](studio/src/domain/engine.rs)和[并发选择回归](studio/src/tests/workspace.rs)核对 |
| 超时或取消后下一次请求可能收到上一份结果 | 逐行管道上的未读回复仍在流中 | 锁内取走进程，只归还完成整次通信且可复用的实例。保持诊断日志与协议隔离。见[进程桥](docs/subsystems/engine.md) |
| 源码运行正常，分发包却可能依赖开发机 | 工作目录、环境变量和开发解释器会隐藏漏装依赖 | 从最终 ZIP 解压，移除开发环境变量，验证内置解释器、实际导出和清单重绘。见[独立验收](scripts/verify/verify_windows.py) |
| 脚本目录分层后模块能正常导入，浏览器验收或归档打包才报缺少模块 | 脚本之间的导入写在函数体内，按新的分组结构搜不到旧顶层模块名；导入冒烟只执行模块顶层，覆盖不到惰性导入 | 迁移后逐文件复核函数体内的导入，并用真实入口实跑浏览器验收、三维体双客户端比对与样例归档。见[浏览器验收入口](scripts/verify/verify_studio.py)与[脚本入口](docs/subsystems/delivery.md) |

## 发行包与源码

| 现象 | 根因 | 长期做法与验证依据 |
|---|---|---|
| MCP 客户端显示的服务名和版本与命令行不一致 | 默认握手从 rmcp 自身的构建信息取值。直接用 Cargo 版本也会丢失四位更新号的前导零 | [服务适配](studio/src/mcp.rs)和命令行共用公开版本入口。在[独立客户端联调](scripts/verify/verify_studio.py)中检查 `initialize` 返回的标识和工具能力，并与绘图引擎版本比对 |
| Linux 上测试已安装绘图包，工作台自检却报缺少模块 | 对虚拟环境的 Python 路径调用 `resolve()`，跟随符号链接到了基础解释器 | 三个脚本共用[解释器参数](scripts/lib/studio_runtime.py)，只转绝对路径。用[真实符号链接测试](tests/delivery/test_release.py)和 Linux 工作台联调验证 |
| 自检版本一致，解压后仍缺少本次新增的绘图包文件 | 非编辑式安装复用了同版本的旧 wheel，版本字符串不足以证明来源 | [打包程序](scripts/release/package_windows.py)强制重新安装当前项目，并逐文件比对绘图包与技能目录。保留[旧文件和缺失文件用例](tests/delivery/test_release.py) |
| 源码检查通过，发布 EXE 中仍能找到构建者的本机目录 | Rust 将依赖和源码的诊断位置编入产物 | 打包时对工作区与用户目录使用 `--remap-path-prefix`，检查成品中是否仍有相应路径。发布前再扫描压缩包，避免分发本机信息 |
| 本机 clippy 无告警，Linux CI 在 `-D warnings` 下因 `unused import` 失败 | 导入只在 `#[cfg(windows)]` 分支里使用，本机编译时算已使用，Linux 编译时算未使用 | 平台专用符号写成全限定路径（如 `std::io::ErrorKind`），或把导入放进同一 `cfg` 分支。推送前交叉检查：`cargo clippy --locked --all-targets --target x86_64-unknown-linux-musl -- -D warnings` |

## 文档与实际行为

| 现象 | 根因 | 长期做法与验证依据 |
|---|---|---|
| 手册正文检查通过，图型库图片仍显示旧版本 | PDF 文字提取无法读取截图中的版本号 | 更新公开版本后先实拍再生成手册。[打印版校验](scripts/build/build_design_guide.py)逐页比较文字和内嵌图片摘要，在打包前后各核对一次 |
| 工具提示说表格会忽略采样，实际请求却失败 | Schema 描述源自字段注释，跨字段校验另在 `resolve` 执行 | 同时复查生成的 Schema、正反请求和[字段表](docs/subsystems/catalog.md)。见 [bad_requests](studio/src/domain/catalog.rs) 与[契约检查](scripts/verify/check_docs.py) |
| 炮集误差图的标签写着秒，代码却走深度轴 | 把时间间隔传给 `dz`，在零原点下数值恰好相同，手写标签掩盖了错误 | 显式设置 `nt_nx` 和 `dt`。用不相等的时间和深度原点核对采样。见[时间域示例](docs/quickstart.md#时间域误差示例)与[采样回归用例](tests/delivery/test_docs.py) |
| 移动脚本或网页资源后验收通过，截图清单却报摘要不符 | 清单的 `ui_and_scenario_sha256` 由场景脚本、版本号、图型清单和 `web/` 下全部文件算出，任何一处移动都会改摘要，而图片字节并未变化 | 重算摘要而不重拍图片：用[清单生成](scripts/release/screenshot_manifest.py)的 `source_digest` 更新摘要字段。见[截图清单](docs/screenshots/manifest.json) |

新增条目时提供能区分故障与正常行为的输入、回归测试或源码依据。若问题只是一次操作失误且没有长期影响，无需记录。
