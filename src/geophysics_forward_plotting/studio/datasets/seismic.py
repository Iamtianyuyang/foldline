"""Read a plane of a caller-declared, line-major SEG-Y or SU trace gather."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import numpy as np

from geophysics_forward_plotting.core.exceptions import DataValidationError
from geophysics_forward_plotting.core.io import _segy_sample_interval_us

from . import sparse

# Formats with a native dtype in segyio. Unknown codes can otherwise fall
# back to IBM float and give plausible but wrong samples.
_SAMPLE_FORMATS = {1, 2, 3, 5, 6, 8, 9, 10, 11, 12, 16}
_HEADER_BATCH = 65_536


class _InvalidSeismic(ValueError):
    """A validation message suitable for display in the workbench."""


class AmbiguousEndian(_InvalidSeismic):
    """Both byte orders are consistent with the SU file length."""


def _byte_order(path: Path, endian: str | None, is_su: bool) -> str:
    if endian not in (None, "little", "big"):
        raise _InvalidSeismic("地震文件端序 endian 应为 little 或 big")
    size = path.stat().st_size
    header_size = 240 if is_su else 3600
    with path.open("rb") as source:
        header = source.read(header_size)
    if len(header) != header_size:
        raise _InvalidSeismic("SEG-Y/SU 文件头不完整")

    candidates = []
    for order in (endian,) if endian else ("big", "little"):
        if is_su:
            # No binary header. An SU record is a 240-byte header and ns IEEE
            # float32 samples. Do not guess from the magnitude of amplitudes.
            samples = int.from_bytes(header[114:116], order)
            if samples and size % (240 + 4 * samples) == 0:
                candidates.append(order)
        elif int.from_bytes(header[3224:3226], order) in _SAMPLE_FORMATS:
            candidates.append(order)
    if not candidates:
        raise _InvalidSeismic("请核对 SEG-Y/SU 端序、样本格式、每道样本数与文件长度")
    if len(candidates) > 1:
        raise AmbiguousEndian("SU 文件两种端序均满足道长，请指定 endian 为 little 或 big")
    order = candidates[0]
    if is_su:
        # segyio.su.open interprets this unsigned short as a signed count.
        if int.from_bytes(header[114:116], order) > 32767:
            raise _InvalidSeismic("当前 SU 读取器每道最多支持 32767 个样本")
    else:
        # segyio constructs the time vector on open, even in a header-only
        # probe. Bound the extended count before entering that allocation.
        samples = int.from_bytes(header[3220:3222], order)
        extended = int.from_bytes(header[3268:3272], order, signed=True)
        if (not samples or header[3500] >= 2) and extended > 1_000_000:
            raise _InvalidSeismic("SEG-Y 扩展头每道样本数超过 100 万")
    return order


@contextmanager
def _open(path: Path, endian: str | None):
    try:
        import segyio
    except ImportError as exc:
        raise _InvalidSeismic("读取 SEG-Y/SU 需要安装 segyio") from exc
    suffix = path.suffix.lower()
    if suffix not in (".sgy", ".segy", ".su"):
        raise _InvalidSeismic("仅支持 SEG-Y 和 SU 地震文件")
    is_su = suffix == ".su"
    opener = segyio.su.open if is_su else segyio.open
    try:
        order = _byte_order(path, endian, is_su)
        with opener(str(path), mode="r", strict=False, ignore_geometry=True, endian=order) as f:
            meta = {
                "trace_count": int(f.tracecount),
                "sample_count": len(f.samples),
                "endian": order,
            }
            if not meta["trace_count"] or not meta["sample_count"]:
                raise _InvalidSeismic("SEG-Y/SU 没有有效的道或样本")
            yield segyio, f, is_su, meta
    except _InvalidSeismic:
        raise
    except DataValidationError as exc:
        raise _InvalidSeismic("地震文件的二进制头或所选道头采样间隔不一致") from exc
    except (OSError, RuntimeError, ValueError, IndexError, OverflowError) as exc:
        raise _InvalidSeismic("地震文件读取失败，请核对端序、道长和文件完整性") from exc


def _header_batches(selection, ranges):
    if ranges is None:
        ranges = [(0, len(selection))]
    for begin, end in ranges:
        for start in range(begin, end, _HEADER_BATCH):
            yield selection[start : min(end, start + _HEADER_BATCH)]


def _check_headers(segyio, f, is_su: bool, selection: range, meta: dict, ranges=None) -> None:
    # A time slice covers every trace. Bound attribute arrays and the sort
    # used to verify dt, and check for disagreements across batch boundaries.
    counts = f.attributes(segyio.TraceField.TRACE_SAMPLE_COUNT)
    interval = None
    checked = 0
    for batch in _header_batches(selection, ranges):
        checked += len(batch)
        part = slice(batch.start, batch.stop, batch.step)
        ns = counts[part].astype(np.uint16, copy=False)
        # A fixed-length SEG-Y file may only declare ns in the binary header.
        invalid = ns != meta["sample_count"]
        if not is_su:
            invalid &= ns != 0
        if len(ns) != len(batch) or np.any(invalid):
            raise _InvalidSeismic("所选道头的每道样本数与文件道长不一致")
        dt = _segy_sample_interval_us(segyio, f, is_su=is_su, trace_selection=part)
        if dt:
            if interval and interval != dt:
                raise _InvalidSeismic("所选道头的采样间隔不一致")
            interval = dt
    if checked < len(selection) and is_su:
        # An absent header reads as ns=0. Only SEG-Y has a global fallback.
        raise _InvalidSeismic("所选 SU 道头缺少每道样本数")
    if not checked and not is_su:
        interval = int(f.bin[segyio.BinField.Interval]) & 0xFFFF
    if interval:
        meta.update(sample_interval_us=float(interval), sample_interval_s=float(interval) * 1e-6)


def _sparse_traces(path, segyio, f, is_su, meta, selection, sample):
    """Use allocation metadata only for planning. segyio still decodes all present values."""
    item = f.dtype.itemsize
    samples = meta["sample_count"]
    stride = 240 + samples * item
    base = 0 if is_su else 3600 + f.ext_headers * 3200
    if base + meta["trace_count"] * stride != path.stat().st_size:
        raise _InvalidSeismic("无法确认稀疏地震文件中的定长道偏移")
    start = base + selection.start * stride
    step = selection.step * stride
    headers = sparse.rows(path, start + 114, len(selection), step, 4)
    _check_headers(segyio, f, is_su, selection, meta, headers)
    if sample is not None:
        values = np.zeros(len(selection), dtype=f.dtype)
        offset = start + 240 + sample * item
        traces = f.trace
        for begin, end in sparse.rows(path, offset, len(selection), step, item):
            for i in range(begin, end):
                values[i] = traces[selection[i], sample]
        return values

    values = np.zeros((len(selection), samples), dtype=f.dtype)
    for begin, end in sparse.rows(path, start + 240, len(selection), step, samples * item):
        batch = selection[begin:end]
        values[begin:end] = f.trace.raw[batch.start : batch.stop : batch.step]
    return values


def probe_seismic(path: Path, endian: str | None = None) -> dict:
    """Inspect binary metadata and the first trace header without reading any amplitudes."""
    with _open(path, endian) as (segyio, f, is_su, meta):
        _check_headers(segyio, f, is_su, range(1), meta)
        return meta


def read_seismic(path: Path, options: dict, max_values: int) -> tuple[np.ndarray, dict]:
    """Preflight the same headers and byte order for both whole files and planes."""
    with _open(path, options.get("endian")) as (segyio, f, is_su, meta):
        if meta["trace_count"] * meta["sample_count"] > max_values:
            raise _InvalidSeismic(f"地震矩阵超过 {max_values} 个值，请改用三维切片")
        _check_headers(segyio, f, is_su, range(meta["trace_count"]), meta)
        traces = np.asarray(f.trace.raw[:])
        if traces.shape != (meta["trace_count"], meta["sample_count"]):
            raise _InvalidSeismic("实际矩阵形状与地震头段不一致")
        return traces.T, {**meta, "data_layout": "nt_nx"}


def read_seismic_slice(path: Path, options: dict, max_values: int) -> tuple[np.ndarray, dict]:
    """Read one fixed line, trace position or sample in [line, trace, time] order."""
    shape = options.get("shape")
    if not (
        isinstance(shape, (list, tuple))
        and len(shape) == 3
        and all(type(n) is int and n > 0 for n in shape)
    ):
        raise _InvalidSeismic("请按实际道序指定 shape 为 [线数, 每线道数, 每道样本数]")
    spec = options.get("slice")
    if not isinstance(spec, dict):
        raise _InvalidSeismic("请指定切片轴与索引")
    axis, index = spec.get("axis"), spec.get("index")
    if type(axis) is not int or axis not in (0, 1, 2):
        raise _InvalidSeismic("切片轴必须为 0、1 或 2")
    if type(index) is not int or not 0 <= index < shape[axis]:
        raise _InvalidSeismic(f"切片索引须在 0 到 {shape[axis] - 1} 之间")
    if spec.get("transpose", False) is not False:
        raise _InvalidSeismic("SEG-Y/SU 切片采用固定物理轴序，不支持转置")

    lines, per_line, samples = shape
    with _open(path, options.get("endian")) as (segyio, f, is_su, meta):
        if lines * per_line != meta["trace_count"] or samples != meta["sample_count"]:
            raise _InvalidSeismic(
                f"shape 与文件不符，实际 {meta['trace_count']} 道，每道 {meta['sample_count']} 样本"
            )
        if axis == 0:
            selected = range(index * per_line, (index + 1) * per_line)
        elif axis == 1:
            selected = range(index, meta["trace_count"], per_line)
        else:
            selected = range(meta["trace_count"])
        if len(selected) * (1 if axis == 2 else samples) > max_values:
            raise _InvalidSeismic(f"单张切片超过 {max_values} 个值，请选择其他轴")
        if sparse.is_sparse(path):
            data = _sparse_traces(
                path, segyio, f, is_su, meta, selected, index if axis == 2 else None
            )
        else:
            _check_headers(segyio, f, is_su, selected, meta)
            data = (
                f.depth_slice[index]
                if axis == 2
                else f.trace.raw[selected.start : selected.stop : selected.step]
            )
        values = data.reshape(lines, per_line) if axis == 2 else data.T
        layout = "line_trace" if axis == 2 else "nt_nx"
        return values, {**meta, "volume_shape": list(shape), "data_layout": layout}
