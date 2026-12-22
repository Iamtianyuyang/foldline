"""Validate file-order planes, bounded reads, snapshot provenance and replay."""

from __future__ import annotations

import base64
import hashlib
import io
import json

import numpy as np
import pytest
from PIL import Image

from geophysics_forward_plotting.studio.datasets import volumes
from geophysics_forward_plotting.studio.datasets.data import (
    CATALOG,
    prepare,
    read,
    snapshot,
    source_metadata,
)
from geophysics_forward_plotting.studio.worker import process


@pytest.mark.parametrize("suffix", [".bin", ".DAT", ".npy"])
@pytest.mark.parametrize("order", ["C", "F"])
@pytest.mark.parametrize("transpose", [False, True])
@pytest.mark.parametrize("axis", [0, 1, 2])
def test_bounded_plane_matches_indexing(tmp_path, monkeypatch, suffix, order, transpose, axis):
    path = tmp_path / ("临界" + suffix)
    expected = np.arange(7 * 8 * 11).reshape(7, 8, 11).astype(">f4", order=order)
    index = expected.shape[axis] - 1
    options = dict(slice=dict(axis=axis, index=index, transpose=transpose))
    if suffix == ".npy":
        np.save(path, expected)
        info = volumes.probe(path)["choices"][0]
        assert info == {"shape": list(expected.shape), "dtype": ">f4", "order": order}
    else:
        path.write_bytes(b"ABC" + expected.tobytes(order=order))
        options.update(
            shape=list(expected.shape), order=order, endianness="big", dtype="float32", offset=3
        )
    # Force several mapping windows on non-contiguous cuts even for this tiny fixture.
    monkeypatch.setattr(volumes, "_MAP_WINDOW", 120)
    plane, source = volumes.read_plane(path, options)
    reference = expected.take(index, axis=axis)
    np.testing.assert_array_equal(plane, reference.T if transpose else reference)
    axes = [i for i in range(3) if i != axis]
    assert source["display_axes"] == (axes[::-1] if transpose else axes)
    assert source["axis"] == axis and source["index"] == index
    assert source["shape"] == list(expected.shape)
    assert source["order"] == order
    assert source["size"] == path.stat().st_size
    assert str(tmp_path) not in json.dumps(source)


@pytest.mark.parametrize(
    "spec",
    [
        None,
        {},
        {"axis": 3, "index": 1},
        {"axis": True, "index": 0},
        {"axis": 0, "index": -1},
        {"axis": 1, "index": False},
        {"axis": 2, "index": 5},
        {"axis": 2, "index": 4, "transpose": 1},
    ],
)
def test_reject_invalid_slice_without_publishing(tmp_path, spec):
    path = tmp_path / "data.npy"
    np.save(path, np.arange(60).reshape(3, 4, 5))
    with pytest.raises(ValueError):
        snapshot(path, {"slice": spec}, tmp_path)
    assert not (tmp_path / "input.npy").exists()


@pytest.mark.parametrize("suffix", [".npy", ".bin"])
def test_shape_checked_before_mapping_or_large_allocation(tmp_path, monkeypatch, suffix):
    path = tmp_path / ("tiny" + suffix)
    if suffix == ".npy":
        with path.open("wb") as stream:
            np.lib.format.write_array_header_1_0(
                stream, dict(descr="<f8", fortran_order=False, shape=(2**32, 2**32, 20))
            )
        options = {}
    else:
        path.write_bytes(b"abc")
        options = dict(shape=[4294967295] * 3, endianness="little", dtype="int32", order="F")
    monkeypatch.setattr(np, "memmap", lambda *a, **kw: pytest.fail("unsafe mapping"))
    with pytest.raises(ValueError, match="字节数"):
        volumes.read_plane(path, dict(options, slice=dict(axis=0, index=0)))
    path = tmp_path / "long-header.npy"
    path.write_bytes(b"\x93NUMPY\x02\x00\xff\xff\xff\xff")
    with pytest.raises(ValueError):
        volumes.probe(path)


def test_only_requested_samples_are_inspected(tmp_path, monkeypatch):
    path = tmp_path / "cube.npy"
    cube = np.arange(120, dtype=np.float32).reshape(4, 5, 6)
    cube[0, 0, 0] = np.nan
    np.save(path, cube)
    metadata = volumes.probe(path)["choices"][0]
    assert metadata["shape"] == [4, 5, 6]
    with pytest.raises(ValueError, match="NaN"):
        snapshot(path, {"slice": dict(axis=0, index=0)}, tmp_path)
    # Only the snapshot may be hashed. Its metadata must survive removal of the source.
    original = hashlib.file_digest

    def digest(stream, method):
        assert str(stream.name).endswith("input.npy")
        return original(stream, method)

    monkeypatch.setattr(hashlib, "file_digest", digest)
    options = {"slice": dict(axis=1, index=4)}
    info = process(dict(op="slice", folder=str(tmp_path), path=str(path), options=options))
    path.unlink()
    values, meta = read(tmp_path / "input.npy", {})
    np.testing.assert_array_equal(values, cube[:, 4, :])
    assert meta["sha256"] == info["sha256"]
    assert info["volume"]["options"] == options
    assert info["shape"] == [4, 6]


def test_plane_preview_sampled_for_display_only(tmp_path):
    path = tmp_path / "plane.npy"
    cube = np.linspace(-600, 600, 4 * 801 * 20).reshape(4, 801, 20)
    np.save(path, cube)
    options = {"slice": dict(axis=0, index=3)}
    image = process(dict(op="slice", path=str(path), options=options, preview=True))
    assert image["shape"] == [801, 20] and image["origin"] == "upper"
    assert image["minimum"] == cube[3].min() and image["maximum"] == cube[3].max()
    with Image.open(io.BytesIO(base64.b64decode(image["image"]))) as thumb:
        assert thumb.size == (13, 512)
    assert not (tmp_path / "input.npy").exists()
    info = snapshot(path, options, tmp_path)
    assert info["shape"] == image["shape"]
    np.testing.assert_array_equal(np.load(tmp_path / "input.npy"), cube[3])


def test_preview_and_stage_share_one_full_resolution_read(tmp_path, monkeypatch):
    path = tmp_path / "cube.npy"
    cube = np.arange(3 * 701 * 9, dtype=np.float32).reshape(3, 701, 9)
    np.save(path, cube)
    calls = []
    extract = volumes.ArrayFile.plane

    def track(source, axis, index):
        calls.append((axis, index))
        return extract(source, axis, index)

    monkeypatch.setattr(volumes.ArrayFile, "plane", track)
    options = dict(slice=dict(axis=2, index=4, transpose=True))
    result = process(
        dict(op="slice", path=str(path), options=options, preview=True, folder=str(tmp_path))
    )
    assert calls == [(2, 4)]
    values, meta = read(tmp_path / "input.npy", {})
    np.testing.assert_array_equal(values, cube[:, :, 4].T)
    assert meta["sha256"] == result["snapshot"]["sha256"]
    assert result["snapshot"]["volume"]["options"] == options
    assert meta["shape"] == result["shape"] == [701, 3]


def test_oversized_plane_refused_before_read(tmp_path, monkeypatch):
    path = tmp_path / "cube.npy"
    np.save(path, np.arange(24).reshape(2, 3, 4))
    monkeypatch.setattr(volumes, "MAX_VALUES", 11)
    monkeypatch.setattr(np, "memmap", lambda *a, **kw: pytest.fail("oversized plane"))
    with pytest.raises(ValueError, match="切片"):
        volumes.read_plane(path, {"slice": dict(axis=0, index=0)})


def test_snapshot_retains_scientific_constraints():
    frame = np.arange(48, dtype=np.float32).reshape(6, 8)
    volume = dict(
        shape=[4, 8, 6],
        axis=0,
        index=3,
        sample_interval_s=0.002,
        data_layout="nt_nx",
        display_axes=[2, 1],
    )
    time = source_metadata(volume)
    config = dict(sampling=dict(dx=0.01, dy=0.004, order="yx"), vertical="time")
    with pytest.raises(ValueError, match="采样与头段"):
        prepare(config, CATALOG["shot_record"], [frame], [time])
    with pytest.raises(ValueError, match="表格"):
        prepare(config, CATALOG["performance"], [frame], [time])
    horizontal = source_metadata(
        dict(volume, axis=2, data_layout="line_trace", display_axes=[0, 1])
    )
    assert "sample_interval_s" not in horizontal
    with pytest.raises(ValueError, match="水平切片"):
        prepare(config, CATALOG["seismic_section"], [frame], [horizontal])
    config.update(vertical="map", sampling=dict(dx=0.01, dy=0.01, order="yx"))
    (plane,) = prepare(config, CATALOG["seismic_time_slice"], [frame], [horizontal])
    np.testing.assert_array_equal(plane, frame)
