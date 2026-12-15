# 科研规则索引

任务选择与交付顺序见 [AGENTS.md](../AGENTS.md#科研任务)。各专项说明直接链接到 [skills/](../skills/)，便于维护同一处原文。下表按要解决的问题查找。

| 研究步骤 | 详细规则 |
|---|---|
| 确认任务类别与默认行为 | [绘图总入口](../skills/geophysics-forward-plotting/SKILL.md) |
| 判读文件、数组形状、单位和物理轴 | [数据检查](../skills/data-inspector/SKILL.md) |
| 选择 CIGVis API，核对调用时的轴序 | [后端用法](../skills/cigvis-api-plotting/SKILL.md) |
| 展示地下介质结构 | [速度模型](../skills/velocity-model-plotting/SKILL.md) |
| 展示某一时刻的空间场 | [波场快照](../skills/wavefield-snapshot-plotting/SKILL.md) |
| 查看传播事件与到时 | [单炮记录](../skills/shot-record-plotting/SKILL.md) |
| 比较地震道波形与极性 | [变面积图](../skills/wiggle-plotting/SKILL.md) |
| 并排展示同一问题的多个解 | [多方法对比](../skills/multi-method-comparison/SKILL.md) |
| 定位参考场和预测场的差异 | [误差图](../skills/error-map-plotting/SKILL.md) |
| 对照时间、加速比和硬件设置 | [性能绘图](../skills/performance-plotting/SKILL.md) |
| 联合分析精度、成本和局限 | [方法评估](../skills/method-evaluation/SKILL.md) |
| 从体数据生成三维视图 | [体绘制](../skills/volume-3d-plotting/SKILL.md) |
| 交互选择体数据切片 | [切片查看器](../skills/sliceviewer-plotting/SKILL.md) |
| 审查结果和交付物 | [图件审查](../skills/figure-review/SKILL.md) |

## 按实现核对结果

- 核对工作台输入列、单位和预处理条件时查[图型清单](catalog.md)。选定程序入口后，查[数据准备](subsystems/data.md)或 [Python 任务](subsystems/python.md)确认数组在哪一步转换。
- 核对误差定义、参考顺序、选区、取线或性能基准时查[论文对比](studio.md#论文对比)。遇到同一方法不同实现的数值差异，先用相同网格、同一基准和相同的物理范围复算。
- 核对图幅、字体和导出时查[版面规范](../DESIGN.md)与[成品说明](studio.md#导出与复现)。审核时区分时间或深度剖面、平面地图、曲线与离散标记，按各自物理含义检查方向和图例。
