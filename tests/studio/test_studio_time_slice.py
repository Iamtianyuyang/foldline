"""Physical orientation and publication layout of horizontal seismic slices."""

from __future__ import annotations

import hashlib
from types import SimpleNamespace

import numpy as np
import pytest
from matplotlib import pyplot as plt

from geophysics_forward_plotting.studio.datasets.data import CATALOG
from geophysics_forward_plotting.studio.datasets.samples import SEED, samples
from geophysics_forward_plotting.studio.figures.render import draw, style
from geophysics_forward_plotting.studio.worker import render

SPEC = CATALOG["seismic_time_slice"]


def _request(width=7, **options):
    return {
        "figure": SPEC["id"],
        "title": SPEC["en"],
        "palette": SPEC["palette"],
        "sampling": SPEC["example"],
        "source": "demo",
        "vertical": "map",
        "width": width,
        "dpi": 600,
        "methods": [],
        "percentile": 99,
        "skip": 10,
        "gain": 1,
        "error_mode": "signed",
        "svg": False,
        **options,
    }


@pytest.fixture(autouse=True)
def _style():
    with style():
        yield
    plt.close("all")


@pytest.mark.parametrize("width", [3.5, 5.5, 7])
def test_slice_demo_print_layout_and_signed_limits(width):
    (amplitude,) = samples(SPEC)
    fig, report, attachments = draw(_request(width), [amplitude])
    assert not report["warnings"] and not attachments
    assert fig.get_figwidth() == pytest.approx(width)
    assert report["metadata"]["expected_y_direction"] == "up"
    axes, colorbar = fig.axes
    assert (axes.get_xlabel(), axes.get_ylabel()) == ("X (km)", "Y (km)")
    assert colorbar.get_ylabel() == "Amplitude (a.u.)"
    assert axes.get_aspect() == 1
    assert colorbar.get_position().intervaly == pytest.approx(axes.get_position().intervaly)
    np.testing.assert_array_equal(axes.images[0].get_array(), amplitude)
    limit = np.percentile(np.abs(amplitude), 99)
    assert axes.images[0].get_clim() == pytest.approx((-limit, limit))


def test_slice_demo_worker_identifies_the_synthetic_source(tmp_path):
    report = render(_request(3.5), [], tmp_path, export=True)
    (source,) = report["sources"]
    assert source["synthetic"] and source["seed"] == SEED
    assert source["sha256"] == hashlib.sha256(samples(SPEC)[0].tobytes()).hexdigest()
    assert "1.20 s 合成切片" in report["input_note"]
    assert (tmp_path / "figure.png").read_bytes().startswith(b"\x89PNG")
    assert (tmp_path / "figure.pdf").read_bytes().startswith(b"%PDF")


@pytest.mark.parametrize("order", ["yx", "xy"])
def test_physical_sample_centres_and_trace_direction(order):
    grid = np.arange(35, dtype="f4").reshape(5, 7) - 17
    sampling = dict(dx=0.2, dy=0.3, x0=2.5, y0=-1.2, order=order)
    cfg = _request(source="data", sampling=sampling, clim=[-20, 20])
    # Generic arrays can arrive transposed. SEG-Y time planes already have
    # the canonical shape and must stay line-by-trace.
    data = grid if order == "yx" else grid.T
    sources = [{"data_layout": "line_trace"}] if order == "yx" else [{}]
    fig, report, _ = draw(cfg, [data], sources)
    (axis,) = report["axes"]
    assert axis["shape"] == [5, 7]
    assert axis["xlim"] == pytest.approx([2.4, 3.8])
    assert axis["ylim"] == pytest.approx([-1.35, 0.15])
    assert axis["clim"] == [-20, 20]
    ax = fig.axes[0]
    for row, col in ((0, 0), (4, 6), (1, 5)):
        x, y = ax.transData.transform((2.5 + col * 0.2, -1.2 + row * 0.3))
        assert ax.images[0].get_cursor_data(SimpleNamespace(x=x, y=y)) == grid[row, col]


def test_time_plane_and_vertical_section_are_not_interchangeable():
    data = [np.ones((5, 8))]
    plane = [{"data_layout": "line_trace"}]
    with pytest.raises(ValueError, match="测线"):
        draw(_request(figure="seismic_section", vertical="time"), data, plane)
    with pytest.raises(ValueError, match="测线"):
        draw(_request(sampling={**SPEC["example"], "order": "xy"}), data, plane)
    with pytest.raises(ValueError, match="时间"):
        draw(_request(), data, [{"data_layout": "nt_nx"}])
    with pytest.raises(ValueError, match="symmetric"):
        draw(_request(clim=[-1, 2]), data, plane)
