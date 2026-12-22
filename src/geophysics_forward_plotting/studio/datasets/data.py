"""Numeric data contracts for untrusted files passed by the local Rust service."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np

from .containers import read_container
from .seismic import read_seismic
from .tables import read_table
from .volumes import (
    CONTAINERS,
    MAX_FILE_BYTES,
    MAX_VALUES,
    SEISMIC,
    array_file,
    read_plane,
    require,
)

CATALOG = {
    s["id"]: s
    for s in json.loads((Path(__file__).parents[1] / "catalog.json").read_text("utf8"))
}
PAIRS = {"multi_method_comparison", "error_map"}
SIGNAL = {"amplitude_spectrum", "time_frequency", "autocorrelation"}


def validate_values(a):
    require(
        a.ndim in (1, 2) and 0 < a.size <= MAX_VALUES, "请输入一维或二维数组，每份最多 6400 万个值"
    )
    require(a.dtype.kind in "iuf" and a.itemsize <= 8, "仅接受实数型数值，最大 64 位")
    # min/max propagate NaNs and infinities without allocating a full-size mask.
    low, high = float(a.min()), float(a.max())
    require(math.isfinite(low) and math.isfinite(high), "数据含 NaN 或无穷值，请先处理缺测点")
    require(high <= 1e80 and low >= -1e80, "数值过大，请核对物理单位")
    return low, high


def _describe(path, a, bounds, metadata):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(
        metadata,
        sha256=digest,
        shape=list(a.shape),
        dtype=str(a.dtype),
        minimum=bounds[0],
        maximum=bounds[1],
        size=path.stat().st_size,
    )


def read(path: Path, options: dict) -> tuple[np.ndarray, dict]:
    require(
        0 < path.stat().st_size <= MAX_FILE_BYTES,
        "普通文件应在 1 GiB 以内且非空，大体积文件请使用三维切片",
    )
    require("slice" not in options, "请通过三维切片入口读取")
    suffix = path.suffix.lower()
    meta = {}
    if suffix in {".bin", ".npy"} or (suffix == ".dat" and "shape" in options):
        a = array_file(path, options).matrix()
    elif suffix in CONTAINERS:
        a, meta = read_container(path, options, MAX_VALUES)
    elif suffix in SEISMIC:
        a, meta = read_seismic(path, options, MAX_VALUES)
    else:
        a, meta = read_table(path, options, MAX_VALUES)
    return a, _describe(path, a, validate_values(a), meta)


def snapshot(path: Path, options: dict, folder: Path) -> dict:
    """Publish only a self-contained plane. Never hash or cache the original volume."""
    a, volume = read_plane(path, options)
    return save_plane(folder, a, volume, validate_values(a))


def save_plane(folder, a, volume, bounds):
    """Stage the exact plane already validated for the preview or direct import."""
    output = folder / "input.npy"
    with output.open("xb") as stream:
        np.save(stream, a, allow_pickle=False)
    return _describe(output, a, bounds, source_metadata(volume))


def source_metadata(volume: dict) -> dict:
    # The saved NPY has no container or trace headers. Restore them for *every* replay.
    metadata = {"volume": volume}
    keys = ["key", "data_layout", "units", "scale_factor", "add_offset"]
    if volume.get("data_layout") == "nt_nx":
        keys.extend(("sample_interval_s", "sample_interval_us"))
    for key in keys:
        if key in volume:
            metadata[key] = volume[key]
    return metadata


def validate_table(key, a, spec, names):
    if a.ndim == 1:
        a = a[:, None]
    require(a.shape[1] == len(spec["columns"]), "所需列依次为 " + "、".join(spec["columns"]))
    require(2 <= len(a) <= 250_000, "表格需要 2 至 250000 行")
    if key in {"gnss_vectors", "survey_geometry", "epicenters", "hypocenters", "l_curve"}:
        require(len(a) <= 30000, "单图最多 30000 个标记，请按区域或条件筛选")
    x = a[:, 0]
    if key in SIGNAL | {
        "dispersion",
        "gravity_profile",
        "mt_response",
        "tem_decay",
        "dc_sounding",
        "well_logs",
        "impedance",
        "displacement",
        "uncertainty",
        "convergence",
        "scaling",
        "travel_time",
    }:
        require(np.all(np.diff(x) > 0), "第一列物理坐标必须严格递增")
    if key in SIGNAL:
        require(len(a) >= 32, "信号分析至少需要 32 个样本")
        dt = (x[-1] - x[0]) / (len(x) - 1)
        require(np.allclose(np.diff(x), dt, rtol=1e-4, atol=dt * 1e-6), "傅里叶分析要求等时间间隔")
        require(np.ptp(a[:, 1]) > 0, "信号为常数，无法分析频谱或自相关")
    positive = {
        "mt_response": [0, 1],
        "tem_decay": [0, 1],
        "dc_sounding": [0, 1],
        "well_logs": [2, 3],
        "velocity_density": [0, 1],
        "impedance": [1, 2],
        "dispersion": [0, 1, 2],
        "uncertainty": [1, 2, 3],
        "convergence": [1, 2],
        "scaling": [0, 1],
        "performance": [0],
        "accuracy_cost": [0, 1],
        "l_curve": [0, 1, 2],
    }
    if key in positive:
        for i in positive[key]:
            require(np.all(a[:, i] > 0), spec["columns"][i] + " 需要正值")
    if key in ("velocity_density", "porosity_histogram"):
        require(((a[:, -1] >= 0) & (a[:, -1] <= 100)).all(), "孔隙度范围为 0 至 100%")
    if key == "displacement":
        require(np.all(a[:, 2] >= 0), "标准差不能小于零")
    if key == "uncertainty":
        require(np.all(np.diff(a[:, 1:], axis=1) >= 0), "分位数需满足 P05 ≤ P50 ≤ P95")
    if key == "survey_geometry":
        require(set(a[:, 2]) == {0.0, 1.0}, "布设图需要接收器 0 和震源 1 两类坐标")
    if key == "azimuth_rose":
        require(np.all((x >= 0) & (x <= 360)), "方位角需在 0° 至 360° 之间")
    if key in ("scaling", "convergence"):
        require(np.all((x % 1 == 0) & (x >= 0)), "数量或迭代次数必须是非负整数")
    if key == "performance":
        require(
            2 <= len(a) <= 8 and len(a) == len(names),
            "耗时表需 2 至 8 行，逐行指定方法名，首行为基准",
        )
    return a


def prepare(config: dict, spec: dict, arrays, sources):
    key = spec["id"]
    for a in arrays:
        validate_values(a)
    names = config.get("methods", [])
    if key == "multi_method_comparison":
        require(2 <= len(arrays) <= 4 and len(names) == len(arrays), "请为每个对比面板指定方法名")
    else:
        require(len(arrays) == (2 if key == "error_map" else 1), "输入数据集数量不正确")
    require(len(set(names)) == len(names), "不同方法需要不同的名称")
    if spec["layout"] == "table":
        require(not any("volume" in s for s in sources), "三维切片属于网格，不能作为表格列")
        require(
            not any(s.get("data_layout") == "nt_nx" for s in sources),
            "SEG-Y / SU 是时间 × 道的地震矩阵，表格图型请提供物理量列",
        )
        return (validate_table(key, arrays[0].astype(float), spec, names),)
    s = config["sampling"]
    require(s is not None and min(s["dx"], s["dy"]) > 0, "网格需要正的物理采样间距")
    require(all(a.ndim == 2 and min(a.shape) >= 2 for a in arrays), "网格至少需要两行两列")
    require(len({a.shape for a in arrays}) == 1, "所有输入必须为形状相同、物理范围一致的网格")
    if key == "fk_spectrum":
        require(
            min(arrays[0].shape) >= 4 and arrays[0].size <= 3_000_000,
            "F–K 分析要求两轴至少 4 个采样点，总数不超过 300 万",
        )
    if key in ("velocity_model", "resistivity_section") or config.get("field") == "velocity":
        require(all(a.min() > 0 for a in arrays), "速度和电阻率均需为正")
    for src in sources:
        if src.get("data_layout") == "line_trace":
            require(
                key == "seismic_time_slice" and s["order"] == "yx",
                "地震水平切片需要地震时间切片图型，顺序为测线 × 道",
            )
        if src.get("data_layout") == "nt_nx":
            require(
                config["vertical"] == "time" and s["order"] == "yx",
                "SEG-Y / SU 已整理为时间 × 道，仅适用于该顺序的时间域图件",
            )
        if dt := src.get("sample_interval_s"):
            require(math.isclose(s["dy"], dt, rel_tol=1e-5), f"时间采样与头段的 {dt:g} s 不一致")
    # Keep measured single-precision rasters in their native precision. Computations
    # (including metrics and residuals) continue to use float64.
    normalized = tuple(
        np.asarray(
            a.T if s["order"] == "xy" else a,
            dtype=(
                np.float32
                if a.dtype.kind == "f"
                and a.itemsize <= 4
                and key not in {"horizontal_gradient", "fk_spectrum", "wiggle"}
                else float
            ),
        )
        for a in arrays
    )
    ny, nx = normalized[0].shape
    if key == "wiggle":
        require(nx <= config["skip"] * 160, "波形图最多展示 160 道，请增加抽道间隔")
        require(ny * math.ceil(nx / config["skip"]) <= 800000, "展示样本过多，请增加抽道间隔")
    if spec["layout"] == "map":
        ratio = nx * s["dx"] / (ny * s["dy"])
        require(0.2 <= ratio <= 7, "地图长宽比例超出 1:5 至 7:1，建议先裁剪区域并核对采样")
    return normalized
