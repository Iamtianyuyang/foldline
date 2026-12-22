# 图型目录与请求解析

[子系统索引](README.md) · [整体架构](../architecture.md)

## 职责

定义可选图型、接收的请求字段和能在读文件前判定的组合约束。每个图型的输入列、物理量和用途都来自 [catalog.json](../../src/geophysics_forward_plotting/studio/catalog.json)，发布给用户的表格由此[生成](../catalog.md)。

## 接口

[catalog.rs](../../studio/src/domain/catalog.rs) 的 `spec` 按标识精确查找，`search` 在中英文名称、标识、分组、用途、备注与列名中做小写子串匹配。`catalog` 按声明顺序返回图型、分组计数、调色板、版本和已解析的示例。`Request::resolve` 接受下表字段，`Request` 和 `Sampling` 均拒绝未知键。下文的“配对图”指 `multi_method_comparison` 和 `error_map`。

| 请求字段 | 含义与组合条件 |
|---|---|
| `figure` | 必填，目录中的图型 ID |
| `source` | 必填，`demo` 使用示例，`data` 使用工作区记录 |
| `datasets` | 示例为空。导入时，多方法按参考在先传 2 至 4 个 ID，独立误差按预测、参考传两个，其余传一个。每个 ID 为 32 位十六进制 |
| `sampling` | 导入网格必填正间距 `dx/dy`、首样点中心 `x0/y0` 和轴序 `order`（`yx` 或 `xy`）。时间单位 s，空间单位 km。表格省略，示例沿用目录值 |
| `region` | 配对图可给 `[xmin, xmax, ymin, ymax]`，每对上下界严格递增 |
| `profile_at` | 配对图可按时间或深度取横向曲线，取选区内最近一行 |
| `residuals` | 仅多方法对比可附加 `signed`、`absolute` 或 `relative` 组图 |
| `clim` | 有色图的网格可给递增上下限，绝对值至多 1e80。有符号量关于零对称，对数电阻率下限为正 |
| `vertical` | 导入配对图必选 `time` 或 `depth`，其余使用模板布局 |
| `field` | 炮集、地震剖面、波场快照与配对图默认 `amplitude`。导入时还可选 `pressure`，导入配对图另可选 `velocity`。速度模型固定为 `velocity`，其他图型省略 |
| `methods` | 多方法示例 2 至 4 个，导入时与文件一一对应。性能示例 4 个，导入时 2 至 8 个。收敛图 2 个。其余为空 |
| `title` | 默认英文名，空串隐藏。最多 80 个字符，禁止控制字符 |
| `palette` | 按有符号性选目录的发散或顺序色图，可加减 `_r` 反转。无色图时留空 |
| `width` | 默认 7 英寸。`multi_method_comparison`、`well_logs`、`impedance`、`performance` 固定 7，其他也可选 3.5 或 5.5 |
| `dpi` | 出版分辨率 300、450 或 600，默认 600 |
| `percentile` | 90 至 100，有符号量默认 99，其他默认 100 |
| `error_mode` | 默认 `signed`。仅独立误差图可改为 `absolute` 或 `relative` |
| `skip` | 变面积图的抽道间隔，整数 1 至 10000，默认 10 |
| `gain` | 增益 0.05 至 8，默认 1 |
| `svg` | 是否额外写出 SVG，默认关闭 |

方法名去首尾空白后须非空、忽略大小写唯一、至多 20 个字符，不能含控制字符或以 `=`、`+`、`-`、`@` 开头。

## 数据流

先校验来源、数量与轴，再由图型、物理量和误差模式确定有符号性，最后补全色图、名称、版面与截幅参数。校验通过后将同一个解析结果交给绘图和清单写入。形状是否一致、采样中心是否落入范围由后续数据处理确认。地震时间切片 `seismic_time_slice` 采用有符号振幅和双空间轴的 `map` 布局，输入方向在[数据准备](data.md#数据流)阶段核对。

## 状态管理

Rust 编译时嵌入 JSON，进程首次访问时解析到只读的 `SPECS`。请求按值解析，重复解析同一完整请求应得到相同结果。修改目录后须重编 Rust，并让 Python 端使用同一份定义。

## 依赖关系

[程序入口](runtime.md)、[HTTP](http.md) 和 [MCP](mcp.md) 使用目录及类型定义。[工作区](workspace.md) 持有记录和输入路径，[数据准备](data.md) 执行文件级校验。

## 验证

运行 `cargo test --locked catalog::tests`，确认 ID 唯一、示例解析幂等、表格拒绝网格采样、固定版式拒绝窄幅。新增字段或图型时同步[文档检查](../engineering.md#文档同步检查)和[图型更新流程](../engineering.md#更新图型)。
