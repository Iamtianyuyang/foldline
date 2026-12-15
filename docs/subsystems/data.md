# 数据读取与准备

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

把上传的文件或合成示例转为可分析的实数数组。分两次判断输入，导入时验证文件本身，选定图型后验证物理布局、数量及各列含义。

## 接口

- [core/io.py](../../src/geophysics_forward_plotting/core/io.py) 提供 `load_array_with_metadata`。工作台对 BIN、SEG-Y、SU 使用这一入口，直接 Python 任务也可调用它。
- [studio/data.py](../../src/geophysics_forward_plotting/studio/data.py) 的 `read(path, options)` 返回数组与元数据，`prepare(config, spec, arrays, sources)` 返回规范化数组元组，`validate_table` 实施列级约束。
- [samples.py](../../src/geophysics_forward_plotting/studio/samples.py) 的 `samples` 依据目录定义和方法数量构造可复现的示例。各图需要的具体列见[图型清单](../catalog.md)。

## 数据流

1. 工作台用 UTF-8 读取 CSV 并允许 BOM。首行可作为表头，后续按逗号读数。NPY 核对文件标记，禁用 pickle，通过只读映射打开。BIN 在读取前核对形状、元素宽度、偏移与文件总长。
2. `validate_values` 检查维数、数值个数、类型和有限性，拒绝绝对值超过 1e80 的输入。返回原始形状、类型、最小值、最大值、字节数和文件 SHA-256。若有，保留采样间隔与布局元信息。
3. 表格按位置匹配列，按图型检查正值、单调性、分位数顺序等。频谱分析另查等间隔和非常数信号。网格需形状完全一致且各轴至少两点，禁止用广播弥合形状差异。
4. SEG-Y 和 SU 以时间 × 道交付，只接受时间域 `yx`，核对头段时间间隔。其他网格按 `order` 统一为纵向 × 横向，`xy` 在此转置一次。地图比例、抽道后规模和 F–K 另有限制，见[输入限制](../studio.md#选择输入)。

## 状态管理

导入选项与摘要随数据清单保存。再次绘图时由 [worker](engine.md) 重读输入并对照原始文件摘要，改变的文件需重新导入。示例以固定种子构造，记录的是数组字节摘要。两种摘要针对的字节序列不同，不能直接互换。

## 依赖关系

上游为[工作区](workspace.md)和[绘图进程桥](engine.md)，依赖 NumPy、[图型定义](catalog.md)和地震格式读取依赖。下游[科学绘图](science.md)从已规范化的网格计算窗口和统计，坐标系与物理配准仍需数据提供者确认。

## 验证

执行 `python -m pytest tests/test_io.py tests/test_studio_data.py`。涉及端序或道集时用 [verify_studio.py](../../scripts/verify_studio.py) 比较 BIN、SEG-Y、SU 和基准数组。涉及示例时再执行 [verify_roundtrip.py](../../scripts/verify_roundtrip.py)。
