"""Plane extraction on real unstructured SEG-Y and SU records."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np
import pytest

from geophysics_forward_plotting.studio.datasets import seismic
from geophysics_forward_plotting.studio.datasets.data import read
from geophysics_forward_plotting.studio.datasets.seismic import (
    AmbiguousEndian,
    probe_seismic,
    read_seismic_slice,
)

segyio = pytest.importorskip("segyio")


def _volume(path: Path, *, order=">", shape=(3, 4, 10), fmt=5, dt=2000):
    samples = shape[-1]
    dtype = order + {3: "i2", 5: "f4", 6: "f8", 8: "i1"}[fmt]
    data = np.arange(np.prod(shape), dtype=dtype).reshape(shape)
    with path.open("wb") as stream:
        if path.suffix != ".su":
            binary = bytearray(3600)
            struct.pack_into(order + "5H", binary, 3216, dt, dt, samples, samples, fmt)
            stream.write(binary)
        header = bytearray(240)
        struct.pack_into(order + "HH", header, 114, samples, dt)
        for row in data.reshape(-1, samples):
            stream.write(header)
            stream.write(row.tobytes())
    return data


def _plane(axis=0, index=0, shape=(3, 4, 10), **options):
    return {"shape": list(shape), "slice": {"axis": axis, "index": index}, **options}


@pytest.mark.parametrize(
    ("ext", "fmt"), [("su", 5), ("sgy", 5), ("segy", 3), ("sgy", 6), ("sgy", 8)]
)
@pytest.mark.parametrize(("order", "endian"), [(">", "big"), ("<", "little")])
def test_probe_and_rectangular_trace_order(tmp_path, ext, fmt, order, endian):
    path = tmp_path / f"snapshot.{ext}"
    data = _volume(path, order=order, fmt=fmt, dt=40000)
    probe = probe_seismic(path)
    matrix, actual = read(path, {})
    np.testing.assert_array_equal(matrix, data.reshape(12, 10).T)
    assert actual["endian"] == endian and actual["sample_interval_s"] == 0.04
    with pytest.raises(ValueError, match="三维切片"):
        seismic.read_seismic(path, {}, max_values=119)
    assert probe == {
        "trace_count": 12,
        "sample_count": 10,
        "endian": endian,
        "sample_interval_s": 0.04,
        "sample_interval_us": 40000,
    }
    assert probe == probe_seismic(path, endian)
    for axis, index in enumerate((2, 3, 9)):
        expected = data.take(index, axis=axis)
        if axis != 2:
            expected = expected.T
        values, meta = read_seismic_slice(path, _plane(axis, index), expected.size)
        np.testing.assert_array_equal(values, expected)
        assert values.dtype == data.dtype.newbyteorder("=")
        assert json.loads(json.dumps(meta)) == {
            **probe,
            "data_layout": "line_trace" if axis == 2 else "nt_nx",
            "volume_shape": [3, 4, 10],
        }
        with pytest.raises(ValueError, match="切片超过"):
            read_seismic_slice(path, _plane(axis, index), expected.size - 1)
    path.unlink()


@pytest.mark.parametrize("ext", ["su", "sgy"])
@pytest.mark.parametrize(("field", "bad", "message"), [(114, 9, "样本数"), (116, 1000, "采样间隔")])
def test_conflicting_headers_only_affect_selected_traces(
    tmp_path, monkeypatch, ext, field, bad, message
):
    path = tmp_path / f"gather.{ext}"
    data = _volume(path)
    # Deliberately corrupt trace 9, i.e. line 2, trace position 1.
    with path.open("r+b") as stream:
        stream.seek((0 if ext == "su" else 3600) + 9 * (240 + 10 * 4) + field)
        stream.write(struct.pack(">H", bad))
    assert probe_seismic(path)["trace_count"] == 12
    monkeypatch.setattr(seismic, "_HEADER_BATCH", 2)
    np.testing.assert_array_equal(read_seismic_slice(path, _plane(0, 0), 100)[0], data[0].T)
    np.testing.assert_array_equal(read_seismic_slice(path, _plane(1, 3), 100)[0], data[:, 3].T)
    for axis, index in enumerate((2, 1, 0)):
        with pytest.raises(ValueError, match=message):
            read_seismic_slice(path, _plane(axis, index), 100)


def test_probe_and_planes_only_request_needed_headers_and_amplitudes(tmp_path, monkeypatch):
    path = tmp_path / "data.segy"
    _volume(path, dt=0)
    headers, traces, depths = [], [], []

    def record(cls, requests):
        original = cls.__getitem__

        def logged(self, key):
            requests.append(key)
            return original(self, key)

        monkeypatch.setattr(cls, "__getitem__", logged)

    record(segyio.trace.Attributes, headers)
    record(segyio.trace.RawTrace, traces)
    record(segyio.depth.Depth, depths)
    monkeypatch.setattr(seismic, "_HEADER_BATCH", 3)
    assert "sample_interval_s" not in probe_seismic(path)
    assert not traces and not depths
    assert headers == [slice(0, 1, 1)] * 2
    for axis, index, selected in [(0, 1, range(4, 8)), (1, 2, range(2, 12, 4)), (2, 0, range(12))]:
        headers.clear()
        traces.clear()
        _, meta = read_seismic_slice(path, _plane(axis, index), 100)
        assert "sample_interval_us" not in meta
        assert all(len(range(12)[s]) <= 3 for s in headers)
        assert sorted(i for s in headers for i in range(12)[s]) == sorted(list(selected) * 2)
        if axis == 2:
            assert not traces and depths == [index]
        else:
            assert not depths and len(traces) == 1 and range(12)[traces[0]] == selected


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({}, "shape"),
        ({"shape": [3, 4, 10]}, "切片轴"),
        (_plane(shape=[3, 4]), "shape"),
        (_plane(shape=[3, 4, 11]), "文件不符"),
        (_plane(shape=[3, 5, 10]), "文件不符"),
        (_plane(shape=[4, 10, 3]), "文件不符"),
        (_plane(shape=[3, True, 10]), "shape"),
        (_plane(index=3), "索引"),
        (_plane(index=-1), "索引"),
        (_plane(index=False), "索引"),
        (_plane(axis=3), "切片轴"),
        (_plane(axis=True), "切片轴"),
        (_plane(endian="little"), "端序"),
        (_plane(endian="guess"), "端序"),
        (_plane(slice={"axis": 0, "index": 0, "transpose": True}), "转置"),
    ],
)
def test_plane_requires_explicit_trace_order_and_valid_axis(tmp_path, options, message):
    path = tmp_path / "v.sgy"
    _volume(path)
    with pytest.raises(ValueError, match=message):
        read_seismic_slice(path, options, 100)


def test_ambiguous_su_byte_order_requires_explicit_choice(tmp_path):
    path = tmp_path / "v.su"
    # 257 is 0x0101 in both byte orders.
    data = _volume(path, shape=(2, 3, 257), order="<")
    with pytest.raises(AmbiguousEndian, match="指定 endian"):
        probe_seismic(path)
    assert probe_seismic(path, "little")["sample_count"] == 257
    opts = _plane(1, 2, shape=data.shape, endian="little")
    np.testing.assert_array_equal(read_seismic_slice(path, opts, 514)[0], data[:, 2].T)


def test_unsigned_segy_count_and_singleton_axis(tmp_path):
    path = tmp_path / "v.segy"
    data = _volume(path, shape=(1, 1, 32768))
    assert probe_seismic(path)["sample_count"] == 32768
    opts = _plane(shape=data.shape)
    np.testing.assert_array_equal(read_seismic_slice(path, opts, 32768)[0], data[0].T)


def test_su_rejects_sample_counts_unsupported_by_reader(tmp_path):
    path = tmp_path / "v.su"
    _volume(path, shape=(1, 1, 32768))
    with pytest.raises(ValueError, match="32767"):
        probe_seismic(path, "big")


def test_invalid_headers_rejected_at_probe(tmp_path):
    path = tmp_path / "v.sgy"
    path.write_bytes(b"incomplete")
    with pytest.raises(ValueError, match="不完整"):
        probe_seismic(path)
    _volume(path)
    with path.open("r+b") as stream:
        stream.seek(3224)
        stream.write(struct.pack(">H", 99))
    with pytest.raises(ValueError, match="样本格式"):
        probe_seismic(path)
    _volume(path)
    with path.open("r+b") as stream:
        stream.seek(3220)
        stream.write(b"\0\0")
        stream.seek(3268)
        stream.write(struct.pack(">I", 1_000_001))
    with pytest.raises(ValueError, match="扩展头"):
        probe_seismic(path)
