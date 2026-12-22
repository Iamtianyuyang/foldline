import matplotlib.pyplot as plt
import numpy as np
import pytest

from geophysics_forward_plotting import FigureTask, PlottingAgent
from geophysics_forward_plotting.backend import cigvis_backend
from geophysics_forward_plotting.core.exceptions import DataValidationError
from geophysics_forward_plotting.core.models import DataContext
from geophysics_forward_plotting.skills.review.figure_review_skill import FigureReviewSkill


def draw(kind, *arrays, **options):
    task = FigureTask(kind, export_formats=(), dpi=100, **options)
    return PlottingAgent().run(task, DataContext(raw_data=arrays))


def test_signed_relative_and_zero_reference():
    result = draw(
        "error_map",
        np.array([[2, 1], [0, 2]]),
        np.array([[-2, 0], [4, 3]]),
        dx=0.02,
        dz=0.01,
        parameters={"error_mode": "relative"},
    )
    image = result.figure.axes[0].images[0]
    np.testing.assert_allclose(image.get_array(), [[2, 1e10], [-1, -1 / 3]])
    lo, hi = image.get_clim()
    assert lo == -hi < 0
    assert "1e-10" in result.metadata["formula"]
    image.set_clim(0, hi)
    assert any("symmetric" in m for m in FigureReviewSkill().review(result))
    plt.close(result.figure)


def test_temporal_comparison_centres_and_shared_colorbar(monkeypatch):
    monkeypatch.setattr(cigvis_backend, "_CIGVIS_AVAILABLE", False)
    result = draw(
        "multi_method_comparison",
        np.ones((4, 6)),
        -2 * np.ones((4, 6)),
        dx=0.5,
        dt=0.01,
        x0=-1,
        t0=1.5,
        z0=10,
        parameters={"data_layout": "nt_nx"},
    )
    assert len(result.figure.axes) == 3
    for ax in result.figure.axes[:2]:
        im = ax.images[0]
        assert im.get_clim() == (-2.0, 2.0)
        np.testing.assert_allclose(im.get_extent(), [-1.25, 1.75, 1.535, 1.495])
        assert ax.get_ylabel() == "Time (s)"
    result.figure.axes[-1].remove()
    assert any("shared colorbar" in m for m in FigureReviewSkill().review(result))
    plt.close(result.figure)


@pytest.mark.parametrize("kind", ["multi_method_comparison", "error_map"])
def test_no_broadcast_or_nonfinite(kind):
    with pytest.raises(DataValidationError, match="形状"):
        draw(kind, np.ones((4, 1)), np.ones((4, 2)))
    with pytest.raises(DataValidationError, match="NaN"):
        draw(kind, np.ones((1, 2)), np.array([[1, np.nan]]))


def test_speedup_must_name_baseline():
    with pytest.raises(DataValidationError, match="baseline"):
        draw("performance", parameters=dict(categories=["a"], values=[2], metric_label="Speedup"))
