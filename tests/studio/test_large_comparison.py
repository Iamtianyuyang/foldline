"""Exact global scales, full-grid errors and allocation bounds for paper comparisons."""

from __future__ import annotations

import json
import math
import tracemalloc

import numpy as np
import pytest
from matplotlib import pyplot as plt

from geophysics_forward_plotting.core.exceptions import DataValidationError
from geophysics_forward_plotting.skills.analysis.error_map_skill import error_values
from geophysics_forward_plotting.studio.figures.comparison import differences
from geophysics_forward_plotting.studio.figures.render import draw, style
from geophysics_forward_plotting.utils.colors import pick_clim, shared_clim


def _panels():
    rng = np.random.default_rng(1234)
    # Read-only crops with different strides and memory orders. Each crosses
    # multiple work blocks and has a deliberately incomplete final block.
    arrays = [
        rng.standard_normal((1027, 771), dtype=np.float32).T,
        rng.standard_normal((771, 2054), dtype=np.float32)[:, 1::2],
        rng.standard_normal((771, 1027), dtype=np.float32)[::-1],
        rng.standard_normal((771, 1027), dtype=np.float32) * 10,
    ]
    arrays[0][0, :4] = [0, -1e-15, 1e-12, -2]
    for a in arrays:
        a.flags.writeable = False
    return arrays


@pytest.mark.parametrize("symmetric", [True, False])
@pytest.mark.parametrize("percentile", [98.375, 100.0])
def test_full_precision_global_percentiles_on_readonly_crops(symmetric, percentile):
    arrays = _panels()
    # Independent pre-optimization reference. No subsampling or per-panel scaling.
    joined = np.concatenate([a.astype(float).ravel() for a in arrays])
    if symmetric:
        limit = float(np.percentile(abs(joined), percentile))
        expected = (-limit, limit)
    else:
        expected = tuple(float(np.percentile(joined, p)) for p in (100 - percentile, percentile))
    actual = shared_clim(arrays, symmetric=symmetric, clip_percentile=percentile)
    assert actual == expected
    np.testing.assert_array_equal(joined, np.concatenate([a.ravel() for a in arrays]))


@pytest.mark.parametrize("percentile", [99, 100])
def test_degenerate_and_extreme_limits(percentile):
    zeros = np.zeros((7, 121), dtype=np.int16)
    sparse = zeros.copy()
    sparse[-1, -1] = np.iinfo(np.int16).min
    for source, symmetric, expected in [
        (zeros, True, (-1, 1)),
        (zeros + 50, False, (49.5, 50.5)),
        (sparse, True, (-32768, 32768)),
        (sparse, False, (-32768, 0)),
    ]:
        assert pick_clim(source, symmetric=symmetric, clip_percentile=percentile) == expected
        assert (
            shared_clim([source, source], symmetric=symmetric, clip_percentile=percentile)
            == expected
        )
    with pytest.raises(ValueError, match="percentile"):
        shared_clim([zeros, zeros + 1], symmetric=False, clip_percentile=49)


@pytest.mark.parametrize("mode", ["signed", "absolute", "relative"])
def test_error_fields_use_float64_before_subtraction(mode):
    reference, predicted, *_ = _panels()
    expected = predicted.astype(float) - reference.astype(float)
    if mode == "absolute":
        expected = abs(expected)
    elif mode == "relative":
        expected /= np.maximum(abs(reference.astype(float)), 1e-10)
    actual = error_values(predicted, reference, mode)
    assert actual.dtype == np.float64
    np.testing.assert_array_equal(actual, expected)
    assert not np.shares_memory(actual, predicted) and not np.shares_memory(actual, reference)


def test_metrics_use_every_uncapped_sample_and_handle_mixed_types():
    arrays = _panels()
    arrays[2] = (arrays[2] * 10_000).astype(">i2")
    rows = differences(arrays, ["R", "P1", "P2", "P3"], "Pa")
    assert json.loads(json.dumps(rows, allow_nan=False)) == rows
    reference = arrays[0].astype(float)
    for i, (predicted, row) in enumerate(zip(arrays[1:], rows, strict=True), start=1):
        delta = predicted.astype(float) - reference
        expected = {
            "rmse": np.sqrt(np.mean(delta**2)),
            "mae": np.mean(abs(delta)),
            "max_abs": np.max(abs(delta)),
            "bias": np.mean(delta),
            "relative_l2": np.sqrt(np.sum(delta**2) / np.sum(reference**2)),
        }
        assert row["unit"] == "Pa"
        assert (row["method"], row["reference"]) == (f"P{i}", "R")
        for key, value in expected.items():
            assert row[key] == pytest.approx(value, rel=1e-13, abs=1e-14)


def test_metrics_do_not_overflow_input_dtype_or_broadcast():
    ref = np.array([-32768, 0, 32767], dtype=np.int16)
    pred = np.array([32767, 0, -32768], dtype=np.int16)
    with np.errstate(over="raise"):
        row = differences([ref, pred], ["R", "P"], "m/s")[0]
        assert row["max_abs"] == 65535
        assert row["bias"] == 0
        assert row["mae"] == 2 * 65535 / 3
        assert row["rmse"] == math.sqrt(2 * 65535**2 / 3)
        large = np.array([1e23, 1e23], dtype=np.float32)
        assert differences([large, -large], ["R", "P"], "Pa")[0]["relative_l2"] == 2.0
        zero = differences([ref * 0, pred], ["R", "P"], "Pa")[0]
        assert zero["relative_l2"] is None
    with pytest.raises(ValueError, match="形状"):
        differences([ref, pred[:1]], ["R", "P"], "Pa")
    with pytest.raises(DataValidationError, match="广播"):
        error_values(pred, ref[:1], "signed")


def test_paper_profile_and_error_page_follow_the_full_precision_reference():
    cfg = dict(
        figure="multi_method_comparison",
        title="Comparison",
        methods=["R", "P"],
        palette="RdBu_r",
        field="pressure",
        vertical="time",
        sampling=dict(dx=0.1, dy=0.002, x0=-0.2, y0=0.1, order="xy"),
        width=7,
        dpi=300,
        percentile=97,
        error_mode="signed",
        residuals="relative",
        profile_at=0.104,
        skip=1,
        gain=1,
    )
    reference = np.linspace(-0.6, 0.75, 60, dtype=np.float32).reshape(6, 10)
    prediction = np.full_like(reference, 2.5)
    delta = prediction.astype(float) - reference.astype(float)
    relative = delta / np.maximum(abs(reference.astype(float)), 1e-10)
    with style():
        fig, report, attachments = draw(cfg, [reference.T, prediction.T])
    try:
        for page in (fig, attachments["residuals"]):
            assert sum(hasattr(ax, "_colorbar") for ax in page.axes) == 1
            assert all(ax.yaxis_inverted() for ax in page.axes if ax.images)
        limit = np.percentile(abs(np.stack([prediction, reference]).astype(float)), 97)
        assert {im.get_clim() for ax in fig.axes for im in ax.images} == {(-limit, limit)}
        image = next(im for ax in attachments["residuals"].axes for im in ax.images)
        np.testing.assert_array_equal(image.get_array(), relative)
        error_limit = np.percentile(abs(relative), 97)
        assert image.get_clim() == (-error_limit, error_limit)
        np.testing.assert_array_equal(attachments["profile"][2][-1], delta[2])
        assert report["metadata"]["metrics"][0]["unit"] == "Pa"
    finally:
        for figure in (fig, attachments["residuals"], attachments["profile"][0]):
            plt.close(figure)


def _peak_bytes(action):
    tracemalloc.start()
    try:
        result = action()
        peak = tracemalloc.get_traced_memory()[1]
        assert result is not None
        return peak
    finally:
        tracemalloc.stop()


def test_allocation_budget_excludes_readonly_sources():
    if tracemalloc.is_tracing():
        pytest.skip("Do not interrupt an existing allocation trace")
    arrays = _panels()
    panel = arrays[0].size * np.dtype(float).itemsize
    mib = 1 << 20
    # A single full-precision scratch array is sufficient for all percentiles.
    for symmetric in (True, False):
        assert _peak_bytes(lambda s=symmetric: shared_clim(arrays, symmetric=s)) < 4 * panel + mib
    assert _peak_bytes(lambda: shared_clim(arrays, symmetric=True, clip_percentile=100)) < mib
    # A relative map needs one result and a bounded denominator. Metrics only
    # need a work block regardless of the number of panels or their strides.
    assert _peak_bytes(lambda: error_values(arrays[1], arrays[0], "relative")) < panel + 3 * mib
    assert _peak_bytes(lambda: differences(arrays, ["R", "A", "B", "C"], "Pa")) < 3 * mib
