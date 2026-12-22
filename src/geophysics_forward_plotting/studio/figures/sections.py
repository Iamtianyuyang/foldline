"""CIGVis-first sections, surveyed fields and spectral images."""

from __future__ import annotations

import numpy as np
from matplotlib import pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.ticker import AutoLocator, ScalarFormatter

from geophysics_forward_plotting import FigureResult, PlottingAgent
from geophysics_forward_plotting.backend import cigvis_backend
from geophysics_forward_plotting.core.models import DataContext
from geophysics_forward_plotting.utils.axes import extent_from_task, make_axis
from geophysics_forward_plotting.utils.colors import pick_clim

from .spectra import fk, spectrogram

CORE = {
    "velocity_model",
    "wavefield_snapshot",
    "shot_record",
    "wiggle",
    "seismic_section",
    "multi_method_comparison",
    "error_map",
    "ip_section",
}


def physical_image(image, extent, downward=True):
    """Keep pixel coordinates and the readout in one physical coordinate system.

    CIGVis may format index-space ticks even when it has been given physical
    sampling. Do this only for unannotated studio rasters, after the backend call.
    """
    ax = image.axes
    image.origin = "upper"
    image.set_extent(extent)
    ax.set_xlim(extent[:2])
    ax.set_ylim(extent[2:] if downward else extent[2:][::-1])
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_locator(AutoLocator())
        axis.set_major_formatter(ScalarFormatter(useOffset=False))
    image.set_interpolation("nearest")


def section(task, spec, arrays, config):
    key = spec["id"]
    if key in CORE:
        result = PlottingAgent(auto_review=False).run(task, DataContext(raw_data=arrays))
        s = config["sampling"]
        ny, nx = arrays[0].shape
        ext = extent_from_task(nx=nx, ny=ny, dx=s["dx"], dy=s["dy"], x0=s["x0"], y0=s["y0"])
        for ax in result.figure.axes:
            if key == "error_map" and not task.title:
                ax.set_title("")
            for im in ax.images:
                physical_image(im, ext)
        return result

    metadata = {}
    a = arrays[0]
    s = config.get("sampling")
    if key == "time_frequency":
        xs, ys, grid, n = spectrogram(*a.T)
        metadata.update(window_samples=n, hop_samples=n // 4)
    elif key == "fk_spectrum":
        xs, ys, grid = fk(a, s["dx"], s["dy"])
    else:
        grid = a
        if key == "horizontal_gradient":
            grid = np.hypot(*np.gradient(a, s["dy"], s["dx"]))
        xs = make_axis(a.shape[1], s["dx"], s["x0"])
        ys = make_axis(a.shape[0], s["dy"], s["y0"])
    downward = spec["layout"] == "depth"
    ext = extent_from_task(
        nx=len(xs), ny=len(ys), dx=xs[1] - xs[0], dy=ys[1] - ys[0], x0=xs[0], y0=ys[0]
    )
    if key in ("time_frequency", "fk_spectrum"):
        limits = (-80.0, 0.0)
    else:
        limits = pick_clim(grid, symmetric=spec["signed"], clip_percentile=task.clip_percentile)
    # Keep the colorbar aligned with the equal-aspect time slice at all paper widths.
    layout = "compressed" if key == "seismic_time_slice" else "constrained"
    fig, ax = plt.subplots(figsize=task.figure_size, dpi=task.dpi, layout=layout)
    im = cigvis_backend.plot2d_on_axes(
        grid,
        ax=ax,
        extent=ext,
        xsample=xs,
        ysample=ys,
        downward=downward,
        x_label=task.x_label,
        y_label=task.y_label,
        title=task.title,
        cmap=task.parameters["cmap"],
        clim=limits,
        interpolation="nearest",
    )
    physical_image(im, ext, downward)
    if key == "resistivity_section":
        im.set_norm(LogNorm(max(limits[0], grid.min() * 0.99), limits[1]))
    if spec["layout"] == "map":
        ax.set_aspect("equal", adjustable="box")
        if key in ("gravity_anomaly", "magnetic_anomaly") and np.ptp(grid) > 0:
            # Contours are vector overlays in physical coordinates, not pixel indices.
            sy, sx = (max(1, int(np.ceil(size / 600))) for size in grid.shape)
            lines = ax.contour(
                xs[::sx],
                ys[::sy],
                grid[::sy, ::sx],
                levels=9,
                colors="#1d293a",
                linewidths=0.48,
                alpha=0.68,
            )
            ax.clabel(lines, lines.levels[1::2], fontsize=8, fmt="%g", inline=True)
    fig.colorbar(im, ax=ax, label=task.colorbar_label, pad=0.028, aspect=24)
    metadata.update(
        expected_image_shapes=[grid.shape],
        symmetric_clim=spec["signed"],
        expected_y_direction="down" if downward else "up",
    )
    return FigureResult(figure=fig, metadata=metadata)
