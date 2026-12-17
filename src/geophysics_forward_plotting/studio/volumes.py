"""Bounded reads of local arrays. Never materialize or scan a complete volume."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import sparse
from .containers import list_arrays, read_container_slice
from .tables import list_sheets

MAX_VALUES = 64_000_000
MAX_FILE_BYTES = 1024**3
CONTAINERS = {".npz", ".h5", ".hdf5", ".mat", ".nc", ".nc4"}
SEISMIC = {".sgy", ".segy", ".su"}
# A scattered plane can span tens of GiB. Release each view before opening the next.
_MAP_WINDOW = 64 * 1024**2


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _mapped_rows(path, offset, stride, target):
    """Copy bounded groups of rows. Offset and stride are measured in bytes."""
    outer, inner = target.shape
    rows = max(1, _MAP_WINDOW // stride)
    for start in range(0, outer, rows):
        count = min(rows, outer - start)
        length = (count - 1) * stride + inner * target.itemsize
        block = np.memmap(
            path, dtype="u1", mode="r", offset=offset + start * stride, shape=(length,)
        )
        target[start : start + count] = np.ndarray(
            (count, inner), dtype=target.dtype, buffer=block, strides=(stride, target.itemsize)
        )
        del block


@dataclass(frozen=True)
class ArrayFile:
    path: Path
    shape: tuple[int, ...]
    dtype: np.dtype
    order: str
    offset: int

    def __post_init__(self):
        require(
            1 <= len(self.shape) <= 3 and all(type(n) is int and n > 0 for n in self.shape),
            "需要一至三个正整数维度",
        )
        require(self.dtype.kind in "iuf" and self.dtype.itemsize <= 8, "仅支持最大 64 位实数")
        require(type(self.offset) is int and self.offset >= 0, "偏移字节应为非负整数")
        require(
            self.offset + self.dtype.itemsize * math.prod(self.shape) == self.path.stat().st_size,
            f"{self.path.suffix[1:].upper()} 字节数与声明的数组形状、类型及偏移不符",
        )

    def matrix(self):
        require(len(self.shape) <= 2, "请为三维数据体选择切片轴和索引")
        require(math.prod(self.shape) <= MAX_VALUES, "单份数组最多 6400 万个值")
        return np.memmap(
            self.path,
            dtype=self.dtype,
            mode="r",
            offset=self.offset,
            shape=self.shape,
            order=self.order,
        )

    def plane(self, axis, index):
        require(len(self.shape) == 3, "切片仅适用于三维数组")
        require(index < self.shape[axis], f"切片索引须在 0 到 {self.shape[axis] - 1} 之间")
        # Work in outer-to-inner file order, then recover the logical axis order.
        dims = self.shape
        if self.order == "F":
            dims, axis = dims[::-1], 2 - axis
        shape = dims[:axis] + dims[axis + 1 :]
        require(math.prod(shape) <= MAX_VALUES, "单张切片最多 6400 万个值，请选择其他轴")
        outer, inner = math.prod(dims[:axis]), math.prod(dims[axis + 1 :])
        width = inner * self.dtype.itemsize
        offset, stride = self.offset + index * width, dims[axis] * width
        if sparse.is_sparse(self.path):
            plane = np.zeros((outer, inner), dtype=self.dtype)
            raw = plane.view("u1")
            for begin, end, left, right in sparse.parts(self.path, offset, outer, stride, width):
                _mapped_rows(
                    self.path, offset + begin * stride + left, stride, raw[begin:end, left:right]
                )
        else:
            plane = np.empty((outer, inner), dtype=self.dtype)
            _mapped_rows(self.path, offset, stride, plane)
        result = plane.reshape(shape)
        return result.T if self.order == "F" else result


def array_file(path: Path, options: dict) -> ArrayFile:
    if path.suffix.lower() == ".npy":
        # Read the header only. Do not allocate or map an unverified, user-declared shape.
        with path.open("rb") as stream:
            try:
                fmt = np.lib.format
                version = fmt.read_magic(stream)
                width = 2 if version == (1, 0) else 4
                length = int.from_bytes(stream.read(width), "little")
                require(0 < length <= 10000, "NPY 文件头长度异常")
                stream.seek(-width, 1)
                if version == (1, 0):
                    shape, fortran, dtype = fmt.read_array_header_1_0(stream)
                elif version in ((2, 0), (3, 0)):
                    # For the plain numeric dtypes accepted here the header is ASCII.
                    shape, fortran, dtype = fmt.read_array_header_2_0(stream)
                else:
                    raise ValueError
            except (OSError, ValueError, OverflowError, EOFError, TypeError, SyntaxError) as exc:
                raise ValueError("无法安全读取 NPY，请检查文件头、类型和完整性") from exc
            return ArrayFile(path, shape, dtype, "F" if fortran else "C", stream.tell())
    require(path.suffix.lower() in {".bin", ".dat"}, "请提供 NPY、BIN 或二进制 DAT")
    require(
        options.get("dtype") in ("float32", "float64", "int16", "int32", "uint16", "uint8")
        and isinstance(options.get("shape"), (list, tuple))
        and options.get("endianness") in ("little", "big")
        and options.get("order") in ("C", "F"),
        "BIN / 二进制 DAT 需要明确的 shape、dtype、endianness 和 order",
    )
    dtype = np.dtype(options["dtype"]).newbyteorder(
        "<" if options["endianness"] == "little" else ">"
    )
    return ArrayFile(
        path, tuple(options["shape"]), dtype, options["order"], options.get("offset", 0)
    )


def probe(path: Path) -> dict:
    """Report available selectors without computing statistics or hashing the volume."""
    suffix = path.suffix.lower()
    size = path.stat().st_size
    require(size > 0, "不能导入空文件")
    if suffix in CONTAINERS:
        choices = list_arrays(path, MAX_VALUES, allow_volume=True)
    elif suffix == ".npy":
        source = array_file(path, {})
        choices = [dict(shape=list(source.shape), dtype=str(source.dtype), order=source.order)]
    elif suffix in SEISMIC:
        from .seismic import AmbiguousEndian, probe_seismic

        try:
            return dict(choices=[], **probe_seismic(path))
        except AmbiguousEndian as exc:
            # Some SU record lengths are plausible in both byte orders. Preserve
            # a manual choice and recheck it before reading any samples.
            return dict(choices=[], notice=str(exc))
    elif suffix == ".xlsx":
        require(size <= MAX_FILE_BYTES, "工作簿上限 1 GiB")
        choices = [dict(key=name) for name in list_sheets(path)]
    else:
        require(suffix in {".bin", ".dat", ".csv", ".tsv", ".txt", ".xyz"}, "不支持该文件格式")
        choices = []
    return dict(choices=choices)


def read_plane(path: Path, options: dict) -> tuple[np.ndarray, dict]:
    spec = options.get("slice")
    require(isinstance(spec, dict), "需要切片轴和索引")
    axis, index, transpose = spec.get("axis"), spec.get("index"), spec.get("transpose", False)
    require(type(axis) is int and axis in (0, 1, 2), "切片轴应为 0、1 或 2")
    require(type(index) is int and index >= 0, "切片索引应为非负整数")
    require(type(transpose) is bool, "切片转置需为布尔值")
    stat = path.stat()
    suffix = path.suffix.lower()
    if suffix in SEISMIC:
        from .seismic import read_seismic_slice

        require(not transpose, "地震道文件按固定顺序提取，不支持转置")
        values, metadata = read_seismic_slice(path, options, MAX_VALUES)
    elif suffix in CONTAINERS - {".npz"}:
        values, metadata = read_container_slice(path, options, MAX_VALUES)
    else:
        source = array_file(path, options)
        values = source.plane(axis, index)
        metadata = dict(volume_shape=list(source.shape), order=source.order)
    current = path.stat()
    require(
        (stat.st_size, stat.st_mtime_ns, stat.st_ino, stat.st_dev)
        == (current.st_size, current.st_mtime_ns, current.st_ino, current.st_dev),
        "读取中原文件已改变，请重新选择",
    )
    shape = metadata.pop("volume_shape")
    axes = [i for i in range(3) if i != axis]
    if transpose:
        values = values.T
    if transpose or (suffix in SEISMIC and axis != 2):
        axes.reverse()
    require(tuple(shape[i] for i in axes) == values.shape, "切片方向与实际形状不一致")
    volume = dict(
        shape=shape,
        axis=axis,
        index=index,
        display_axes=axes,
        size=stat.st_size,
        options=options,
        **metadata,
    )
    return values, volume
