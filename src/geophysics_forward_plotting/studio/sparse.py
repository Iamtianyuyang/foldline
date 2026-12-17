"""Bound Windows sparse-file reads to ranges that can contain nonzero bytes."""

from __future__ import annotations

import os
import stat
from pathlib import Path


def is_sparse(path: Path) -> bool:
    return os.name == "nt" and bool(
        path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_SPARSE_FILE
    )


def _allocated(path: Path, start: int, stop: int):
    """Yield ordered half-open intervals. NTFS can round either query boundary."""
    import ctypes
    import msvcrt
    from ctypes import wintypes as w

    # FSCTL_QUERY_ALLOCATED_RANGES with a page of FILE_ALLOCATED_RANGE_BUFFER pairs.
    control = ctypes.WinDLL("kernel32", use_last_error=True).DeviceIoControl
    control.argtypes = (
        w.HANDLE,
        w.DWORD,
        w.LPVOID,
        w.DWORD,
        w.LPVOID,
        w.DWORD,
        ctypes.POINTER(w.DWORD),
        w.LPVOID,
    )
    control.restype = w.BOOL
    pair = ctypes.c_int64 * 2
    page = (pair * 128)()
    count = w.DWORD()
    with path.open("rb", buffering=0) as stream:
        handle = msvcrt.get_osfhandle(stream.fileno())
        while start < stop:
            query = pair(start, stop - start)
            ok = control(
                handle,
                0x000940CF,
                query,
                ctypes.sizeof(query),
                page,
                ctypes.sizeof(page),
                ctypes.byref(count),
                None,
            )
            if not ok and ctypes.get_last_error() != 234:  # ERROR_MORE_DATA
                raise ValueError("无法核实稀疏文件的分配区间，请使用支持区间查询的本地卷")
            if count.value % ctypes.sizeof(pair) or count.value > ctypes.sizeof(page):
                raise ValueError("稀疏文件分配区间无效")
            previous = start
            for i in range(count.value // ctypes.sizeof(pair)):
                offset, length = page[i]
                if offset < 0 or length <= 0:
                    raise ValueError("稀疏文件分配区间无效")
                left, right = max(start, offset), min(offset + length, stop)
                if left < right:
                    yield left, right
                    start = right
            if ok:
                break
            if start <= previous:
                raise ValueError("稀疏文件分配区间不完整")


def parts(path, offset, count, stride, width):
    """Intersect strided byte rows with allocated intervals, preserving partial samples.

    Yields first row, exclusive last row, first byte and exclusive last byte within
    each row. Adjacent complete rows stay together for vectorized reads.
    """
    stop = offset + (count - 1) * stride + width
    for start, end in _allocated(path, offset, stop):
        left, right = start - offset, end - offset
        first = (left - width) // stride + 1
        last = (right - 1) // stride + 1
        if first >= last:
            continue
        if left > first * stride:
            yield first, first + 1, left - first * stride, min(width, right - first * stride)
            first += 1
        if first >= last:
            continue
        tail = right - (last - 1) * stride
        full = last if tail >= width else last - 1
        if first < full:
            yield first, full, 0, width
        if full < last:
            yield full, last, 0, tail


def rows(path, offset, count, stride, width):
    """Combine fragments for decoders that must read a complete header or sample."""
    pending = None
    for start, stop, _, _ in parts(path, offset, count, stride, width):
        if pending and start <= pending[1]:
            pending = pending[0], max(stop, pending[1])
        else:
            if pending:
                yield pending
            pending = start, stop
    if pending:
        yield pending
