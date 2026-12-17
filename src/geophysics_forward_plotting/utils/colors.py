"""颜色工具：对称 clim 计算、colormap 查询。"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray


def _absolute_limits(absolute: NDArray, percentile: float) -> tuple[float, float]:
    # The buffer belongs to us. Select the fallback maximum in the same pass
    # rather than relying on its contents after an in-place partition.
    clip, largest = np.percentile(absolute, [percentile, 100.0], overwrite_input=True)
    v = float(clip) or float(largest) or 1.0
    return (-v, v)


def symmetric_clim(data: NDArray, percentile: float = 99.0) -> tuple[float, float]:
    """根据百分位数计算对称色标范围 [-v, +v]。"""
    if percentile == 100.0:
        return _full_limits((data,), symmetric=True)
    absolute = np.absolute(data, dtype=float).ravel(order="K")
    return _absolute_limits(absolute, percentile)


def _sequential_limits(lo: float, hi: float) -> tuple[float, float]:
    if lo > hi:
        raise ValueError("Sequential clip percentile must be > 50")
    if lo == hi:
        pad = abs(lo) * 0.01 or 1.0
        return (lo - pad, hi + pad)
    return (lo, hi)


def _full_limits(arrays: Sequence[NDArray], symmetric: bool) -> tuple[float, float]:
    lo = min(float(a.min()) for a in arrays)
    hi = max(float(a.max()) for a in arrays)
    if symmetric:
        v = max(abs(lo), abs(hi)) or 1.0
        return (-v, v)
    return _sequential_limits(lo, hi)


def asymmetric_clim(data: NDArray, percentile: float = 99.0) -> tuple[float, float]:
    """非对称范围：用于速度模型等单调数据。"""
    if percentile == 100.0:
        return _full_limits((data,), symmetric=False)
    lo = float(np.percentile(data, 100.0 - percentile))
    hi = float(np.percentile(data, percentile))
    if lo == hi:
        return _full_limits((data,), symmetric=False)
    return _sequential_limits(lo, hi)


def shared_clim(
    arrays: Sequence[NDArray], *, symmetric: bool, clip_percentile: float = 99.0
) -> tuple[float, float]:
    """在所有对比面板的完整样本上求精确百分位，保持原始数据和坐标顺序不变。"""
    if clip_percentile == 100.0:
        return _full_limits(arrays, symmetric)
    # Concatenate the 2D views directly. Flattening each cropped/transposed
    # panel first would create another set of full-sized temporary arrays.
    work = np.concatenate(arrays, dtype=float).ravel(order="K")
    if symmetric:
        np.absolute(work, out=work)
        return _absolute_limits(work, clip_percentile)
    low, high = np.percentile(
        work, [100.0 - clip_percentile, clip_percentile], overwrite_input=True
    )
    if low == high:
        return _full_limits(arrays, symmetric=False)
    return _sequential_limits(float(low), float(high))


def pick_clim(
    data: NDArray,
    *,
    symmetric: bool,
    clip_percentile: float = 99.0,
) -> tuple[float, float]:
    if symmetric:
        return symmetric_clim(data, clip_percentile)
    return asymmetric_clim(data, clip_percentile)
