"""Sparse intervals must not drop partial, strided or seismic samples."""

from __future__ import annotations

import os
import struct
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

from geophysics_forward_plotting.studio.datasets import sparse
from geophysics_forward_plotting.studio.datasets.seismic import read_seismic_slice
from geophysics_forward_plotting.studio.datasets.volumes import read_plane


def test_byte_runs_exhaustive_intersections(monkeypatch):
    # Include single-byte islands, end fragments, and ranges falling entirely in gaps.
    offset, stride, count = 37, 7, 5
    for width in [1, 4, 7]:
        total = (count - 1) * stride + width
        for a in range(total):
            for b in range(a + 1, total + 1):
                spans = [(offset + a, offset + b)]
                monkeypatch.setattr(sparse, "_allocated", lambda *_, spans=spans: spans)
                args = (None, offset, count, stride, width)
                actual = set()
                for begin, end, left, right in sparse.parts(*args):
                    assert 0 <= begin < end <= count and 0 <= left < right <= width
                    actual.update(
                        i * stride + j for i in range(begin, end) for j in range(left, right)
                    )
                expected = {k for k in range(a, b) if k % stride < width}
                assert actual == expected
                rows = [i for first, last in sparse.rows(*args) for i in range(first, last)]
                assert rows == sorted({k // stride for k in expected})


def intervals(monkeypatch, spans):
    monkeypatch.setattr(sparse, "is_sparse", lambda _: True)

    def alloc(_, start, stop):
        for a, b in spans:
            if max(a, start) < min(b, stop):
                yield max(a, start), min(b, stop)

    monkeypatch.setattr(sparse, "_allocated", alloc)


@pytest.mark.parametrize("order", ["C", "F"])
@pytest.mark.parametrize("axis", [0, 1, 2])
def test_unaligned_big_endian_sparse_binary(tmp_path, monkeypatch, order, axis):
    p = tmp_path / "mixed.dat"
    shape = (6, 7, 8)
    buf = bytearray(3 + 2 * np.prod(shape))
    spans = [(0, 4), (5, 6), (7, 12), (20, 21), (32, 78), (129, 450), (619, len(buf))]
    for start, end in spans:
        buf[start:end] = bytes(i % 253 for i in range(start, end))
    p.write_bytes(buf)
    intervals(monkeypatch, spans)
    expected = np.frombuffer(buf, dtype=">u2", offset=3).reshape(shape, order=order)
    for index in range(shape[axis]):
        opts = dict(
            dtype="uint16",
            endianness="big",
            shape=shape,
            order=order,
            offset=3,
            slice=dict(axis=axis, index=index),
        )
        actual, _ = read_plane(p, opts)
        np.testing.assert_array_equal(actual, expected.take(index, axis=axis))


@pytest.mark.parametrize("fmt,dtype", [(3, ">i2"), (5, ">f4"), (6, ">f8"), (8, ">i1")])
def test_sparse_trace_headers_and_amplitude_are_independent(tmp_path, monkeypatch, fmt, dtype):
    pytest.importorskip("segyio")
    path = tmp_path / "sparse.sgy"
    shape = (3, 4, 8)
    stride = 240 + np.dtype(dtype).itemsize * shape[2]
    data = bytearray(3600 + 12 * stride)
    struct.pack_into(">5H", data, 3216, 2000, 2000, 8, 8, fmt)
    spans = [(0, 3600)]
    expected = np.zeros(shape, dtype=dtype)
    for n in [0, 3, 7, 9]:
        start = 3600 + n * stride + 114
        struct.pack_into(">HH", data, start, 8, 2000)
        spans.append((start, start + 4))
    for n in [1, 2, 7, 11]:
        arr = expected.reshape(12, 8)[n]
        arr[:] = np.arange(8) + n
        start = 3600 + n * stride + 240
        data[start : start + arr.nbytes] = arr.tobytes()
        spans.append((start, start + arr.nbytes))
    intervals(monkeypatch, sorted(spans))
    path.write_bytes(data)
    for axis in range(3):
        for index in range(shape[axis]):
            opts = dict(shape=shape, slice=dict(axis=axis, index=index))
            a, meta = read_seismic_slice(path, opts, 1000)
            ref = expected.take(index, axis=axis)
            np.testing.assert_array_equal(a, ref if axis == 2 else ref.T)
            assert meta["sample_interval_s"] == 0.002
    # A conflicting header must be rejected even when all its amplitude bytes are holes.
    struct.pack_into(">H", data, 3600 + 9 * stride + 116, 1000)
    path.write_bytes(data)
    with pytest.raises(ValueError, match="采样间隔"):
        read_seismic_slice(path, dict(shape=shape, slice=dict(axis=2, index=7)), 1000)


@pytest.mark.skipif(os.name != "nt", reason="Windows sparse allocation API")
def test_windows_ranges_paginate_and_preserve_endpoints(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    from scripts.verify.verify_volumes import enable_sparse

    path = tmp_path / "markers.bin"
    with path.open("xb+") as f:
        enable_sparse(f, path)
        for i in range(260):
            f.seek(i * 256 * 1024)
            f.write(b"x")
    size = path.stat().st_size
    spans = list(sparse._allocated(path, 0, size))
    assert len(spans) > 128
    assert spans[0][0] == 0 and spans[-1][1] == size
    assert all(a[1] <= b[0] for a, b in pairwise(spans))
    assert all(any(a <= i * 256 * 1024 < b for a, b in spans) for i in range(260))


def test_netcdf_sparse_records_include_padding(tmp_path, monkeypatch):
    nc = pytest.importorskip("scipy.io").netcdf_file
    path = tmp_path / "records.nc"
    shape = (5, 7, 11)
    ref = np.zeros(shape, dtype=np.float32)
    ref[0, 4, 0], ref[2, 5, 3], ref[4, 6, 10] = -4.25, 1.5, 2.75
    with nc(str(path), "w", version=2) as root:
        root.createDimension("i", None)
        root.createDimension("j", 7)
        root.createDimension("k", 11)
        root.createVariable("grid", "f", ("i", "j", "k"))[:] = ref
        root.createVariable("counter", "i", ("i",))[:] = np.arange(5)
    content = path.read_bytes()
    spans = []
    for value in (-4.25, 1.5, 2.75):
        pos = content.index(struct.pack(">f", value))
        spans.append((pos, pos + 4))
    intervals(monkeypatch, spans)
    for axis in range(3):
        for index in range(shape[axis]):
            opts = dict(key="grid", slice=dict(axis=axis, index=index))
            actual, _ = read_plane(path, opts)
            np.testing.assert_array_equal(actual, ref.take(index, axis=axis))
