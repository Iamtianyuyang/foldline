"""Numeric and file contracts, including real binary trace headers in both byte orders."""

from __future__ import annotations

import struct

import numpy as np
import pytest

from geophysics_forward_plotting.core.exceptions import DataValidationError
from geophysics_forward_plotting.studio.data import CATALOG, prepare, read, validate_table
from geophysics_forward_plotting.studio.spectra import autocorrelation, fk, one_sided, spectrogram


@pytest.mark.parametrize("ext", ["su", "segy"])
@pytest.mark.parametrize(("order", "endian"), [(">", "big"), ("<", "little")])
def test_headers_and_trace_bytes(tmp_path, ext, order, endian):
    pytest.importorskip("segyio")
    path = tmp_path / f"shot.{ext}"
    data = np.arange(48, dtype=order + "f4").reshape(3, -1)
    buf = bytearray()
    if ext == "segy":
        buf = bytearray(3600)
        struct.pack_into(order + "5H", buf, 3216, 2000, 0, 16, 0, 5)
    for row in data:
        header = bytearray(240)
        struct.pack_into(order + "HH", header, 114, 16, 2000)
        buf.extend(header)
        buf.extend(row.tobytes())
    path.write_bytes(buf)
    a, meta = read(path, {"endian": endian})
    np.testing.assert_array_equal(a, data.T)
    assert meta["shape"] == [16, 3]
    assert meta["sample_interval_s"] == pytest.approx(0.002)
    assert meta["data_layout"] == "nt_nx"
    cfg = dict(sampling=dict(dx=0.01, dy=0.003, order="yx"), vertical="time")
    with pytest.raises(ValueError, match="采样与头段"):
        prepare(cfg, CATALOG["shot_record"], [a], [meta])
    struct.pack_into(order + "H", buf, len(buf) - (240 + 16 * 4) + 116, 4000)
    path.write_bytes(buf)
    with pytest.raises(DataValidationError, match="disagree"):
        read(path, {"endian": endian})


def test_bin_exact_length_and_column_major(tmp_path):
    a = np.arange(20, dtype=">i2").reshape(4, 5)
    p = tmp_path / "data.bin"
    p.write_bytes(b"MAGIC" + a.tobytes(order="F"))
    opts = dict(dtype="int16", shape=[4, 5], offset=5, order="F", endianness="big")
    np.testing.assert_array_equal(read(p, opts)[0], a)
    with pytest.raises(ValueError, match="字节数"):
        read(p, dict(opts, offset=4))


@pytest.mark.parametrize("a", [np.arange(8).reshape(2, 2, 2), [np.nan], [1j], [None], []])
def test_reject_non_finite_unsafe_or_unsupported_npy(tmp_path, a):
    p = tmp_path / "data.npy"
    np.save(p, a)
    with pytest.raises(ValueError):
        read(p, {})


def test_csv_fails_closed(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("x,y\n1,2,3\n4,5,6\n", encoding="utf-8")
    with pytest.raises(ValueError, match="表头"):
        read(p, {"header": True})
    with pytest.raises(ValueError, match="表头"):
        read(p, {})


@pytest.mark.parametrize(
    ("key", "rows"),
    [
        ("porosity_histogram", [-1, 20]),
        ("amplitude_spectrum", [[i**2, i] for i in range(50)]),
        ("time_frequency", [[i, 0] for i in range(50)]),
        ("uncertainty", [[1, 10, 5, 7], [2, 3, 4, 5]]),
        ("scaling", [[1, 2], [1.5, 1]]),
        ("mt_response", [[1, 3, 60], [2, 0, 45]]),
        ("azimuth_rose", [10, 200, 370]),
        ("survey_geometry", [[0, 0, 1], [1, 2, 1]]),
    ],
)
def test_column_domains(key, rows):
    with pytest.raises(ValueError):
        validate_table(key, np.array(rows, dtype=float), CATALOG[key], [])


@pytest.mark.parametrize("n", [255, 256])
def test_spectral_units_and_normalization(n):
    t = np.arange(n) / n
    signal = 2.4 * np.sin(2 * np.pi * 32 * t) + 11
    f, amp = one_sided(signal, 1 / n)
    assert f[amp.argmax()] == pytest.approx(32)
    assert amp.max() == pytest.approx(2.4)
    lag, corr = autocorrelation(signal, 1 / n)
    assert lag[-1] == pytest.approx(t[-1])
    centered = signal - signal.mean()
    direct = np.correlate(centered, centered, mode="full")[n - 1 :]
    np.testing.assert_allclose(corr, direct / direct[0], atol=1e-12)


def test_stft_and_fk_centres():
    t = np.arange(1024) / 128
    x = np.arange(64) / 16
    table = np.sin(2 * np.pi * (t[:, None] * 16 - 3 * x))
    centres, f, db, width = spectrogram(t - 1, table[:, 0])
    assert centres[0] == pytest.approx(-1 + (width - 1) / 256)
    assert np.all(f[db.argmax(axis=0)] == 16)
    k, f, db = fk(table, 1 / 16, 1 / 128)
    i, j = np.unravel_index(db.argmax(), db.shape)
    assert (f[i], k[j]) == (16, -3)
    assert db.max() == 0 and db.min() >= -80
