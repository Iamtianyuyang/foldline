"""Exercise each on-disk representation and the logical slicing contract."""

from __future__ import annotations

import io
import json
import struct
import zipfile

import numpy as np
import pytest

from geophysics_forward_plotting.studio.datasets import containers
from geophysics_forward_plotting.studio.datasets.containers import (
    list_arrays,
    read_container,
    read_container_slice,
)

h5py = pytest.importorskip("h5py")
scipy_io = pytest.importorskip("scipy.io")


def _write(path, values, kind):
    if kind == "npz":
        np.savez_compressed(path, values=values)
    elif kind in ("mat4", "mat5", "mat7"):
        scipy_io.savemat(
            path,
            {"values": values},
            format="4" if kind == "mat4" else "5",
            do_compression=kind == "mat7",
        )
    elif kind in ("nc1", "nc2"):
        with scipy_io.netcdf_file(str(path), mode="w", version=int(kind[-1])) as nc:
            dims = tuple("ijk"[: values.ndim])
            for dim, size in zip(dims, values.shape, strict=True):
                nc.createDimension(dim, size)
            nc.createVariable("values", values.dtype.char, dims)[:] = values
    else:
        with h5py.File(path, "w", userblock_size=512 if kind == "mat73" else None) as h5:
            if kind == "mat73":
                h5.create_dataset("values", data=values.T).attrs["MATLAB_class"] = np.bytes_(
                    "double"
                )
            else:
                h5.create_dataset("values", data=values, compression="gzip", shuffle=True)


@pytest.mark.parametrize(
    "kind,extension",
    [
        ("npz", "npz"),
        ("mat4", "mat"),
        ("mat5", "mat"),
        ("mat7", "mat"),
        ("mat73", "mat"),
        ("nc1", "nc"),
        ("nc2", "nc"),
        ("nc4", "nc4"),
        ("h5", "h5"),
        ("h5", "hdf5"),
    ],
)
@pytest.mark.parametrize("order", ["<", ">"])
def test_asymmetric_matrix_round_trip(tmp_path, kind, extension, order):
    values = np.asfortranarray(np.arange(15).reshape(3, 5) - 4.25, dtype=order + "f8")
    path = tmp_path / f"数据.{extension}"
    _write(path, values, kind)
    assert list_arrays(path) == [{"key": "values", "shape": [3, 5]}]
    matrix, meta = read_container(path, {}, 15)
    assert meta == {"key": "values"}
    np.testing.assert_array_equal(matrix, values)
    with pytest.raises(ValueError, match="14"):
        read_container(path, {}, 14)


@pytest.mark.parametrize(
    "kind,extension",
    [("mat73", "mat"), ("nc1", "nc"), ("nc2", "nc"), ("nc4", "nc4"), ("h5", "hdf5")],
)
@pytest.mark.parametrize("axis", range(3))
def test_orthogonal_slices_keep_remaining_axes_in_order(tmp_path, kind, extension, axis):
    volume = np.arange(60).reshape(3, 4, 5).astype(">f8")
    path = tmp_path / f"cube.{extension}"
    _write(path, volume, kind)
    with pytest.raises(ValueError, match="一维或二维"):
        read_container(path, {}, 100)
    assert list_arrays(path, allow_volume=True) == [{"key": "values", "shape": [3, 4, 5]}]
    expected = np.take(volume, 2, axis=axis)
    options = {"slice": {"axis": axis, "index": 2}}
    plane, meta = read_container_slice(path, options, expected.size)
    assert meta == {"key": "values", "volume_shape": [3, 4, 5]}
    np.testing.assert_array_equal(plane, expected)
    with pytest.raises(ValueError, match="单张切片"):
        read_container_slice(path, options, expected.size - 1)


@pytest.mark.parametrize(
    "spec",
    [
        None,
        {},
        {"axis": 3},
        {"axis": True, "index": 0},
        {"axis": 1, "index": False},
        {"axis": 1, "index": 3},
        {"axis": 1, "index": -1},
        {"axis": 1, "index": 1.0},
    ],
)
def test_bad_slice_parameters(tmp_path, spec):
    path = tmp_path / "cube.h5"
    _write(path, np.zeros((2, 3, 4)), "h5")
    with pytest.raises(ValueError, match="切片"):
        read_container_slice(path, {"slice": spec}, 32)


def test_h5_sparse_64_gib_volume_only_reads_one_hyperslab(tmp_path, monkeypatch):
    path = tmp_path / "sparse.h5"
    shape = (1 << 24, 32, 32)
    with h5py.File(path, "w") as h5:
        data = h5.create_dataset("a/b", shape, chunks=(1, 32, 32), dtype=">f4")
        data[-1] = np.arange(1024).reshape(32, 32)
        h5["coordinate"] = np.arange(32)
    assert path.stat().st_size < 1 << 20
    original = h5py.Dataset.__getitem__
    calls = []

    def spy(dataset, key, *args, **kwargs):
        calls.append((dataset.name, key))
        return original(dataset, key, *args, **kwargs)

    monkeypatch.setattr(h5py.Dataset, "__getitem__", spy)
    assert list_arrays(path, allow_volume=True) == [
        {"key": "a/b", "shape": list(shape)},
        {"key": "coordinate", "shape": [32]},
    ]
    assert calls == []
    opts = {"key": "/a/b", "slice": {"axis": 0, "index": shape[0] - 1}}
    plane, meta = read_container_slice(path, opts, 1024)
    assert meta == {"key": "a/b", "volume_shape": list(shape)}
    assert calls == [("/a/b", (shape[0] - 1, slice(None), slice(None)))]
    np.testing.assert_array_equal(plane, np.arange(1024).reshape(32, 32))


def test_large_file_probe_does_not_offer_ineligible_small_coordinates(tmp_path, monkeypatch):
    path = tmp_path / "volume.h5"
    with h5py.File(path, "w") as f:
        f["x"] = np.arange(10)
        f["value"] = np.ones((10, 2, 3))
    monkeypatch.setattr(containers, "_MAX_FILE", path.stat().st_size - 1)
    assert list_arrays(path, allow_volume=True) == [{"key": "value", "shape": [10, 2, 3]}]
    with pytest.raises(ValueError, match="1 GiB"):
        read_container(path, {"key": "x"}, 10)


def test_mat_counts_skipped_entries_towards_the_container_budget(tmp_path, monkeypatch):
    path = tmp_path / "many.mat"
    scipy_io.savemat(path, {"first": "a", "second": "b", "v": np.ones((2, 2))})
    monkeypatch.setattr(containers, "_MAX_MEMBERS", 2)
    with pytest.raises(ValueError, match="条目过多"):
        list_arrays(path)


@pytest.mark.parametrize("suffix", ["npz", "h5", "mat"])
def test_require_explicit_variable_when_ambiguous(tmp_path, suffix):
    path = tmp_path / f"fields.{suffix}"
    values = {"alpha": np.ones((2, 3)), "beta": np.zeros((3, 1)), "complex": np.ones((3, 3)) * 1j}
    if suffix == "npz":
        np.savez(path, **values)
    elif suffix == "h5":
        with h5py.File(path, "w") as h5:
            for key, data in values.items():
                h5[key] = data
    else:
        scipy_io.savemat(path, values, do_compression=True)

    assert list_arrays(path) == [
        {"key": "alpha", "shape": [2, 3]},
        {"key": "beta", "shape": [3, 1]},
    ]
    for option in ({}, {"key": "notfound"}, {"key": "complex"}, {"key": 1}):
        with pytest.raises(ValueError, match=r"key.*alpha.*2 × 3.*beta.*3 × 1"):
            read_container(path, option, 12)
    data, meta = read_container(path, {"key": "beta"}, 12)
    np.testing.assert_array_equal(data, values["beta"])
    assert meta == {"key": "beta"}


def test_npz_never_unpickles_and_checks_size_before_loading(tmp_path, monkeypatch):
    path = tmp_path / "archive.npz"
    np.savez(path, vector=np.array([2, 1, 0]), unsafe=np.array([{"a": 1}], dtype=object))
    assert list_arrays(path) == [{"key": "vector", "shape": [3]}]
    matrix, _ = read_container(path, {}, 3)
    np.testing.assert_array_equal(matrix, [2, 1, 0])
    monkeypatch.setattr(np.lib.format, "read_array", lambda *_args, **_kwargs: pytest.fail("load"))
    with pytest.raises(ValueError, match="vector"):
        read_container(path, {"key": "unsafe"}, 3)
    with pytest.raises(ValueError, match="超过"):
        read_container(path, {}, 2)


@pytest.mark.parametrize(
    "entry", ["oversized-header", "truncated-data", "traversal", "duplicate", "invalid"]
)
def test_malformed_npz(tmp_path, entry):
    path = tmp_path / "bad.npz"
    buf = io.BytesIO()
    np.save(buf, np.ones(5))
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        if entry == "oversized-header":
            archive.writestr("x.npy", b"\x93NUMPY\x02\x00\xff\xff\xff\xff")
        elif entry == "truncated-data":
            archive.writestr("x.npy", buf.getvalue()[:-1])
        elif entry == "traversal":
            archive.writestr("../x.npy", buf.getvalue())
        elif entry == "duplicate":
            archive.writestr("x.npy", buf.getvalue())
            with pytest.warns(UserWarning, match="Duplicate"):
                archive.writestr("x.npy", buf.getvalue())
        else:
            archive.writestr("x.npy", b"not numpy")
    with pytest.raises(ValueError):
        read_container(path, {}, 5)


@pytest.mark.parametrize("kind", ["link", "soft", "external", "vds", "cycle"])
def test_h5_unsafe_links_and_storage_are_rejected(tmp_path, kind):
    path = tmp_path / "source.h5"
    with h5py.File(path, "w") as h5:
        if kind == "link":
            h5["data"] = h5py.ExternalLink("other.h5", "/x")
        elif kind == "soft":
            h5["data"] = h5py.SoftLink("/x")
        elif kind == "external":
            h5.create_dataset("data", (3, 3), dtype="f4", external=[("external.raw", 0, 36)])
        elif kind == "vds":
            layout = h5py.VirtualLayout((3, 3), dtype="f4")
            layout[:] = h5py.VirtualSource("other.h5", "x", shape=(3, 3))
            h5.create_virtual_dataset("data", layout)
        else:
            h5["loop"] = h5["/"]
    with pytest.raises(ValueError, match="链接|外部|循环|虚拟"):
        list_arrays(path)


@pytest.mark.parametrize(
    "name,value",
    [
        ("MATLAB_class", np.bytes_(b"X" * 1025)),
        ("NAME", "X" * 1025),
        ("units", "米" * 342),
        ("_Unsigned", np.array([b"true", b"false"])),
        ("scale_factor", np.arange(2, dtype="f8")),
        ("add_offset", np.arange(256, dtype="i8")),
        ("_FillValue", np.arange(3, dtype="i2")),
        ("missing_value", np.arange(65, dtype="i2")),
    ],
)
def test_h5_rejects_bad_attributes_before_plane_or_unbounded_attribute_reads(
    tmp_path, monkeypatch, name, value
):
    path = tmp_path / ("a.mat" if name == "MATLAB_class" else "a.nc4")
    with h5py.File(path, "w") as f:
        f.create_dataset("field", (2, 3, 4), dtype="i2").attrs[name] = value

    def forbidden(*args, **kwargs):
        pytest.fail("attribute or dataset was read through the unbounded high-level API")

    monkeypatch.setattr(h5py.AttributeManager, "__getitem__", forbidden)
    monkeypatch.setattr(h5py.Dataset, "__getitem__", forbidden)
    with pytest.raises(ValueError, match=name):
        if name in ("MATLAB_class", "NAME"):
            list_arrays(path, allow_volume=True)
        else:
            read_container_slice(path, {"slice": {"axis": 1, "index": 2}}, 8)


def test_h5_accepts_scalar_strings_and_ignores_unrelated_metadata(tmp_path):
    path = tmp_path / "packed.nc4"
    with h5py.File(path, "w") as f:
        f.create_dataset("x", (4,), dtype="f4").attrs["NAME"] = (
            "This is a netCDF dimension but not a netCDF variable. 4"
        )
        ds = f.create_dataset("field", data=np.array([1, 2, 3, 4], dtype=">i2"))
        ds.attrs["units"] = "米/秒"
        ds.attrs["missing_value"] = np.array([-98, -99], dtype=">i2")
        ds.attrs["scale_factor"] = np.array([0.5])
        ds.attrs["history"] = "X" * 4096
    assert list_arrays(path) == [{"key": "field", "shape": [4]}]
    data, meta = read_container(path, {}, 4)
    np.testing.assert_array_equal(data, [0.5, 1, 1.5, 2])
    assert meta["units"] == "米/秒"

    path = tmp_path / "field.mat"
    original = np.arange(6, dtype="f4").reshape(2, 3)
    with h5py.File(path, "w") as f:
        f.create_dataset("field", data=original.T).attrs["MATLAB_class"] = "single"
    np.testing.assert_array_equal(read_container(path, {}, 6)[0], original)


@pytest.mark.parametrize("suffix", ["npz", "mat", "nc", "nc4", "h5"])
def test_malformed_container_reports_safe_error(tmp_path, suffix):
    path = tmp_path / f"private-name.{suffix}"
    path.write_bytes(b"not a container")
    with pytest.raises(ValueError) as error:
        read_container(path, {}, 2)
    assert "private-name" not in str(error.value)


def test_mat_v4_big_endian_and_negative_shapes(tmp_path):
    path = tmp_path / "big.mat"
    samples = np.arange(15, dtype=">f8").reshape(3, 5)
    path.write_bytes(struct.pack(">5i", 1000, 3, 5, 0, 2) + b"x\0" + samples.tobytes(order="F"))
    values, _ = read_container(path, {}, 15)
    np.testing.assert_array_equal(values, samples)
    path.write_bytes(struct.pack(">5i", 1000, -1, 5, 0, 2) + b"x\0")
    with pytest.raises(ValueError):
        list_arrays(path)


def test_mat_compressed_integrity(tmp_path):
    path = tmp_path / "field.mat"
    _write(path, np.arange(30), "mat7")
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(data)
    with pytest.raises(ValueError):
        read_container(path, {}, 50)


def test_mat_inflation_is_bounded_across_multiple_blocks(tmp_path):
    path = tmp_path / "compressed.mat"
    values = np.zeros((2048, 4097), dtype="f4")
    values[-1, 17] = 7
    _write(path, values, "mat7")
    assert path.stat().st_size < 1 << 20 < 32 << 20 < values.nbytes
    with pytest.raises(ValueError, match="超过"):
        read_container(path, {}, values.size - 1)
    actual, _ = read_container(path, {}, values.size)
    np.testing.assert_array_equal(actual, values)


@pytest.mark.parametrize(
    "dtype,fill",
    [
        ("i8", -9223372036854775806),
        ("u8", 18446744073709551614),
        ("f4", 9.969209968386869e36),
    ],
)
def test_netcdf_default_fill_values(tmp_path, dtype, fill):
    path = tmp_path / "missing.nc4"
    _write(path, np.array([1, fill], dtype=dtype), "nc4")
    with pytest.raises(ValueError, match="缺测"):
        read_container(path, {}, 2)


def test_netcdf_rejects_oversized_attribute_before_loading(tmp_path):
    path = tmp_path / "bad.nc"
    path.write_bytes(b"CDF\x01" + struct.pack(">6i", 0, 0, 0, 12, 1, 2**31 - 1))
    with pytest.raises(ValueError, match="变量头过大"):
        list_arrays(path, allow_volume=True)


@pytest.mark.parametrize("suffix", ["nc", "nc4"])
def test_netcdf_missing_values_are_checked_before_unpacking(tmp_path, suffix):
    path = tmp_path / f"packed.{suffix}"
    codes = np.array([[[8, 0], [4, -2]], [[3, 0], [-99, 5]], [[-98, 0], [4, 5]]], dtype="i2")
    attrs = {
        "units": "m/s",
        "scale_factor": 0.5,
        "add_offset": 100.0,
        "_FillValue": np.int16(-99),
        "missing_value": np.int16(-98),
    }
    if suffix == "nc":
        with scipy_io.netcdf_file(str(path), mode="w") as nc:
            for name, length in zip("ijk", codes.shape, strict=True):
                nc.createDimension(name, length)
            v = nc.createVariable("field", "h", ("i", "j", "k"))
            v[:] = codes
            for name, value in attrs.items():
                setattr(v, name, value)
    else:
        with h5py.File(path, "w") as h5:
            h5.create_dataset("field", data=codes).attrs.update(attrs)
    for position in range(3):
        options = {"slice": {"axis": 0, "index": position}}
        if position == 0:
            plane, meta = read_container_slice(path, options, 4)
            np.testing.assert_array_equal(plane, np.array([[104, 100], [102, 99]]))
            assert json.loads(json.dumps(meta)) == {
                "key": "field",
                "volume_shape": [3, 2, 2],
                "units": "m/s",
                "scale_factor": 0.5,
                "add_offset": 100.0,
            }
        else:
            with pytest.raises(ValueError, match="缺测"):
                read_container_slice(path, options, 4)
