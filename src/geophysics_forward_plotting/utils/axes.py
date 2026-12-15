"""物理轴辅助工具：从采样参数生成坐标数组、推断轴标签。"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray


def make_axis(n: int, d: float, origin: float = 0.0) -> NDArray:
    """生成均匀采样轴坐标。"""
    return origin + np.arange(n, dtype=float) * d


def extent_from_task(
    *,
    nx: int,
    ny: int,
    dx: float,
    dy: float,
    x0: float = 0.0,
    y0: float = 0.0,
) -> tuple[float, float, float, float]:
    """Image boundaries, with pixel centres at the physical sample coordinates."""
    return (x0 - dx / 2, x0 + (nx - 0.5) * dx, y0 + (ny - 0.5) * dy, y0 - dy / 2)
