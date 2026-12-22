"""Region and profile analysis on the exact physical grid displayed on the page."""

from __future__ import annotations

import csv
import math

import numpy as np
from matplotlib import pyplot as plt

from geophysics_forward_plotting import FigureResult
from geophysics_forward_plotting.skills.analysis.error_map_skill import ERROR_BLOCK_SIZE
from geophysics_forward_plotting.skills.review.figure_review_skill import FigureReviewSkill
from geophysics_forward_plotting.utils.axes import make_axis
from geophysics_forward_plotting.utils.export import save_figure

from ..datasets.data import require

UNITS = {"velocity": "m/s", "pressure": "Pa", "amplitude": "a.u."}


def _window(values, lo, hi):
    step = values[1] - values[0]
    tol = min(step * 0.25, max(abs(values[0]), abs(values[-1]), 1) * 1e-12)
    require(
        lo >= values[0] - tol and hi <= values[-1] + tol,
        f"裁剪范围超出采样中心 [{values[0]:g}, {values[-1]:g}]",
    )
    first = np.searchsorted(values, lo - tol)
    last = np.searchsorted(values, hi + tol, side="right")
    require(last - first >= 2, "裁剪区域每个方向应至少覆盖两个采样点")
    return slice(first, last)


def window(cfg, arrays):
    s = cfg["sampling"]
    ny, nx = arrays[0].shape
    x = make_axis(nx, s["dx"], s["x0"])
    y = make_axis(ny, s["dy"], s["y0"])
    if region := cfg.get("region"):
        xs = _window(x, *region[:2])
        ys = _window(y, *region[2:])
        arrays = tuple(a[ys, xs] for a in arrays)
        x, y = x[xs], y[ys]
    cfg = dict(cfg, sampling=dict(s, x0=float(x[0]), y0=float(y[0])))
    if cfg["figure"] == "error_map":
        return cfg, arrays, x, y, arrays[::-1], ["Reference", "Prediction"]
    return cfg, arrays, x, y, arrays, cfg["methods"]


def _error_sums(prediction, reference, work):
    np.subtract(prediction, reference, dtype=float, out=work)
    signed = work.sum()
    np.absolute(work, out=work)
    absolute, maximum = work.sum(), work.max()
    np.square(work, out=work)
    return work.sum(), absolute, signed, maximum


def differences(arrays, names, unit):
    """Compute full-resolution metrics in float64, including on strided crops."""
    reference = arrays[0]
    count = reference.size
    require(count and all(a.shape == reference.shape for a in arrays), "比较网格应非空且形状相同")
    if len(arrays) == 1:
        return []
    # A single scratch block serves every method. Keep only per-block sums so
    # fsum can combine them accurately, including near-cancelling signed bias.
    scratch = np.empty(min(count, ERROR_BLOCK_SIZE), dtype=float)
    energy = []
    methods = [[] for _ in arrays[1:]]
    blocks = np.nditer(arrays, flags=["buffered", "external_loop"], buffersize=scratch.size)
    for ref, *predictions in blocks:
        work = scratch[: ref.size]
        energy.append(np.square(ref, dtype=float, out=work).sum())
        for rows, prediction in zip(methods, predictions, strict=True):
            rows.append(_error_sums(prediction, ref, work))

    scale = math.sqrt(math.fsum(energy) / count)
    metrics = []
    for name, rows in zip(names[1:], methods, strict=True):
        squared, absolute, signed, maxima = zip(*rows, strict=True)
        rmse = math.sqrt(math.fsum(squared) / count)
        metrics.append(
            dict(
                method=name,
                reference=names[0],
                unit=unit,
                rmse=rmse,
                mae=math.fsum(absolute) / count,
                bias=math.fsum(signed) / count,
                max_abs=float(max(maxima)),
                relative_l2=rmse / scale if scale else None,
            )
        )
    return metrics


def analyze(result, cfg, x, y, values, names):
    meta = result.metadata
    unit = UNITS[cfg["field"]]
    meta.update(
        grid_centres=[float(x[0]), float(x[-1]), float(y[0]), float(y[-1])],
        samples_per_method=len(x) * len(y),
        metrics=differences(values, names, unit),
        metrics_definition="d = P - R · MAE = mean(|d|) · RMSE = sqrt(mean(d²)) · "
        "bias = mean(d) · relative L2 = ||d||₂ / ||R||₂ (null if ||R||₂ = 0)",
    )
    target = cfg.get("profile_at")
    if target is None:
        return None
    tol = 1e-10 * cfg["sampling"]["dy"]
    require(y[0] - tol <= target <= y[-1] + tol, f"取线位置需在 {y[0]:g} 到 {y[-1]:g} 之间")
    require(len(x) <= 250000, "剖面曲线超过 25 万个样本，请先裁剪区域")
    index = int(np.argmin(np.abs(y - target)))
    at = float(y[index])
    for ax in result.figure.axes:
        if ax.images:
            ax.axhline(at, color="white", lw=1.6, alpha=0.85)
            ax.axhline(at, color="#102535", lw=0.8, ls="--")
    quantity = f"{cfg['field'].title()} ({unit})"
    lines = [np.asarray(v[index], dtype=float) for v in values]
    errors = [v - lines[0] for v in lines[1:]]
    fig, (a, b) = plt.subplots(
        2, 1, figsize=(7, 5.4), dpi=150, layout="constrained", height_ratios=[1.5, 1]
    )
    y_unit = "s" if cfg["vertical"] == "time" else "km"
    caption = "Time" if y_unit == "s" else "Depth"
    fig.suptitle(f"{caption} = {at:.7g} {y_unit}")
    for i, (name, trace) in enumerate(zip(names, lines, strict=True)):
        style = dict(
            color=["#18283a", "#cc5525", "#067c78", "#6949a5"][i],
            ls=["-", "--", "-.", ":"][i],
            lw=1.22,
            label=name,
        )
        a.plot(x, trace, **style)
        if i:
            b.plot(x, errors[i - 1], **style)
    for ax in [a, b]:
        ax.set(xlabel="Distance (km)", xlim=(x[0], x[-1]))
        ax.set_axisbelow(True)
        ax.grid(alpha=0.26, ls="--")
        ax.spines[["top", "right"]].set_visible(False)
    a.legend(loc="best", ncols=2)
    a.set_ylabel(quantity)
    limit = max(float(abs(v).max()) for v in errors) * 1.08 or 1
    b.axhline(0, color="#45576a", lw=0.65)
    b.set(ylabel=f"Residual ({unit})", ylim=(-limit, limit))
    b.set_title(f"Difference from {names[0]}", fontsize=11)
    fig.canvas.draw()
    review = FigureReviewSkill().review(FigureResult(figure=fig))
    require(not review, " ".join(review))
    meta["profile"] = dict(
        actual=at,
        requested=target,
        unit=y_unit,
        quantity=quantity,
        metrics=differences(lines, names, unit),
    )
    headers = [
        "Distance (km)",
        *(f"{name} ({unit})" for name in names),
        *(f"{name} - {names[0]} ({unit})" for name in names[1:]),
    ]
    return fig, headers, [x, *lines, *errors]


def panel_table(figure, rows, *, first):
    """Use the spare slot on a three-panel sheet to report original-field errors."""
    blank = next((ax for ax in figure.axes if not ax.get_visible()), None)
    if blank is None:
        return
    blank.set_label("numeric-summary")
    blank.set_visible(True)
    blank.set_axis_off()
    blank.text(
        0.5,
        0.88,
        "Original-field errors",
        fontsize=12,
        transform=blank.transAxes,
        ha="center",
        va="center",
    )
    data = []
    for i, row in enumerate(rows):
        values = [row[k] for k in ("rmse", "mae", "relative_l2")]
        data.append(
            [f"({chr(97 + first + i)})", *["n/a" if v is None else f"{v:.3g}" for v in values]]
        )
    table = blank.table(
        cellText=data,
        colLabels=["Panel", "RMSE", "MAE", "Rel. L2"],
        cellLoc="center",
        edges="horizontal",
        bbox=[0.01, 0.235, 0.98, 0.54],
    )
    table.set_fontsize(9.5)
    for (row, _), cell in table.get_celld().items():
        cell.set_edgecolor("#98a6b2")
        cell.set_linewidth(0.45 if row else 0.8)
        if not row:
            cell.get_text().set_weight("bold")
    blank.text(
        0.5,
        0.125,
        f"RMSE and MAE in {rows[0]['unit']}    ·    Rel. L2 (1)",
        ha="center",
        va="center",
        fontsize=9,
        transform=blank.transAxes,
    )


def save_profile(attachment, folder, cfg, export):
    fig, headers, columns = attachment
    if not export:
        fig.savefig(folder / "profile-preview.png", dpi=150)
        return []
    formats = ("png", "pdf", "svg") if cfg["svg"] else ("png", "pdf")
    paths = save_figure(fig, "profile", folder, formats, cfg["dpi"], preserve_size=True)
    with (folder / "profile.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(zip(*columns, strict=True))
    return [p.name for p in paths] + ["profile.csv"]
