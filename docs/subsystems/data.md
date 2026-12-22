# 数据读取与准备

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

将普通文件、本机三维体中的单个平面或合成示例转为可分析的实数数组。分两次判断输入，导入时验证文件本身，选定图型后验证物理布局、数量及各列含义。

## 接口

- [volumes.py](../../src/geophysics_forward_plotting/studio/datasets/volumes.py) 的 `probe` 读取形状、变量和头段信息，`read_plane` 返回二维平面及来源。`ArrayFile` 校验原始二进制和 NPY，按逻辑维度与存储顺序取数。
- [sparse.py](../../src/geophysics_forward_plotting/studio/datasets/sparse.py) 在 Windows 上查询稀疏文件的分配区间。`parts` 计算选区行及行内字节交集，`rows` 给道解码器合并可能有内容的记录区间。
- [seismic.py](../../src/geophysics_forward_plotting/studio/datasets/seismic.py) 通过 segyio 读取地震头段、完整道集或三维切片，和独立 Python 入口共用 [core/io.py](../../src/geophysics_forward_plotting/core/io.py) 的采样间隔校验。
- [containers.py](../../src/geophysics_forward_plotting/studio/datasets/containers.py) 实现 `list_arrays`、`read_container` 与 `read_container_slice`。[tables.py](../../src/geophysics_forward_plotting/studio/datasets/tables.py) 实现 `list_sheets` 与 `read_table`。
- [data.py](../../src/geophysics_forward_plotting/studio/datasets/data.py) 的 `read` 返回数组与元数据，`snapshot` 读取选面并调用 `save_plane` 保存 NPY，切片预览可直接用读出的数组调用同一个保存函数。`prepare` 按图型规范化输入，`validate_table` 实施列级约束。
- [samples.py](../../src/geophysics_forward_plotting/studio/datasets/samples.py) 的 `samples` 依据目录定义和方法数量构造可复现的示例。各图需要的具体列见[图型清单](../catalog.md)。

## 数据流

1. 普通文件按扩展名及专属参数解码。DAT 携带 `shape` 时按二进制读取。表格统一按列位置匹配。容器先过滤成员、形状、类型与存储方式，有歧义时要求显式选择。[使用手册](../studio.md#选择输入)列出格式和限制。
2. `validate_values` 检查维数、数值个数、类型和有限性，拒绝绝对值超过 1e80 的输入。返回原始形状、类型、最小值、最大值、字节数和文件 SHA-256。若有，保留采样间隔与布局元信息。
3. 表格按位置匹配列，按图型检查正值、单调性、分位数顺序等。频谱分析另查等间隔和非常数信号。网格需形状完全一致且各轴至少两点，禁止用广播弥合形状差异。
4. 三维 NPY、BIN 和 DAT 根据偏移与跨度映射待读片段，交错存储的切面分窗口访问。HDF5 及同类容器向数据集请求单个平面，实际 I/O 取决于块布局。SEG-Y 和 SU 按用户声明的规则矩形道序选择连续道、跨线道或同一时间样本，分批核对相关道头。原体文件的其他样本不参与数值校验。Windows 稀疏的裸数组、NPY、经典 NetCDF 和定长地震体按分配区间取数。只有文件系统确认的空洞字节才按零处理。地震头段和样本分别取交集，缺失 SU 道头仍报错。
5. 地震垂直剖面按时间 × 横向，检查 `dy` 与头段 Δt。地震时间切片固定为测线 × 道，保留时间间隔作为来源，绘图时只接受 `seismic_time_slice` 和空间采样。两者都要求 `yx`。其他网格按最终 `sampling.order` 统一为纵 × 横。

## 状态管理

普通文件保存其读取选项与文件摘要。三维体的 `volume` 记录原始字节数、形状、轴、索引、显示轴、提取选项与可用头段。顶层 `options` 为空，顶层摘要仅校验保留的 `input.npy`。重绘由 [worker](engine.md) 重读副本、核对摘要并恢复切片物理约束，不依赖原体路径。示例以固定种子构造，记录的是数组字节摘要。两种摘要针对的字节序列不同，不能直接互换。

## 依赖关系

上游为[工作区](workspace.md)和[绘图进程桥](engine.md)，依赖 [studio 可选依赖组](../../pyproject.toml)及[图型定义](catalog.md)。下游[科学绘图](science.md)从已规范化的网格计算窗口和统计，坐标系与物理配准仍需数据提供者确认。

## 验证

执行 `python -m pytest tests/core/test_io.py tests/studio/test_studio_data.py tests/studio/test_studio_tables.py tests/studio/test_studio_containers.py tests/studio/test_studio_seismic.py tests/studio/test_studio_volumes.py tests/studio/test_studio_sparse.py`。大文件、交互选择和快照验证见[回归流程](../engineering.md#回归流程)。涉及端序或道集时用 [verify_studio.py](../../scripts/verify/verify_studio.py) 比较 BIN、SEG-Y、SU 和基准数组。涉及示例时再执行 [verify_roundtrip.py](../../scripts/verify/verify_roundtrip.py)。
