# 绘图后端与导出

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

集中处理 CIGVis 与 Matplotlib 的轴序差异、绘图原语、坐标范围、色限和文件写出。上层任务描述物理问题，后端接收明确的数组布局和显示参数。

## 接口

[cigvis_backend.py](../../src/geophysics_forward_plotting/backend/cigvis_backend.py) 暴露 `is_available`、`plot2d_image`、`plot2d_on_axes`、`plot1d_trace`、`plot1d_wiggle`、`plot3d_volume` 和 `launch_sliceviewer` 等模块函数。三维调用涉及 `Volume3DHandle` 或 `SliceViewerHandle`，不能按普通二维坐标轴处理。

[axes.py](../../src/geophysics_forward_plotting/utils/axes.py) 生成物理坐标和边界，[colors.py](../../src/geophysics_forward_plotting/utils/colors.py) 提供颜色范围工具，[export.py](../../src/geophysics_forward_plotting/utils/export.py) 的 `save_figure` 返回所写文件的路径。

## 数据流

二维网格以纵向在前传入。适配器绘制 CIGVis 二维图时临时关闭 line-first 转置，保留物理轴方向。多道绘制还要检查抽样后的道数和坐标。上层可通过 `plot2d_on_axes` 在指定轴中取得图像对象，组合面板与共享色标。

`shared_clim` 对全部面板的选区样本求精确百分位。取 100% 时只归并各面板极值，其他百分位在私有双精度缓冲区内计算，避免修改原始网格、裁剪视图或转置视图。覆盖用例见[大数组对比测试](../../tests/studio/test_large_comparison.py)。

三维先解析引擎与所需能力，再创建切片和可选覆盖对象。支持的二维操作在 CIGVis 不可用时可使用 Matplotlib。依赖 CIGVis 的三维能力缺失时会显式抛错。工作台正式写图启用 `preserve_size=True`，保留审查时的纸面尺寸。

## 状态管理

CIGVis 的数据顺序是模块级状态。`_data_order` 在支持该接口时先取旧值，退出时恢复，异常路径也需恢复。Matplotlib 图形和交互窗口有各自的资源生命周期。直接调用者负责在使用后关闭图形或交互服务。工作台对每条任务进行清理。

## 依赖关系

依赖 NumPy、Matplotlib、可选 CIGVis 和相应三维运行环境。上游是 [Python 执行类](python.md)与[工作台剖面](science.md)。轴序相关的工具用法见 [CIGVis 技能](../../skills/cigvis-api-plotting/SKILL.md)。

## 验证

运行 `python -m pytest tests/core/test_cigvis_backend.py tests/skills/test_cigvis_skills.py`。按[工程环境](../engineering.md#工作站开发环境)分别覆盖安装和未安装 CIGVis 的情况。改动轴序时用非方形数组、非零原点和不同间距验证，另外检查异常后的模块状态。
