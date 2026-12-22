"""Analytical figures for tables with explicit physical columns."""

from __future__ import annotations

import numpy as np
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator

from geophysics_forward_plotting import FigureResult

from .spectra import autocorrelation, one_sided

BLUE, ORANGE, TEAL, INK = "#265ca1", "#cc5525", "#087d73", "#213854"


def _line(ax, x, y, label=None, index=0, points=False):
    return ax.plot(
        x,
        y,
        color=(BLUE, ORANGE, TEAL)[index],
        lw=1.35,
        ls=["-", "--", "-."][index],
        marker=("o", "s", "^")[index] if points else None,
        ms=3.6,
        markerfacecolor="white",
        label=label,
    )


def _scatter(fig, ax, x, y, c, task, size=18):
    points = ax.scatter(
        x,
        y,
        c=c,
        cmap=task.parameters["cmap"],
        s=size,
        alpha=0.91,
        edgecolors="white",
        linewidths=0.3,
        rasterized=len(x) > 2000,
    )
    fig.colorbar(points, ax=ax, pad=0.025, label=task.colorbar_label, aspect=24)


def _create(task, key):
    opts = dict(figsize=task.figure_size, dpi=task.dpi, layout="constrained")
    if key in ("well_logs", "impedance", "performance"):
        n = 3 if key == "well_logs" else 2
        fig, axes = plt.subplots(1, n, **opts)
    elif key in ("mt_response", "gravity_profile", "scaling"):
        fig, axes = plt.subplots(2, 1, height_ratios=[1.6, 1], **opts)
    else:
        fig = plt.figure(**opts)
        axes = [fig.add_subplot(projection="polar" if key == "azimuth_rose" else None)]
    if task.title:
        fig.suptitle(task.title)
    for ax in axes:
        ax.grid(True, alpha=0.26, ls="--", lw=0.55)
        ax.set_axisbelow(True)
        if ax.name != "polar":
            ax.spines[["top", "right"]].set_visible(False)
    return fig, axes


def _log_panels(axes, key, columns, labels, meta):
    z = columns[0]
    if key == "well_logs":
        series = columns[1:]
        names = labels[1:]
    else:
        impedance = columns[1] * columns[2]
        reflection = np.diff(impedance) / (impedance[1:] + impedance[:-1])
        series = [impedance, reflection]
        names = ["Impedance (MRayl)", "Reflection coefficient (1)"]
    for i, (ax, values, label) in enumerate(zip(axes, series, names, strict=True)):
        y = z if len(values) == len(z) else (z[1:] + z[:-1]) / 2
        color = [TEAL, ORANGE, BLUE][i]
        ax.plot(values, y, color=color, lw=0.95)
        ax.fill_betweenx(
            y,
            values,
            values.min() if key == "well_logs" else np.mean(values),
            color=color,
            alpha=0.1,
        )
        ax.set(xlabel=label, ylabel=labels[0], ylim=(z[-1], z[0]))
        ax.xaxis.set_major_locator(MaxNLocator(4))
    meta["expected_y_direction"] = "down"


def _performance(axes, task, t, meta):
    names = task.method_names
    ratio = t[0] / t
    baseline = names[0]
    for i, (ax, values, label) in enumerate(
        zip(axes, [t, ratio], ["Runtime (s)", "Speedup (×)"], strict=True)
    ):
        ax.grid(False)
        ax.grid(axis="x", alpha=0.25, ls="--")
        bars = ax.barh(
            names, values, color=[INK] + [BLUE if not i else TEAL] * (len(names) - 1), height=0.58
        )
        ax.bar_label(bars, fmt="%.3g", padding=4, fontsize=9)
        ax.set(xlim=(0, max(values) * 1.42), xlabel=label, ylabel="Method")
        ax.invert_yaxis()
    axes[1].axvline(1, ls=":", color=ORANGE)
    axes[1].figure.supxlabel(
        f"Baseline: {baseline}    ·    Speedup = baseline time / method time", fontsize=10
    )
    meta.update(baseline=baseline, speedup=ratio.tolist())


def chart(task, spec, a):
    key = spec["id"]
    fig, axes = _create(task, key)
    ax = axes[0]
    labels = spec["columns"]
    cols = a.T
    x = cols[0]
    y = cols[1] if len(cols) > 1 else None
    meta = {}
    ax.set(xlabel=task.x_label, ylabel=task.y_label)
    if key in ("amplitude_spectrum", "autocorrelation"):
        dt = (x[-1] - x[0]) / (len(x) - 1)
        calc = one_sided if key == "amplitude_spectrum" else autocorrelation
        freq, vals = calc(y, dt)
        _line(ax, freq, vals)
        ax.fill_between(freq, vals, 0, color=BLUE, alpha=0.15)
        ax.set_xlim(0, freq[-1])
        if key == "amplitude_spectrum":
            meta["peak_hz"] = float(freq[vals.argmax()])
    elif key in ("travel_time", "dispersion", "convergence"):
        for i in range(2):
            name = task.method_names[i] if key == "convergence" else labels[i + 1].split(" (")[0]
            _line(ax, x, cols[i + 1], name, i, points=len(x) <= 50)
        ax.legend()
        if key == "convergence":
            ax.set_yscale("log")
    elif key == "mt_response":
        ax.set(xscale="log", yscale="log")
        axes[1].set(xscale="log", xlabel=labels[0], ylabel=labels[2])
        _line(ax, x, y, points=True)
        _line(axes[1], x, cols[2], index=1, points=True)
    elif key in ("tem_decay", "dc_sounding", "accuracy_cost"):
        ax.set(xscale="log", yscale="log")
        _line(ax, x, y, points=True)
    elif key == "gravity_profile":
        _line(ax, x, y, "Observed", points=True)
        _line(ax, x, cols[2], "Predicted", 1)
        ax.legend()
        sub = axes[1]
        sub.set(xlabel=labels[0], ylabel="Residual (mGal)")
        sub.axhline(0, lw=0.7, color=INK)
        _line(sub, x, cols[2] - y, index=2)
    elif key == "epicenters":
        _scatter(fig, ax, x, y, cols[2], task, 7 + 22 * (cols[3] - cols[3].min()) ** 2)
        for mag in (cols[3].min(), cols[3].max()):
            ax.scatter(
                [],
                [],
                s=7 + 22 * (mag - cols[3].min()) ** 2,
                facecolor="none",
                edgecolor=INK,
                label=f"Mw {mag:g}",
            )
        ax.legend(fontsize=8, loc="upper left", frameon=True)
        ax.set_aspect("equal", adjustable="box")
    elif key in ("velocity_density", "hypocenters"):
        _scatter(fig, ax, x, y, cols[2], task, 23)
        if key == "hypocenters":
            ax.invert_yaxis()
            meta["expected_y_direction"] = "down"
    elif key == "magnitude_frequency":
        mags, counts = np.unique(x, return_counts=True)
        cumulative = np.cumsum(counts[::-1])[::-1]
        ax.step(mags, cumulative, where="pre", color=BLUE)
        ax.scatter(mags, cumulative, color=TEAL, s=15, rasterized=len(x) > 2000)
        ax.set_yscale("log")
        meta["event_count"] = len(x)
    elif key == "magnitude_time":
        ax.vlines(x, y.min() - 0.12, y, color=TEAL, lw=0.58, alpha=0.5, rasterized=len(x) > 2000)
        ax.scatter(x, y, color=BLUE, s=9, rasterized=len(x) > 2000)
    elif key in ("well_logs", "impedance"):
        _log_panels(axes, key, cols, labels, meta)
    elif key in ("porosity_histogram", "residual_histogram"):
        vals = x if key == "porosity_histogram" else y - x
        ax.hist(
            vals,
            bins=min(65, max(6, int(np.sqrt(len(vals))))),
            color=TEAL,
            edgecolor="white",
            linewidth=0.75,
        )
        if key == "porosity_histogram":
            center = float(np.median(vals))
            label = f"Median = {center:.2f}%"
            meta["median_percent"] = center
        else:
            center = float(vals.mean())
            label = f"Mean = {center:.2f} ms, SD = {np.std(vals):.2f} ms"
            meta.update(mean_ms=center, sd_ms=float(np.std(vals)))
        ax.axvline(center, color=ORANGE, ls="--", label=label)
        ax.legend()
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    elif key == "gnss_vectors":
        vx, vy = cols[2:]
        speed = np.hypot(vx, vy)
        size = max(np.ptp(x), np.ptp(y))
        if speed.max() <= 0 or size <= 0:
            raise ValueError("矢量图至少需要两个站点和一个非零速度")
        ref = 10.0 ** np.floor(np.log10(speed.max()))
        quiver = ax.quiver(
            x,
            y,
            vx,
            vy,
            speed,
            angles="xy",
            scale_units="xy",
            scale=12 * speed.max() / size,
            cmap=task.parameters["cmap"],
            width=0.0045,
            pivot="mid",
        )
        ax.margins(0.13)
        ax.set_aspect("equal", adjustable="box")
        ax.set_ylim(ax.get_ylim()[0], ax.get_ylim()[1] + size * 0.13)
        ax.quiverkey(quiver, 0.14, 0.92, ref, f"{ref:g} mm/yr", labelpos="E", color=INK)
        fig.colorbar(quiver, ax=ax, label=task.colorbar_label, pad=0.025)
        meta["key_mm_year"] = ref
    elif key == "survey_geometry":
        for i, name in enumerate(["Receiver", "Source"]):
            m = cols[2] == i
            ax.scatter(
                x[m], y[m], s=[18, 62][i], marker=["v", "*"][i], color=[TEAL, ORANGE][i], label=name
            )
        ax.set_aspect("equal", adjustable="box")
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1), ncol=2)
    elif key == "azimuth_rose":
        angles = np.arange(0, 361, 15)
        counts = np.histogram(x % 360, angles)[0]
        ax.set_theta_zero_location("N")
        ax.set_theta_direction(-1)
        ax.bar(
            np.deg2rad(angles[:-1] + 7.5),
            counts,
            width=np.deg2rad(14),
            color=TEAL,
            edgecolor="#07515a",
            lw=0.6,
            alpha=0.88,
        )
        ax.yaxis.set_major_locator(MaxNLocator(3, integer=True, min_n_ticks=1, prune="lower"))
        ax.tick_params(axis="x", pad=8)
        ax.set_rlabel_position(112.5)
        ax.set_ylabel("Frequency (count)", labelpad=28)
        meta["bin_counts"] = counts.tolist()
    elif key == "displacement":
        ax.fill_between(x, y - cols[2], y + cols[2], color=BLUE, alpha=0.18, label="±1 SD")
        _line(ax, x, y, "Displacement")
        ax.legend()
    elif key == "observed_predicted":
        limits = [a.min(), a.max()]
        rmse = float(np.sqrt(np.mean((y - x) ** 2)))
        ax.scatter(x, y, s=18, color=TEAL, alpha=0.68, rasterized=len(x) > 2000)
        ax.plot(limits, limits, "--", lw=1.2, color=ORANGE, label=f"1:1    RMSE = {rmse:.3g} m/s")
        ax.set_aspect("equal", adjustable="box")
        ax.legend()
        meta["rmse_m_s"] = rmse
    elif key == "uncertainty":
        ax.fill_betweenx(x, y, cols[3], color=BLUE, alpha=0.19, label="P05–P95")
        _line(ax, cols[2], x, "Median")
        ax.invert_yaxis()
        ax.legend()
        meta["expected_y_direction"] = "down"
    elif key == "l_curve":
        ax.set(xscale="log", yscale="log")
        ax.plot(x, y, color=INK, lw=0.8)
        _scatter(fig, ax, x, y, np.log10(cols[2]), task, 38)
    elif key == "performance":
        _performance(axes, task, x, meta)
    elif key == "scaling":
        ideal = x / x[0]
        speedup = y[0] / y
        _line(ax, x, ideal, "Ideal", 1)
        _line(ax, x, speedup, "Measured", points=True)
        ax.legend()
        sub = axes[1]
        sub.set(xlabel=labels[0], ylabel="Efficiency (%)")
        _line(sub, x, 100 * speedup / ideal, index=2, points=True)
        for panel in axes:
            panel.set_xscale("log", base=2)
            panel.set_xticks(
                x if len(x) < 12 else x[:: len(x) // 8],
                [f"{n:g}" for n in (x if len(x) < 12 else x[:: len(x) // 8])],
            )
        fig.supxlabel(f"Baseline: {x[0]:g} workers, {y[0]:g} s", fontsize=10)
        meta.update(baseline_workers=int(x[0]), baseline_time_s=float(y[0]))
    else:
        raise ValueError(f"未知统计图型 {key}")
    return FigureResult(figure=fig, metadata=meta)
