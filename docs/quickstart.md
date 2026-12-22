# Python 与 gfp 入门

适合已有数组、需要脚本批量出图或希望直接调用 CIGVis 的研究者。先完成 [Python 安装](install.md)。下列命令使用已经安装项目的环境。从仓库根执行，若使用 uv 且未激活虚拟环境，在命令前加 `uv run --no-sync`。

## 从配置出图

`gfp` 使用 YAML。[工作台命令行](subsystems/runtime.md)使用 JSON 和工作区记录。两者可以使用同一份原始数据，配置格式不同。

```bash
gfp skills
gfp data examples/data
gfp plan examples/configs/velocity_model.yaml
gfp review examples/configs/velocity_model.yaml
gfp render examples/configs/velocity_model.yaml
gfp render examples/configs/compare_4methods.yaml
```

- [速度模型](../examples/configs/velocity_model.yaml)和[四方法波场](../examples/configs/compare_4methods.yaml)把 PDF 和 PNG 写到 `examples/outputs`。数据和输出相对路径从当前工作目录解析。保留已有结果时，先复制配置并修改 `output_dir`。
- YAML 的 `figure_size` 指初始画布的宽、高，单位为英寸。直接调用这些二维技能时默认紧裁边界，成品页宽可能变化。需要固定论文栏宽时使用[工作台导出](studio.md#导出与复现)并检查最终页宽。
- `plan` 展示解析结果与匹配的执行类。`review` 只检查配置，出现提示时也可能返回成功。`render` 实际运行，并打印保存路径与审查消息。出图后还要复核图片。
- `data` 保留已有文件。只有四个方法文件全部缺失时才一起生成它们。新生成的 `method_deepwave.npy` 使用扰动近似，详见[样例生成器](../src/geophysics_forward_plotting/utils/sample_data.py)。请用实测或独立计算结果报告研究结论。
- 需要读取 BIN、SEG-Y 或 SU 时，在任务的 `data_options` 描述布局和读入参数。参照[读取实现](../src/geophysics_forward_plotting/core/io.py)与[格式用例](../tests/core/test_io.py)核对字段。工作台的上传参数见[导入真实数据](mcp.md#导入真实数据)。

## 直接传入数组

下面创建一幅合成速度模型。第一维是深度，第二维是水平距离。左上角样点中心对应距离 −1 km、深度 0 km。

```python
from pathlib import Path

import numpy as np
from matplotlib import pyplot as plt
from geophysics_forward_plotting import FigureTask, PlottingAgent
from geophysics_forward_plotting.core.models import DataContext

z, x = np.mgrid[0:81, 0:121]
velocity = 1600 + z * 9.0 + 350 * (z > 36 + 6 * np.sin(x / 14))
task = FigureTask(
    task_type="velocity_model",
    title="Synthetic velocity model",
    dx=0.02, dz=0.01, x0=-1.0, z0=0.0,
    x_label="Distance (km)", y_label="Depth (km)",
    colorbar_label="Velocity (m/s)",
    output_dir=Path("outputs/quickstart"),
    export_formats=("png",), dpi=300,
    parameters={"data_layout": "nz_nx", "cmap": "cividis"},
)
result = PlottingAgent().run(task, DataContext(raw_data=(velocity,)))
print(result.saved_paths)
print(result.review_messages)
plt.close(result.figure)
```

同一接口也能执行文件任务。使用 `PlottingAgent().run_from_yaml("examples/configs/velocity_model.yaml")` 可以取得 `FigureResult`，包括图对象、元数据、已保存路径和审查消息。

## 时间域误差示例

[误差配置](../examples/configs/error_map.yaml)与[直接调用脚本](../examples/scripts/demo_error_map.py)使用仓库里的 `shot_record.npy` 和 `shot_smooth.npy`。按该配置，第一个数组减第二个数组。两者均为时间 × 道，`data_layout` 为 `nt_nx`，用 `dt` 表示时间间隔，用 `t0` 表示时间原点。`gfp data` 不会补齐平滑道集，缺文件时请先准备两份配准的数据。深度域对应 `dz` 与 `z0`。

## 方法评估

只想并排比较波场时使用上面的四方法 YAML。需要同时报告新方法与多个基线时，用 `MethodEvaluationAgent.evaluate`。传入一个 `new_method`、非空 `baselines` 和可选的独立 `reference`，每个方法用 `MethodResult(name, data, runtime=...)` 描述。运行时间以秒计，只有全部提供时才生成性能图。选择 `figure_kind` 并明确 `dx` 和对应的 `dt` 或 `dz`。从 `report.render_text()` 查看报告。

[评估脚本](../examples/scripts/demo_method_evaluation.py)还需要 [perf.json](../examples/data/perf.json) 中的耗时。`gfp data` 不会创建该文件。演示包含估算的耗时，仅用于展示报告结构。接口与面板顺序见 [Python 子系统](subsystems/python.md)。

## 三维和交互切片

选择[可选依赖](install.md)并在支持相应图形环境的桌面运行。先确认输入轴序、切片位置与后端，再看[体绘制脚本](../examples/scripts/demo_volume_3d.py)、[切片脚本](../examples/scripts/demo_sliceviewer.py)和对应的[科研技能](conventions.md)。缺少相关 CIGVis 能力时会报错。工作台的静态二维预览无法替代交互窗口。
