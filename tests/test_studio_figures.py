"""Scientific regression checks for actual artists, figures and numeric comparisons."""

from __future__ import annotations

import numpy as np
import pytest
from matplotlib import pyplot as plt

from geophysics_forward_plotting.studio.datasets.data import CATALOG
from geophysics_forward_plotting.studio.datasets.samples import samples
from geophysics_forward_plotting.studio.figures.comparison import differences
from geophysics_forward_plotting.studio.figures.render import draw, style


def config(key, **opts):
    spec = CATALOG[key]
    methods = {
        "multi_method_comparison": ["Reference", "A", "B", "C"],
        "performance": ["CPU", "A", "B", "C"],
        "convergence": ["A", "B"],
    }
    return (
        dict(
            figure=key,
            title=spec["en"],
            palette=spec["palette"],
            width=7,
            dpi=300,
            field="amplitude",
            vertical=spec["layout"],
            sampling=spec["example"],
            error_mode="signed",
            methods=methods.get(key, []),
            skip=10,
            gain=1,
            percentile=99 if spec["signed"] else 100,
        )
        | opts
    )


@pytest.fixture(autouse=True)
def clean_figures():
    with style():
        yield
    plt.close("all")


def check_print_type(fig):
    """Measure the actual text, including colorbar labels after backend styling."""
    if fig._suptitle:
        assert fig._suptitle.get_fontsize() == 14
    for ax in fig.axes:
        if ax.title.get_text():
            assert ax.title.get_fontsize() == 13
        for axis in (ax.xaxis, ax.yaxis):
            if axis.label.get_text():
                assert axis.label.get_fontsize() == 11
            for tick in axis.get_ticklabels():
                assert tick.get_fontsize() == 10, tick.get_text()
                if r"\mathdefault" in tick.get_text():
                    assert tick.get_parse_math()


@pytest.mark.parametrize("key", CATALOG)
def test_catalog_draws_reviewed_artists(key):
    spec = CATALOG[key]
    cfg = config(key)
    fig, info, _ = draw(cfg, samples(spec, len(cfg["methods"])))
    assert info["axes"] and not info["warnings"]
    assert all(a["x"] and a["y"] for a in info["axes"])
    assert tuple(fig.get_size_inches()) == pytest.approx(tuple(info["figure_size"]))
    bars = [a for a in fig.axes if getattr(a, "_colorbar", None)]
    if spec["palette"]:
        assert len(bars) == 1
        assert bars[0].get_ylabel() or bars[0].get_xlabel()
    check_print_type(fig)
    for ax in fig.axes:
        if ax.images and spec["signed"]:
            lo, hi = ax.images[0].get_clim()
            assert lo == -hi < 0
        if ax.images and spec["layout"] == "map":
            assert ax.get_ylim()[0] < ax.get_ylim()[1]
        if ax.images and (spec["layout"] == "depth" or key in {"shot_record", "seismic_section"}):
            assert ax.get_ylim()[0] > ax.get_ylim()[1]
    if key == "performance":
        assert info["metadata"]["baseline"] == "CPU"
        assert info["metadata"]["speedup"][0] == 1
    if key == "scaling":
        assert info["metadata"]["baseline_workers"] == 1


@pytest.mark.parametrize("mode", ["signed", "absolute", "relative"])
@pytest.mark.parametrize("count", [2, 3, 4])
def test_comparison_residuals_use_same_centres_and_baseline(count, mode):
    x = np.arange(12, dtype=float).reshape(3, 4) - 5
    arr = [x, x + 2, x - 3, x + 1][:count]
    cfg = config(
        "multi_method_comparison",
        methods=["Ref", "A", "B", "C"][:count],
        residuals=mode,
        sampling=dict(dx=0.25, dy=0.02, x0=1, y0=-0.4, order="xy"),
        clim=[-9, 9],
        profile_at=-0.378,
    )
    fig, report, attachments = draw(cfg, [a.T for a in arr])
    assert len(report["axes"]) == count
    assert fig.get_size_inches() == pytest.approx([7, 3.45 if count == 2 else 5.7])
    assert fig._suptitle is not None
    check_print_type(fig)
    assert sum(getattr(ax, "_colorbar", None) is not None for ax in fig.axes) == 1
    profile_fig = attachments["profile"][0]
    assert profile_fig.get_size_inches() == pytest.approx([7, 5.4])
    assert profile_fig.axes[0].get_gridspec().get_height_ratios() == [1.5, 1]
    for a, axis in zip(arr, [a for a in fig.axes if a.images], strict=True):
        np.testing.assert_array_equal(axis.images[0].get_array(), a)
        assert axis.images[0].get_clim() == (-9, 9)
        np.testing.assert_allclose(axis.get_xlim(), [0.875, 1.875])
        np.testing.assert_allclose(axis.get_ylim(), [-0.35, -0.41])
    profile = report["metadata"]["profile"]
    assert profile["actual"] == pytest.approx(-0.38)
    assert profile["metrics"][0]["bias"] == 2
    np.testing.assert_array_equal(attachments["profile"][2][1], x[1])
    residuals = attachments["residuals"]
    assert sum(getattr(ax, "_colorbar", None) is not None for ax in residuals.axes) == 1
    assert sum(len(ax.tables) for ax in residuals.axes) == (1 if count == 4 else 0)
    assert sum(len(ax.tables) for ax in fig.axes) == (1 if count == 3 else 0)
    images = [ax.images[0] for ax in residuals.axes if ax.images]
    assert len({im.get_clim() for im in images}) == 1
    for a, im in zip(arr[1:], images, strict=True):
        expected = a - x
        if mode == "absolute":
            expected = np.abs(expected)
        else:
            lo, hi = im.get_clim()
            assert lo == -hi < 0
        if mode == "relative":
            expected = expected / np.maximum(np.abs(x), 1e-10)
            assert "1e-10" in report["metadata"]["residuals"]["metadata"]["formula"]
        np.testing.assert_allclose(im.get_array(), expected)


def test_zero_reference_and_no_broadcast():
    a = np.ones((6, 4))
    rows = differences([a * 0, a], ["Zero", "One"], "Pa")
    assert rows[0]["relative_l2"] is None
    assert rows[0]["rmse"] == rows[0]["mae"] == 1
    with pytest.raises(ValueError, match="相同"):
        draw(config("error_map"), [a, a[:2]])


def test_signal_grid_field_gradient_and_origin():
    y, x = np.mgrid[0:6, 0:10]
    a = 3 * x * 0.2 + 4 * y * 0.3
    cfg = config("horizontal_gradient", sampling=dict(dx=0.2, dy=0.3, x0=2, y0=5, order="yx"))
    fig, info, _ = draw(cfg, [a])
    np.testing.assert_allclose(fig.axes[0].images[0].get_array(), 5)
    np.testing.assert_allclose(info["axes"][0]["xlim"], [1.9, 3.9])
    np.testing.assert_allclose(info["axes"][0]["ylim"], [4.85, 6.65])
