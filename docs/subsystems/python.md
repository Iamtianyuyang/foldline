# Python 任务与方法评估

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

为脚本、批量 YAML 和直接传入的 NumPy 数组提供任务建模、执行类选择、方法评估与结果审查。工作台复用其中的核心绘图能力。Python 直接调用不经过 Rust 工作区。

## 接口

[包入口](../../src/geophysics_forward_plotting/__init__.py) 导出 `FigureTask`、`FigureResult`、`PlottingAgent`、`SkillRegistry`、`MethodResult`、`EvaluationReport` 和 `MethodEvaluationAgent`。`DataContext` 从 [core.models](../../src/geophysics_forward_plotting/core/models.py) 导入。可运行用例见 [Python 入门](../quickstart.md)。

[命令行](../../src/geophysics_forward_plotting/cli/main.py) 由 `gfp` 进入。它与 [Rust 命令行](runtime.md) 的输入格式和保存方式各自独立。

| 命令 | 操作 |
|---|---|
| `render` | 解析一份 YAML，运行任务，打印路径与审查消息 |
| `plan` | 显示配置解析结果与候选执行类，不读取绘图结果 |
| `review` | 调用任务级检查，有提示也可能正常退出 |
| `skills` | 列出当前默认注册表中的可执行技能及优先级 |
| `data` | 在指定目录准备可复现示例数据 |
| `agent-skills` | 转交[文本技能管理](skills.md) |

## 数据流

[Planner](../../src/geophysics_forward_plotting/agent/planner.py) 从 YAML 或字典生成任务，`batch_from_yaml` 可批量解析。[PlottingAgent.run](../../src/geophysics_forward_plotting/agent/plotting_agent.py) 先执行 `DataInspectorSkill`，无论数据来自路径还是内存。`TaskRouter` 从注册表匹配 `can_handle`，按优先级数值和名称升序选取。随后运行 `skill.run` 和 `skill.review`，默认再运行 `run_review`。

[core/io.py](../../src/geophysics_forward_plotting/core/io.py) 的直接地震文件读取在载入道集前校验采样间隔。此入口仍按整道集处理。需要从大型规则三维体选择二维平面时，使用[工作台切片入口](../studio.md#读取三维切片)。

[MethodEvaluationAgent.evaluate](../../src/geophysics_forward_plotting/agent/method_evaluation_agent.py) 校验新方法、基线与可选参考场的形状，生成指标、图件和文字报告。对比面板按新方法在先的顺序最多展示四种，齐备的耗时才会触发性能图。这里的基线和真实参考场分别传入，不能照搬工作台的文件排列。

`evaluate` 对 `shot_record` 选用 `dt`，其他类别用 `dz`。当前接口没有原点参数，内部比较图和误差图把选出的纵向步长统一传给零原点任务的 `dz`，由外层指定轴标签。需要保留非零原点或检查时间轴元数据时，使用显式布局与 `t0` 的独立 `FigureTask` 或工作台请求。

## 状态管理

每个默认 `PlottingAgent` 有自己的注册表。`register` 遇到同名实现时需显式允许替换。`FigureResult` 保存图对象、元信息、审查消息和输出路径。写文件使用任务指定的输出目录，直接执行相同配置可能覆盖同名文件。

## 依赖关系

依赖 PyYAML、NumPy、[文件读取](data.md)、[后端](backend.md)和包内 [skills](../../src/geophysics_forward_plotting/skills/)。[工作台科学绘图](science.md)按需调用。`skills/` 下的文字说明不会向 Python 注册可执行类。

## 验证

运行 `python -m pytest tests/core/test_agent.py tests/core/test_cli.py tests/core/test_registry.py tests/skills/test_data_inspector.py tests/skills/test_figure_review.py`。新增类型时检查模型、路由和审查是否都能处理它，并用 [YAML 示例](../../examples/configs/) 验证路径与输出。
