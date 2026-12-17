# 在 MCP 客户端使用层迹 Foldline

## 连接

在 Foldline 工作台左侧导航中点击“MCP”（窄屏在底部）。从“MCP 配置”复制或保存当前机器生成的 JSON，合并到支持 stdio 的客户端配置。软件不会修改你的客户端。配置含绝对路径，移动程序或工作区后请重新生成。

以下为路径示例。Windows 完整包会在可执行文件旁查找 `runtime/python.exe`。开发环境可在全局选项中增加 `--python` 和解释器的绝对路径。

```json
{
  "mcpServers": {
    "gfp-studio": {
      "command": "D:/Apps/GFP-Studio/gfp-studio.exe",
      "args": ["--workspace", "D:/Research/Paper01/.gfp", "mcp"]
    }
  }
}
```

stdio 进程由客户端启动，不要求 Web 服务在线。若需要共享导出记录，两者必须指定同一工作区。每个进程有独立的绘图队列。标准输出用于协议通信，诊断信息写入标准错误。

连接后可用 `initialize` 响应的 `serverInfo` 核对启动的程序。`name` 为 `gfp-studio`，`title` 为“层迹 Foldline”，`version` 与 `gfp-studio --version` 显示的公开版本一致，保留更新号的前导零。

## 九个工具

| 名称 | 参数 | 返回值或影响 |
|---|---|---|
| `list_figures` | 可选 `query`，如“磁法” | 可用图型及标识，包含学科和布局 |
| `describe_figure` | `figure` | 图型用途、输入列和物理单位、说明、可选色图、可执行的 demo 请求 |
| `list_datasets` | 空对象 | 工作区 `inbox` 的绝对路径与已导入数据 |
| `probe_dataset` | `name` | 查看收件目录中单个文件的信息、候选变量及形状、表名或地震头段，不建立数据记录 |
| `import_dataset` | `name` 和可选 `options` | 读取指定输入，保存已校验的副本或二维切片并返回 ID |
| `inspect_dataset` | `id` | 读取数据清单，含维度、类型、范围、文件名、头段信息和 SHA-256 |
| `preview_figure` | 完整绘图请求 | 主图 PNG、可选曲线和残差 PNG，另有审查报告与指标，不写历史 |
| `render_figure` | 同上 | 写入新的导出目录，返回 `id`、`directory`、清单和文件名 |
| `get_export` | `id` | 获取已有导出的配置与报告 |

工具参数平铺传递。`preview_figure` 返回图片内容块，次序为主图、曲线（若有）、残差图（若有）。`render_figure` 只返回结构化信息，本机文件可从 `directory` 访问。MCP 入口没有删除工具，也不能指定任意输入或输出路径。

## 可直接发送的对比请求

先调用 `describe_figure` 并传入 `{"figure":"multi_method_comparison"}`，再用下列请求调用 `preview_figure`。确认返回的坐标、色限、公式和基准后，把同一份参数传给 `render_figure`。

```json
{
  "figure": "multi_method_comparison",
  "source": "demo",
  "methods": ["Reference", "Method A", "Method B", "Method C"],
  "region": [0.3, 7.2, 0.3, 3.3],
  "profile_at": 1.8,
  "residuals": "signed",
  "width": 7,
  "dpi": 600,
  "svg": true
}
```

`source` 为 `demo` 时使用固定种子的合成数据。请在研究报告中将示例和实际结果分开。`source` 为 `data` 时必须提供工作区里的数据 ID，找不到输入会返回错误。

## 导入真实数据

1. 使用 `list_datasets` 确认工作区。MCP 只接受 `inbox` 下的单个普通文件名。大体文件在其他位置时，先用同工作区的 [CLI 或 Windows 文件选择器](studio.md#读取三维切片)导入，MCP 可直接使用返回的 ID。
2. 调用 `probe_dataset`，例如传入 `{"name":"volume.sgy"}`。核对结果后，每次用 `import_dataset` 读取一份数据。下面列出典型参数。
3. 使用 `inspect_dataset` 和 `describe_figure` 对照形状、列顺序、单位和头段。核对数据已配准后再构造绘图请求。

| 输入 | `import_dataset` 参数 |
|---|---|
| NPY | `{"name":"field.npy"}` |
| 带表头的 CSV | `{"name":"trace.csv","options":{"header":true}}` |
| 原始 BIN | `{"name":"shot.bin","options":{"shape":[1001,301],"dtype":"float32","endianness":"little","order":"C","offset":0}}` |
| SEG-Y | `{"name":"line.sgy","options":{"endian":"big"}}` |
| SU | `{"name":"line.su","options":{"endian":"little"}}` |
| TSV、TXT、DAT、XYZ | `{"name":"lines.txt","options":{"header":true,"delimiter":"whitespace"}}`。TSV 固定使用制表符，省略 `delimiter` |
| Excel | `{"name":"survey.xlsx","options":{"sheet":"测线","header":true}}` |
| NPZ、MAT、HDF5、NetCDF | `{"name":"field.h5","options":{"key":"run/vp"}}` |
| 三维 NPY | `{"name":"cube.npy","options":{"slice":{"axis":1,"index":200,"transpose":true}}}` |
| 三维 BIN 或二进制 DAT | `{"name":"cube.dat","options":{"shape":[32768,256,1024],"dtype":"float32","endianness":"little","order":"C","slice":{"axis":0,"index":32767}}}` |
| 规则 SEG-Y 或 SU 的时间切片 | `{"name":"volume.sgy","options":{"shape":[32768,256,1024],"endian":"big","slice":{"axis":2,"index":600}}}` |
| HDF5、MAT v7.3 或 NetCDF 的三维变量 | `{"name":"data.nc","options":{"key":"amplitude","slice":{"axis":0,"index":12}}}` |

`delimiter` 可选 `auto`、`whitespace`、`comma`、`tab` 或 `semicolon`。`key` 与 `sheet` 在有多个候选时必须指定。`slice.axis` 和 `slice.index` 都从零开始，`transpose` 默认关闭，地震道文件固定输出方向。使用前核对[格式与轴序](studio.md#选择输入)。切片的 `sha256` 校验工作区 NPY，`volume` 保留原始大小、形状、选面及方向。

真实数据请求模板中的两个 ID 需替换为 `import_dataset` 返回的 32 位十六进制标识。`sampling` 使用第一采样中心和正的采样间距。水平距离及深度为 km，时间为 s。表格图型用数据列给出物理坐标，不传 `sampling`。

```json
{
  "figure": "multi_method_comparison",
  "source": "data",
  "datasets": ["<reference_id>", "<prediction_id>"],
  "vertical": "time",
  "field": "pressure",
  "sampling": {"dx": 0.02, "dy": 0.002, "x0": -3.0, "y0": 0, "order": "yx"},
  "methods": ["Reference", "FD"],
  "profile_at": 0.8,
  "residuals": "relative",
  "palette": "RdBu_r",
  "clim": [-500, 500],
  "dpi": 600,
  "svg": true
}
```

`field` 用于比较图、误差图和支持压力的地震剖面，可取 `amplitude`（任意单位）、`pressure`（Pa），对比与误差图还可用 `velocity`（m/s）。固定物理量的图型按模板要求输入。`clim` 为主图的固定色限，省略时按百分位计算。`residuals` 控制多方法对比附图，`error_mode` 控制独立误差图，二者可取 `signed`、`absolute` 或 `relative`。

## 错误与复核

检查 `isError` 和返回文本。表格缺列、采样未给出、参考和预测形状不一致、原始文件校验值变更、色限不对称时，先纠正输入，不要改用合成示例掩盖错误。失败的绘图不发布清单。图型定义和方法公式见[图型清单](catalog.md)，资源限制见[使用手册](studio.md)。

只向可信客户端提供本机配置。客户端可以读取数据元信息、生成结果并消耗计算资源。除非另有约定，请勿将文件名、图件和导出清单发送到外部服务。
