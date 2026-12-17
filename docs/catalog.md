# 地球物理科研图型清单

按研究问题归类，共 9 个方向、44 种可执行图型。每个 figure 标识只计一次。
更换配色、导出格式、栏宽和误差模式不另计。这里统计工作台的支持范围，不代表论文使用频率或学科重要程度。

[下载 CSV](catalog.csv) · [工作台操作](studio.md) · [MCP 说明](mcp.md)

| 方向 | 数量 | 全部图型 |
|---|---:|---|
| 地震勘探 | 6 | 速度模型、单炮记录、波场快照、变面积波形图、叠后地震剖面、地震时间切片 |
| 重力与磁法 | 4 | 布格重力异常图、总磁场异常图、重力拟合剖面、磁异常水平总梯度 |
| 反演与评价 | 7 | 多方法对比、误差分布图、反演收敛曲线、观测与预测交会图、模型不确定度、正则化 L 曲线、残差统计图 |
| 频谱与信号 | 5 | 时频谱、单边振幅谱、频率–波数谱、归一化自相关、面波频散曲线 |
| 地震学 | 5 | 震中分布图、震源深度剖面、震级–频度关系、地震走时曲线、震级时间序列 |
| 测井与岩石物理 | 4 | 多道测井曲线、速度–密度交会图、声阻抗与反射系数、孔隙度直方图 |
| 电法与电磁 | 5 | 大地电磁响应、电阻率反演剖面、激电充电率剖面、瞬变电磁衰减、电阻率测深曲线 |
| 测地与观测系统 | 5 | GNSS 速度场、InSAR 视线向形变、位移时间序列、震源与接收器布设、方位角玫瑰图 |
| 计算性能 | 3 | 耗时与加速比、并行扩展效率、精度与成本 |

网格默认纵轴在前，横轴在后。转置矩阵须明确指定 `xy`。地图用本地平面坐标，表格按列顺序读入。

## 地震勘探

| 图型与调用标识 | 用途 | 输入与单位 | 注记 |
|---|---|---|---|
| 速度模型<br>`velocity_model` | 识别速度界面、断层与高速体，检查正演初始条件。 | Velocity (m/s)，深度 (km) × 距离 (km) | 见输入单位 |
| 单炮记录<br>`shot_record` | 追踪直达波、反射同相轴和折射到时。 | Amplitude (a.u.)，时间 (s) × 距离 (km) | 见输入单位 |
| 波场快照<br>`wavefield_snapshot` | 查看同一时刻的波前、散射与边界反射。 | Amplitude (a.u.)，深度 (km) × 距离 (km) | 见输入单位 |
| 变面积波形图<br>`wiggle` | 逐道查看相位和初至，填充正半波。 | Amplitude (a.u.)，时间 (s) × 距离 (km) | 按给定道间隔抽道，仅用于波形判读。 |
| 叠后地震剖面<br>`seismic_section` | 检查双程时间域反射层连续性与构造错断。 | Amplitude (a.u.)，时间 (s) × 距离 (km) | 输入已叠加的振幅矩阵。 |
| 地震时间切片<br>`seismic_time_slice` | 沿同一双程时间查看地震振幅的横向变化，识别断层与古河道。 | Amplitude (a.u.)，测线 Y (km) × 道 X (km) | 输入测线 × 道的水平振幅网格。X 沿道，Y 沿测线，间距单位为 km。示例为 1.20 s 合成切片。 |

## 重力与磁法

| 图型与调用标识 | 用途 | 输入与单位 | 注记 |
|---|---|---|---|
| 布格重力异常图<br>`gravity_anomaly` | 用平面等值线和填色检查已校正重力异常的空间分布。 | Bouguer anomaly (mGal)，北向 (km) × 东向 (km) | 需提供完成布格改正的规则网格。坐标为局部东、北向距离。 |
| 总磁场异常图<br>`magnetic_anomaly` | 从总场异常中识别异常带的走向与极性。 | TMI anomaly (nT)，北向 (km) × 东向 (km) | 输入已去除背景场的总磁场异常。 |
| 重力拟合剖面<br>`gravity_profile` | 比较实测和正演重力异常，同时检查残差。 | Distance (km) / Observed (mGal) / Predicted (mGal) | 下图残差为预测值减实测值。 |
| 磁异常水平总梯度<br>`horizontal_gradient` | 突出磁异常变化较快的边界。 | 总场异常 (nT)，北向 (km) × 东向 (km) | 输入总场异常网格 (nT)。用实际网格间距计算 √[(∂T/∂x)² + (∂T/∂y)²]，边缘为单边差分。 |

## 反演与评价

| 图型与调用标识 | 用途 | 输入与单位 | 注记 |
|---|---|---|---|
| 多方法对比<br>`multi_method_comparison` | 在相同物理范围和全局色标下对照 2 至 4 个方法。 | 2-4 份同网格的场值，首幅为基准，深度 (km) 或时间 (s) × 距离 (km) | 同网格且单位相同。将所有面板的振幅合并后计算一次色限，共用一条色标。 |
| 误差分布图<br>`error_map` | 定位预测偏差，选择有符号、绝对或相对误差。 | 预测与参考两份同网格的场值，深度 (km) 或时间 (s) × 距离 (km) | 依次传入预测值 P 与参考值 R。有符号 P − R，绝对值 \|P − R\|，相对值 (P − R) / max(\|R\|, 1e−10)。 |
| 反演收敛曲线<br>`convergence` | 比较两种方法随迭代次数的目标函数变化。 | Iteration (count) / Objective A (1) / Objective B (1) | 输入同一定义的正目标函数。两种方法共用对数纵轴。 |
| 观测与预测交会图<br>`observed_predicted` | 依据 1:1 线和均方根误差检查速度拟合偏差。 | Observed (m/s) / Predicted (m/s) | RMSE = √mean[(P − O)²]，两坐标轴比例与范围一致。 |
| 模型不确定度<br>`uncertainty` | 展示不同深度的速度后验中位数和可信区间。 | Depth (km) / P05 (m/s) / P50 (m/s) / P95 (m/s) | 输入已计算的分位数。色带为第 5 至第 95 百分位。 |
| 正则化 L 曲线<br>`l_curve` | 考察数据残差与模型粗糙度之间的权衡。 | Residual norm (1) / Roughness norm (1) / Lambda (1) | 使用正的无量纲范数和正则化参数。保留给定扫描顺序。 |
| 残差统计图<br>`residual_histogram` | 量化拟合残差的偏移和离散程度。 | Observed (ms) / Predicted (ms) | 按 P − O 统计频次，标注均值与总体标准差。 |

## 频谱与信号

| 图型与调用标识 | 用途 | 输入与单位 | 注记 |
|---|---|---|---|
| 时频谱<br>`time_frequency` | 识别瞬态信号及其主频随时间的变化。 | Time (s) / Amplitude (a.u.) | 等间隔采样。Hann 窗短时傅里叶变换，75% 重叠。以谱峰为 0 dB，截断至 −80 dB。 |
| 单边振幅谱<br>`amplitude_spectrum` | 定量读取主频与有效带宽。 | Time (s) / Amplitude (a.u.) | 等间隔实信号去均值后做离散傅里叶变换，除以 N，直流与奈奎斯特以外的单边振幅乘 2。 |
| 频率–波数谱<br>`fk_spectrum` | 按频率和空间波数分离具有不同视速度的同相轴。 | 振幅 (a.u.)，时间 (s) × 距离 (km) | 对规则炮集去道均值并施加二维 Hann 窗。按 exp[−2πi(ft+kx)]，取非负频率，20 log10(\|F\|/max\|F\|)，下限 −80 dB。 |
| 归一化自相关<br>`autocorrelation` | 检查波列周期和潜在多次波时延。 | Time (s) / Amplitude (a.u.) | 等间隔信号去均值，线性自相关除以零延迟能量，显示非负时延。 |
| 面波频散曲线<br>`dispersion` | 比较基阶和高阶面波的相速度频散。 | Frequency (Hz) / Fundamental (km/s) / First overtone (km/s) | 输入完成拾取的两个模态相速度，频率递增。 |

## 地震学

| 图型与调用标识 | 用途 | 输入与单位 | 注记 |
|---|---|---|---|
| 震中分布图<br>`epicenters` | 以圆面积区分震级，按震源深度着色。 | East (km) / North (km) / Depth (km) / Magnitude (Mw) | 局部投影坐标。圆面积随震级单调增大。 |
| 震源深度剖面<br>`hypocenters` | 检查沿测线投影的地震活动倾向与深度范围。 | Along profile (km) / Depth (km) / Magnitude (Mw) | 输入已投影到剖面的沿线距离。 |
| 震级–频度关系<br>`magnitude_frequency` | 检查不同震级阈值以上的累计地震次数。 | Magnitude (Mw) | 统计 N(Mw ≥ M) 并使用对数纵轴。未估计目录完整性震级或 b 值。 |
| 地震走时曲线<br>`travel_time` | 对照纵波和横波走时，判读两相到时差。 | Distance (km) / P arrival (s) / S arrival (s) | 横轴为震中距，纵轴为自发震开始的走时。 |
| 震级时间序列<br>`magnitude_time` | 查看地震序列中不同震级事件的时序与聚集性。 | Elapsed time (d) / Magnitude (Mw) | 自目录起点以来的天数。 |

## 测井与岩石物理

| 图型与调用标识 | 用途 | 输入与单位 | 注记 |
|---|---|---|---|
| 多道测井曲线<br>`well_logs` | 沿同一深度并排检查自然伽马、密度与纵波速度。 | Depth (m) / Gamma ray (API) / Density (g/cm³) / Vp (km/s) | 深度严格递增，三个道共用深度范围。 |
| 速度–密度交会图<br>`velocity_density` | 比较岩石纵波速度、体密度与孔隙度。 | Density (g/cm³) / Vp (km/s) / Porosity (%) | 各列需来自同一深度或同一岩样。 |
| 声阻抗与反射系数<br>`impedance` | 从同深度密度和纵波速度计算阻抗与界面反射系数。 | Depth (m) / Density (g/cm³) / Vp (km/s) | Z = ρVp，单位 MRayl。正入射 R = (Z₂ − Z₁)/(Z₂ + Z₁)，绘于相邻深度中点。 |
| 孔隙度直方图<br>`porosity_histogram` | 统计孔隙度分布并标出样本中位数。 | Porosity (%) | 每条记录权重相同，按区间统计频数。 |

## 电法与电磁

| 图型与调用标识 | 用途 | 输入与单位 | 注记 |
|---|---|---|---|
| 大地电磁响应<br>`mt_response` | 同时查看视电阻率、阻抗相位及其随周期的变化。 | Period (s) / Apparent resistivity (Ω m) / Phase (°) | 单一阻抗分量。周期和视电阻率取对数轴，输入原始正值。 |
| 电阻率反演剖面<br>`resistivity_section` | 在对数色标下区分导电体与高阻体。 | Resistivity (Ω m)，深度 (km) × 距离 (km) | 输入反演电阻率的正值网格 (Ω m)，不预先取对数。 |
| 激电充电率剖面<br>`ip_section` | 展示充电率异常与深度的关系。 | Chargeability (mV/V)，深度 (km) × 距离 (km) | 见输入单位 |
| 瞬变电磁衰减<br>`tem_decay` | 在双对数坐标检查关断后感应电压的衰减。 | Delay (ms) / Voltage magnitude (µV) | 仅接受正的延迟时间和电压幅值。 |
| 电阻率测深曲线<br>`dc_sounding` | 读取视电阻率随供电半极距的变化。 | AB/2 (m) / Apparent resistivity (Ω m) | 施伦贝谢装置。双对数坐标，输入正的半极距与视电阻率。 |

## 测地与观测系统

| 图型与调用标识 | 用途 | 输入与单位 | 注记 |
|---|---|---|---|
| GNSS 速度场<br>`gnss_vectors` | 通过带参考箭头的水平速度矢量识别形变方向。 | East (km) / North (km) / East velocity (mm/yr) / North velocity (mm/yr) | 使用同一参考框架的局部坐标和水平速度。箭长使用统一比例尺。 |
| InSAR 视线向形变<br>`insar` | 查看局部投影下的视线向位移和沉降范围。 | LOS displacement (mm)，北向 (km) × 东向 (km) | 输入已解缠并转换为毫米的位移，正值朝向卫星。 |
| 位移时间序列<br>`displacement` | 检查站点位移趋势和随时间变化的观测不确定度。 | Elapsed time (d) / Displacement (mm) / Standard deviation (mm) | 色带表示观测值 ±1 个标准差。 |
| 震源与接收器布设<br>`survey_geometry` | 核查平面观测系统覆盖与布设缺口。 | East (km) / North (km) / Type (0/1) | 类型 0 为接收器，1 为震源。坐标为局部东、北向距离。 |
| 方位角玫瑰图<br>`azimuth_rose` | 统计射线或测线的方向覆盖。 | Azimuth (°) | 北为 0°，顺时针增加。按 15° 分箱，半径表示计数，不做 180° 合并。 |

## 计算性能

| 图型与调用标识 | 用途 | 输入与单位 | 注记 |
|---|---|---|---|
| 耗时与加速比<br>`performance` | 根据实测计时对比各方法耗时与加速比。 | Runtime (s) | 按输入行关联方法名。首行为基准，加速比 Sᵢ = T₀ / Tᵢ。 |
| 并行扩展效率<br>`scaling` | 对照实际与理想强扩展加速比并计算并行效率。 | Workers (count) / Runtime (s) | 固定工作量，首行 p₀ 为基准。S = T(p₀)/T(p)，E = 100 S p₀/p。 |
| 精度与成本<br>`accuracy_cost` | 分析不同计算开销下相对 L2 误差的变化。 | Runtime (s) / Relative L2 error (1) | 基准为给定的参考解。输入已计算的 ‖P − R‖₂ / ‖R‖₂，参考解范数须非零。 |

## 选型依据

图型选用结合本仓库的科研流程和下列公开技术资料。合成示例由本项目生成，引用仅用于说明研究问题与计算约定。

- 勘探地震图件与可视化参见 [CIGVis Gallery](https://cigvis.readthedocs.io/en/latest/gallery/index.html)。
- 地震目录和空间剖面参见 [PyGMT Cross section](https://www.pygmt.org/latest/gallery/images/cross_section.html)。
- 重力异常建模参见 [SimPEG Gravity](https://simpeg.xyz/user-tutorials/fwd-gravity-anomaly-3d/)。
- 磁异常建模参见 [SimPEG Magnetics](https://simpeg.xyz/user-tutorials/fwd-magnetics-induced-3d/)。
- 大地电磁剖面参见 [MTpy Profiles](https://mtpy-v2.readthedocs.io/en/stable/notebooks/2_MTData_profile.html)。
- 离散频率和归一化约定参见 [NumPy FFT](https://numpy.org/doc/stable/reference/routines.fft.html)。
