# 工作台科学绘图

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

从已解析的请求生成主图、可选附图和可追溯报告。坐标、统计与彩图共用同一组数值。该层对图型含义负责，磁盘记录由工作区发布。

## 接口

[render.draw(config, arrays, sources)](../../src/geophysics_forward_plotting/studio/figures/render.py) 返回 Matplotlib 图对象、报告和附件字典。`make_task` 将模板、物理量、采样、域和版面映射到 `FigureTask`。`review_and_measure` 返回检查结果、警告、元数据和坐标读数需要的轴信息。[comparison.py](../../src/geophysics_forward_plotting/studio/figures/comparison.py) 负责 `window`、`analyze`、`save_profile` 等比较操作。

## 数据流

1. `prepare` 完成布局校验。配对图用 `window` 按采样中心裁剪，按截取后的首样点修正原点，建立参考场和预测场的对应关系。
2. 网格和时频图走 [sections.section](../../src/geophysics_forward_plotting/studio/figures/sections.py)，其他表格走 [charts.chart](../../src/geophysics_forward_plotting/studio/figures/charts.py)。核心剖面复用 `PlottingAgent`，地震剖面复用炮集任务，激电剖面复用速度模型绘制路径。地震时间切片以测线 Y 和道 X 构成等比例平面，Y 向上，有符号振幅共用对称色限。谱分析函数见 [spectra.py](../../src/geophysics_forward_plotting/studio/figures/spectra.py)。
3. 若请求固定色限，应用到主图中的图像并核对返回值。`analyze` 使用未截幅数值计算指标和横向取线。对比时单精度网格可保留原精度，误差和分块指标用双精度计算，色限使用全选区的精确统计。三面板时加入指标表。`residual_page` 调用误差计算逻辑，独立确定残差页的色限并审查。公式和输入顺序见[论文对比](../studio.md#论文对比)。
4. `review_and_measure` 按 `PREVIEW_DPI` 绘制并固定排版，核对图题、刻度与文字边界，记录坐标轴的归一化位置。切换输出分辨率时沿用这套布局。由[绘图进程桥](engine.md)输出预览或正式文件，补充数据来源、文件列表与依赖版本。

## 状态管理

每次请求单独构造任务、图对象与附件，绘图样式限定在上下文内。核心任务在这里关闭提前的全局审查，待各面板和附图组合完再审查。错误阻止发布。工作进程把缺失字形和约束排版失败升级为输入错误，其他可报告提示随结果返回。

## 依赖关系

依赖[数据准备](data.md)、[Python 任务系统](python.md)、[绘图后端](backend.md)与 NumPy。上游由[绘图进程桥](engine.md)驱动，轴信息由[前端](frontend.md)用于鼠标读数。

## 验证

运行 `python -m pytest tests/studio/test_studio_figures.py tests/core/test_scientific_invariants.py tests/studio/test_studio_time_slice.py tests/studio/test_large_comparison.py`。布局变化另跑 [verify_layout.py](../../scripts/verify/verify_layout.py)，检查窄幅、极端单位和中英文标题。变更方法对比时把选区、曲线 CSV 和未截幅数组分别对照。
