"""Read numeric variables from scientific files without expanding whole containers.

Keys and slice axes refer to the producer's logical array. Physical orientation,
sampling and plot-specific validation belong to the workbench data layer.
"""

from __future__ import annotations

import io
import math
import struct
import zipfile
import zlib
from collections.abc import Callable, Iterator
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import sparse

_MAX_MEMBERS = 2048
_MAX_HEADER = 10_000
_MAX_CHUNK = 128 << 20
_MAX_FILE = 1 << 30
_MAX_VALUES = 64_000_000
_MAX_ATTR_BYTES = 1024
_MAX_MISSING_CODES = 64
_NC_ATTRIBUTES = ("_FillValue", "missing_value", "_Unsigned", "units", "scale_factor", "add_offset")


class _Invalid(ValueError):
    """Errors suitable for display without disclosing local paths."""


class _HeaderStream(io.BufferedReader):
    """Bound the ZIP central directory and classic NetCDF header before parsing."""

    remaining = 8 << 20

    def read(self, size=-1):
        if self.remaining is None:
            return super().read(size)
        # ZipFile reads the end-of-directory marker using read() at EOF.
        if size == -1:
            size = self.remaining + 1
        _check(0 <= size <= self.remaining + 1, "容器目录或变量头过大")
        data = super().read(size)
        self.remaining -= len(data)
        _check(self.remaining >= 0, "容器目录或变量头过大")
        return data


def _check(condition, message):
    if not condition:
        raise _Invalid(message)


@dataclass
class _Variable:
    shape: tuple[int, ...]
    dtype: np.dtype
    load: Callable[[tuple], tuple[np.ndarray, dict]]


def _numeric(dtype):
    return dtype.kind in "iuf" and dtype.itemsize <= 8 and not dtype.metadata


def _npz_members(archive):
    # Read only the NPY header, including for compressed members. Limit the
    # header length *before* passing the length-prefixed bytes to NumPy.
    _check(len(archive.filelist) <= _MAX_MEMBERS, "NPZ 文件中的条目过多")
    for member in archive.filelist:
        if member.is_dir():
            continue
        _check(member.filename.endswith(".npy"), "NPZ 仅接受 NPY 数组条目")
        _check(
            not member.flag_bits & 1
            and member.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
            "不支持加密或特殊压缩的 NPZ 文件",
        )
        with archive.open(member) as stream:
            version = np.lib.format.read_magic(stream)
            _check(version in ((1, 0), (2, 0), (3, 0)), "不支持该 NPY 版本")
            width = 2 if version == (1, 0) else 4
            prefix = stream.read(width)
            length = int.from_bytes(prefix, "little")
            _check(0 < length <= _MAX_HEADER, "NPZ 数组头长度异常")
            header = io.BytesIO(prefix + stream.read(length))
            parser = (
                np.lib.format.read_array_header_1_0
                if width == 2
                else np.lib.format.read_array_header_2_0
            )
            shape, _, dtype = parser(header)
            if _numeric(dtype):
                _check(
                    stream.tell() + math.prod(shape) * dtype.itemsize == member.file_size,
                    "NPZ 数组形状与实际字节数不符",
                )

        def load(_, entry=member):
            with archive.open(entry) as stream:
                return np.lib.format.read_array(stream, allow_pickle=False), {}

        yield member.filename[:-4], _Variable(shape, dtype, load)


def _mat_v4(stream, size):
    """Level 4 stores a fixed header, a NUL-terminated name and column-major data."""
    stream.seek(0)
    # Valid little-endian MOPT values are 0..52, big-endian ones 1000..1052.
    order = "<" if int.from_bytes(stream.read(4), "little") <= 52 else ">"
    stream.seek(0)
    types = ("f8", "f4", "i4", "i2", "u2", "u1")
    visited = 0
    while stream.tell() < size:
        visited += 1
        _check(visited <= _MAX_MEMBERS, "MAT 文件中的条目过多")
        code, rows, cols, imag, length = struct.unpack(order + "5i", stream.read(20))
        machine, kind = divmod(code, 1000)
        precision, matrix = divmod(kind, 10)
        _check(
            machine == int(order == ">")
            and precision < len(types)
            and matrix in (0, 1, 2)
            and rows >= 0
            and cols >= 0
            and imag in (0, 1)
            and 1 <= length <= 1024,
            "无效的 MAT v4 矩阵头",
        )
        name = stream.read(length)
        _check(name.endswith(b"\0"), "无效的 MAT v4 变量名")
        dtype = np.dtype(order + types[precision])
        offset = stream.tell()
        count = rows * cols
        end = offset + count * dtype.itemsize * (1 + imag)
        _check(end <= size, "MAT v4 矩阵内容不完整")
        stream.seek(end)
        if matrix or imag:
            continue

        def load(_, start=offset, shape=(rows, cols), dt=dtype):
            stream.seek(start)
            return np.fromfile(stream, dtype=dt, count=math.prod(shape)).reshape(
                shape, order="F"
            ), {}

        yield name[:-1].decode("latin1"), _Variable((rows, cols), dtype, load)


def _mat_tag(data, offset, order):
    # Level 5 small elements pack type and size into a single uint32.
    tag, size = struct.unpack_from(order + "II", data, offset)
    if tag >> 16:
        size = tag >> 16
        _check(size <= 4, "MAT 小数据元素长度异常")
        return tag & 65535, size, offset + 4, offset + 8
    return tag, size, offset + 8, offset + 8 + ((size + 7) & ~7)


def _mat_members(stream, size):
    """Bound MAT v5/v7 inflation and exclude complex, cell and struct payloads.

    whosmat alone reports the same class for real and complex matrices. Parse
    the numeric element tags first, then inflate only the selected variable.
    """
    header = stream.read(128)
    if header[126:] not in (b"IM", b"MI"):
        yield from _mat_v4(stream, size)
        return
    order = "<" if header[126:] == b"IM" else ">"
    types = {
        1: "i1",
        2: "u1",
        3: "i2",
        4: "u2",
        5: "i4",
        6: "u4",
        7: "f4",
        9: "f8",
        12: "i8",
        13: "u8",
    }
    visited = 0
    while stream.tell() < size:
        visited += 1
        _check(visited <= _MAX_MEMBERS, "MAT 文件中的条目过多")
        start = stream.tell()
        tag, length = struct.unpack(order + "II", stream.read(8))
        end = start + 8 + length
        _check(tag in (14, 15) and length > 0 and end <= size, "无效的 MAT 数据元素")
        compressed = tag == 15
        if compressed:
            prefix = zlib.decompressobj().decompress(stream.read(min(length, 65536)), 4096)
        else:
            stream.seek(start)
            prefix = stream.read(min(length + 8, 4096))
        stream.seek(end)
        tag, length = struct.unpack_from(order + "II", prefix)
        _check(tag == 14, "MAT 压缩内容不是矩阵")
        flags_type, n, p, pos = _mat_tag(prefix, 8, order)
        _check(flags_type == 6 and n == 8, "无效的 MAT 变量标志")
        flags = struct.unpack_from(order + "I", prefix, p)[0]
        if not 6 <= flags & 255 <= 15 or flags & 0xA00:  # Complex or logical.
            continue
        tag, n, p, pos = _mat_tag(prefix, pos, order)
        _check(tag == 5 and n % 4 == 0, "无效的 MAT 维度")
        if n != 8:
            continue
        shape = struct.unpack_from(order + "ii", prefix, p)
        tag, n, p, pos = _mat_tag(prefix, pos, order)
        _check(tag == 1 and 0 < n <= 1024, "无效的 MAT 变量名")
        key = prefix[p : p + n].decode("latin1")
        tag, n, p, pos = _mat_tag(prefix, pos, order)
        _check(tag in types, "不支持该 MAT 数值类型")
        dtype = np.dtype(order + types[tag])
        _check(pos == length + 8 and n == math.prod(shape) * dtype.itemsize, "MAT 矩阵长度异常")

        def load(
            _,
            start=start,
            end=end,
            compressed=compressed,
            offset=p,
            total=pos,
            dt=dtype,
            shape=shape,
        ):
            if not compressed:
                stream.seek(start + offset)
                values = np.fromfile(stream, dtype=dt, count=math.prod(shape))
            else:
                # Inflation is limited to the already validated numeric record.
                stream.seek(start + 8)
                decoder = zlib.decompressobj()
                data = bytearray(total)
                written = 0
                while decoder.unconsumed_tail or stream.tell() < end:
                    part = decoder.unconsumed_tail or stream.read(min(1 << 20, end - stream.tell()))
                    _check(part, "MAT 压缩数据不完整")
                    chunk = decoder.decompress(part, min(1 << 20, total + 1 - written))
                    _check(written + len(chunk) <= total, "MAT 压缩数据超过声明大小")
                    data[written : written + len(chunk)] = chunk
                    written += len(chunk)
                    _check(not decoder.unused_data, "MAT 压缩数据长度异常")
                _check(
                    decoder.eof and written == total,
                    "MAT 压缩数据长度异常",
                )
                values = np.frombuffer(data, dtype=dt, count=math.prod(shape), offset=offset)
            return values.reshape(shape, order="F"), {}

        yield key, _Variable(shape, dtype, load)


def _text(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _decode_nc(data, attrs):
    # Fill codes are defined in packed space. Reject holes before converting
    # signed storage or applying the CF linear transform.
    if "_FillValue" in attrs:
        fill = attrs["_FillValue"]
    elif data.dtype.kind == "f":
        fill = 9.969209968386869e36
    elif data.dtype.kind == "i":
        fill = np.iinfo(data.dtype).min + (2 if data.itemsize == 8 else 1)
    else:
        fill = np.iinfo(data.dtype).max - int(data.itemsize == 8)
    for codes in (fill, attrs.get("missing_value", [])):
        codes = np.asarray(codes)
        _check(codes.size <= _MAX_MISSING_CODES and _numeric(codes.dtype), "NetCDF 缺测值标记异常")
        for code in codes.flat:
            missing = np.isnan(data).any() if np.isnan(code) else np.any(data == code)
            _check(not missing, "NetCDF 数据含填充值或缺测点，请先处理缺测点")
    if _text(attrs.get("_Unsigned", "")).lower() == "true" and data.dtype.kind == "i":
        data = data.view(data.dtype.str.replace("i", "u"))

    def scalar(name, default):
        value = np.asarray(attrs.get(name, default))
        _check(
            value.size == 1 and _numeric(value.dtype) and np.isfinite(value).all(),
            "NetCDF 缩放参数必须是有限实数",
        )
        return float(value.item())

    meta = {}
    if "units" in attrs:
        meta["units"] = _text(attrs["units"])[:100]
    if "scale_factor" in attrs or "add_offset" in attrs:
        scale, offset = scalar("scale_factor", 1), scalar("add_offset", 0)
        data = data.astype("f8", copy=False)
        data *= scale
        data += offset
        meta.update(scale_factor=scale, add_offset=offset)
    return data, meta


def _nc_copy(path, nc, view):
    # Classic NetCDF can interleave record variables. Use the actual view
    # strides, including record padding, to locate the requested samples.
    if not sparse.is_sparse(path):
        return view.copy()
    backing = getattr(nc, "_mm_buf", None)
    _check(
        backing is not None and np.shares_memory(view, backing) and view.ndim in (1, 2),
        "无法确认稀疏 NetCDF 变量的存储区间",
    )
    grid = view if view.ndim == 2 else view[None, :]
    nr, ncells = grid.shape
    step, pitch = grid.strides
    width = (ncells - 1) * pitch + view.itemsize
    if nr == 1:
        step = width
    start = view.ctypes.data - backing.ctypes.data
    _check(
        start >= 0
        and pitch >= view.itemsize
        and step >= width
        and start + (nr - 1) * step + width <= backing.nbytes,
        "无法核对稀疏 NetCDF 的变量跨度",
    )
    out = np.zeros(grid.shape, dtype=view.dtype)
    for first, last, left, right in sparse.parts(path, start, nr, step, width):
        a = (left - view.itemsize) // pitch + 1
        b = (right - 1) // pitch + 1
        if a < b:
            out[first:last, a:b] = grid[first:last, a:b]
    return out.reshape(view.shape)


def _nc_members(path, nc):
    for key, variable in nc.variables.items():

        def load(region, key=key):
            # Release the mmap on close. Copy only the requested view.
            values = _nc_copy(path, nc, nc.variables[key].data[region])
            return _decode_nc(values, nc.variables[key]._attributes)

        yield key, _Variable(variable.data.shape, variable.data.dtype, load)


def _h5_attr(attrs, name):
    """Inspect the attribute dataspace and type before allocating its value."""
    import h5py

    error = f"HDF5 属性 {name} 的类型、项数或长度不符合要求"
    max_items = _MAX_MISSING_CODES if name == "missing_value" else 1
    with closing(attrs.get_id(name)) as attr:
        shape = attr.shape
        _check(shape is not None and 0 < math.prod(shape) <= max_items, error)
        _check(attr.get_storage_size() <= _MAX_ATTR_BYTES, error)
        dtype = attr.dtype
        if name in ("MATLAB_class", "NAME", "units", "_Unsigned"):
            _check(h5py.check_string_dtype(dtype) is not None, error)
            # For a variable-length string the storage size counts a descriptor.
            # Request a fixed-size destination, leaving room to detect truncation
            # even when the HDF5 conversion adds a terminating NUL.
            target = dtype if dtype.kind == "S" else np.dtype(f"S{_MAX_ATTR_BYTES + 2}")
            _check(dtype.itemsize <= _MAX_ATTR_BYTES, error)
            out = np.empty(shape, dtype=target)
            attr.read(out)
            _check(len(out.item()) <= _MAX_ATTR_BYTES, error)
            return _text(out.item())
        _check(_numeric(dtype), error)
        out = np.empty(shape, dtype=dtype)
        attr.read(out)
        return out


def _h5_members(root, *, matlab, netcdf):
    import h5py

    visited = 0

    def walk(group, ancestors):
        nonlocal visited
        _check(group.id not in ancestors and len(ancestors) < 32, "HDF5 分组过深或存在循环引用")
        _check(len(group) <= _MAX_MEMBERS - visited, "HDF5 对象过多")
        for name in group:
            visited += 1
            _check(visited <= _MAX_MEMBERS, "HDF5 对象过多")
            _check(
                isinstance(group.get(name, getlink=True), h5py.HardLink), "不支持 HDF5 外链或软链接"
            )
            if matlab and name in ("#refs#", "#subsystem#"):
                continue
            node = group[name]
            if isinstance(node, h5py.Group):
                if not matlab or "MATLAB_class" not in node.attrs:
                    yield from walk(node, ancestors | {group.id})
                continue
            if not isinstance(node, h5py.Dataset) or node.shape is None:
                continue
            _check(not node.is_virtual and not node.external, "不支持 HDF5 虚拟或外部数据集")
            if node.chunks:
                _check(
                    math.prod(node.chunks) * node.dtype.itemsize <= _MAX_CHUNK,
                    "HDF5 单个数据块解压后过大，请重新分块",
                )
                props = node.id.get_create_plist()
                _check(
                    all(
                        props.get_filter(i)[0] in (1, 2, 3, 4, 5, 6, 32000)
                        for i in range(props.get_nfilters())
                    ),
                    "不支持第三方 HDF5 压缩过滤器",
                )
            if matlab and (
                "MATLAB_empty" in node.attrs
                or "MATLAB_class" not in node.attrs
                or _h5_attr(node.attrs, "MATLAB_class")
                not in {
                    "double",
                    "single",
                    "int8",
                    "int16",
                    "int32",
                    "int64",
                    "uint8",
                    "uint16",
                    "uint32",
                    "uint64",
                }
            ):
                continue
            if (
                netcdf
                and "NAME" in node.attrs
                and _h5_attr(node.attrs, "NAME").startswith(
                    "This is a netCDF dimension but not a netCDF variable"
                )
            ):
                continue

            def load(region, ds=node):
                # MATLAB v7.3 stores dimensions in reverse order. Reverse
                # both the selection and the remaining axes exactly once.
                if matlab:
                    return ds[region[::-1]].T, {}
                if netcdf:
                    attrs = {k: _h5_attr(ds.attrs, k) for k in _NC_ATTRIBUTES if k in ds.attrs}
                    return _decode_nc(ds[region], attrs)
                return ds[region], {}

            shape = node.shape[::-1] if matlab else node.shape
            yield node.name[1:], _Variable(shape, node.dtype, load)

    yield from walk(root, set())


def _members(path, stack, size):
    suffix = path.suffix.lower()
    if suffix == ".npz":
        _check(size <= _MAX_FILE, "NPZ 文件不能超过 1 GiB")
        stream = stack.enter_context(_HeaderStream(io.FileIO(path, "r")))
        archive = stack.enter_context(zipfile.ZipFile(stream))
        stream.remaining = None
        return _npz_members(archive), False
    _check(suffix in (".mat", ".h5", ".hdf5", ".nc", ".nc4"), "不支持该容器格式")
    import h5py

    netcdf = suffix in (".nc", ".nc4")
    if h5py.is_hdf5(path):
        root = stack.enter_context(h5py.File(path, "r"))
        return _h5_members(root, matlab=suffix == ".mat", netcdf=netcdf), True
    if suffix == ".mat":
        _check(size <= _MAX_FILE, "旧版 MAT 文件不能超过 1 GiB，请转为 v7.3")
        return _mat_members(stack.enter_context(path.open("rb")), size), False
    _check(netcdf, "无效的 HDF5 文件")
    from scipy.io import netcdf_file

    stream = stack.enter_context(_HeaderStream(io.FileIO(path, "r")))
    _check(stream.read(4) in (b"CDF\x01", b"CDF\x02"), "仅支持 NetCDF 3 经典、64 位偏移及 NetCDF 4")
    stream.seek(0)
    nc = stack.enter_context(netcdf_file(stream, mode="r", mmap=True, maskandscale=False))
    return _nc_members(path, nc), True


@contextmanager
def _catalog(path, max_values, *, allow_volume=False, only_volume=False) -> Iterator[dict]:
    try:
        with ExitStack() as stack:
            size = path.stat().st_size
            _check(
                size > 0 and (allow_volume or size <= _MAX_FILE),
                "容器为空或超过 1 GiB，大文件请使用三维切片",
            )
            members, sliceable = _members(path, stack, size)
            arrays, seen = {}, set()
            exceeded = False
            for key, variable in members:
                _check(len(seen) < _MAX_MEMBERS, "容器中的变量过多")
                _check(
                    key
                    and len(key) <= 512
                    and key.isprintable()
                    and all(p not in ("", ".", "..") for p in key.split("/")),
                    "无效的变量名",
                )
                _check(key not in seen, "容器中存在重名变量")
                seen.add(key)
                shape = variable.shape
                if not _numeric(variable.dtype) or not all(n > 0 for n in shape):
                    continue
                if len(shape) == 3 and sliceable and allow_volume:
                    arrays[key] = variable
                elif not only_volume and size <= _MAX_FILE and len(shape) in (1, 2):
                    if math.prod(shape) > max_values:
                        exceeded = True
                        continue
                    arrays[key] = variable
            if not arrays:
                _check(size <= _MAX_FILE, "超过 1 GiB 的容器只能读取三维切片，未找到可用数据体")
                _check(not exceeded, f"数组超过 {max_values} 个值")
                ranks = "三维" if only_volume else "一维或二维"
                if allow_volume and sliceable and not only_volume:
                    ranks = "一至三维"
                raise _Invalid(f"没有可导入的{ranks}实数数组，仅支持非空、最大 64 位的数值")
            yield arrays
    except _Invalid:
        raise
    except ImportError as exc:
        raise _Invalid("读取该容器需要安装工作台的科学数据依赖") from exc
    except Exception as exc:
        raise _Invalid("无法安全读取容器，请检查文件格式、压缩方式和数据完整性") from exc


def _select(arrays, key):
    if key is None and len(arrays) == 1:
        return next(iter(arrays.items()))
    if isinstance(key, str):
        key = key.removeprefix("/")
        if key in arrays:
            return key, arrays[key]
    choices = "、".join(
        f"{name} ({' × '.join(map(str, item.shape))})" for name, item in list(arrays.items())[:8]
    )
    raise _Invalid(f"请用 key 指定可用变量，候选有 {choices[:360]}")


def list_arrays(path: Path, max_values: int = _MAX_VALUES, *, allow_volume=False) -> list[dict]:
    """List eligible numeric keys and their logical dimensions without reading arrays."""
    with _catalog(path, max_values, allow_volume=allow_volume) as arrays:
        return [{"key": k, "shape": list(v.shape)} for k, v in arrays.items()]


def read_container(path: Path, options: dict, max_values: int) -> tuple[np.ndarray, dict]:
    """Select a 1-D or 2-D numeric array, requiring a key when ambiguous."""
    with _catalog(path, max_values) as arrays:
        key, variable = _select(arrays, options.get("key"))
        values, metadata = variable.load((slice(None),) * len(variable.shape))
        _check(values.shape == variable.shape and _numeric(values.dtype), "数组形状或类型异常")
        return values, {"key": key, **metadata}


def read_container_slice(path: Path, options: dict, max_values: int) -> tuple[np.ndarray, dict]:
    """Read one plane, preserving the order of the two remaining logical axes."""
    spec = options.get("slice")
    _check(isinstance(spec, dict), "三维数据需要指定切片轴和索引")
    axis, index = spec.get("axis"), spec.get("index")
    _check(type(axis) is int and axis in (0, 1, 2), "切片轴必须为 0、1 或 2")
    with _catalog(path, max_values, allow_volume=True, only_volume=True) as arrays:
        key, variable = _select(arrays, options.get("key"))
        shape = variable.shape
        _check(
            type(index) is int and 0 <= index < shape[axis],
            f"切片索引须在 0 到 {shape[axis] - 1} 之间",
        )
        plane = shape[:axis] + shape[axis + 1 :]
        _check(math.prod(plane) <= max_values, f"单张切片超过 {max_values} 个值，请选择其他轴")
        values, metadata = variable.load(
            tuple(index if n == axis else slice(None) for n in range(3))
        )
        _check(values.shape == plane and _numeric(values.dtype), "切片形状或类型异常")
        return values, {"key": key, "volume_shape": list(shape), **metadata}
