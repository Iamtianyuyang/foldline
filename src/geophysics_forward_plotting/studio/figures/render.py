"""One convention-checked path from normalized studio requests to artists."""

from __future__ import annotations

from functools import lru_cache

import matplotlib as mpl
from matplotlib import font_manager
from matplotlib.text import Text

from geophysics_forward_plotting import FigureTask
from geophysics_forward_plotting.agent.review import run_review
from geophysics_forward_plotting.core.enums import TaskType
from geophysics_forward_plotting.skills.analysis.error_map_skill import ERROR_FORMULAS, error_values

from ..datasets.data import CATALOG, PAIRS, prepare, require
from .charts import chart
from .comparison import UNITS, analyze, panel_table, window
from .sections import section

LABELS = {
    "seismic_time_slice": ("X (km)", "Y (km)"),
    "gravity_profile": ("Distance (km)", "Gravity (mGal)"),
    "autocorrelation": ("Lag (s)", "Correlation (1)"),
    "amplitude_spectrum": ("Frequency (Hz)", "Amplitude (a.u.)"),
    "time_frequency": ("Time (s)", "Frequency (Hz)"),
    "fk_spectrum": ("Wavenumber (cycles/km)", "Frequency (Hz)"),
    "dispersion": ("Frequency (Hz)", "Phase velocity (km/s)"),
    "travel_time": ("Distance (km)", "Travel time (s)"),
    "convergence": ("Iteration (count)", "Objective (1)"),
    "magnitude_frequency": ("Threshold (Mw)", "Cumulative events (count)"),
    "porosity_histogram": ("Porosity (%)", "Samples (count)"),
    "residual_histogram": ("Residual (ms)", "Samples (count)"),
    "azimuth_rose": ("Azimuth (°)", "Frequency (count)"),
    "uncertainty": ("Velocity (m/s)", "Depth (km)"),
    "performance": ("Runtime (s)", "Method"),
    "scaling": ("Workers (count)", "Speedup (×)"),
}
MULTI = {
    "well_logs",
    "impedance",
    "mt_response",
    "gravity_profile",
    "scaling",
    "performance",
    "multi_method_comparison",
}


@lru_cache(maxsize=1)
def fonts():
    available = set(font_manager.get_font_names())
    return [
        f
        for f in [
            "Times New Roman",
            "STIXGeneral",
            "DejaVu Sans",
            "Noto Serif CJK SC",
            "Microsoft YaHei",
            "SimSun",
            "Noto Sans CJK SC",
        ]
        if f in available
    ]


def style():
    return mpl.rc_context(
        {
            "font.family": fonts(),
            "font.size": 10,
            "mathtext.fontset": "stix",
            "text.usetex": False,
            "text.parse_math": False,
            "figure.dpi": 130,
            "figure.constrained_layout.use": True,
            "axes.labelsize": 11,
            "pdf.fonttype": 42,
            "svg.fonttype": "path",
            "figure.titlesize": 14,
            "legend.fontsize": 9,
            "legend.frameon": False,
            "axes.linewidth": 0.7,
            "xtick.direction": "in",
            "ytick.direction": "in",
            "axes.edgecolor": "#243448",
            "axes.labelcolor": "#172739",
            "text.color": "#172739",
            "axes.titlesize": 13,
            "savefig.facecolor": "white",
            "savefig.bbox": "standard",
        }
    )


def make_task(spec, cfg):
    key = spec["id"]
    layout = spec["layout"]
    temporal = cfg["vertical"] == "time"
    s = cfg.get("sampling") or {}
    xy = ("Distance (km)", "Time (s)" if temporal else "Depth (km)")
    if layout == "table":
        xy = tuple(spec["columns"][:2])
    elif layout == "map":
        xy = ("East (km)", "North (km)")
    elif key in ("shot_record", "wiggle"):
        xy = ("Offset (km)", "Time (s)")
    elif key == "seismic_section":
        xy = ("Distance (km)", "Two-way time (s)")
    xlabel, ylabel = LABELS.get(key, xy)
    field = cfg.get("field") or "amplitude"
    unit = {"velocity": "m/s", "pressure": "Pa", "amplitude": "a.u."}[field]
    quantity = spec["quantity"]
    signed = spec["signed"]
    if key in PAIRS | {"shot_record", "wavefield_snapshot", "seismic_section"}:
        if key == "error_map":
            mode = cfg["error_mode"]
            signed = mode != "absolute"
            quantity = (
                "Relative error (1)" if mode == "relative" else f"{mode.title()} error ({unit})"
            )
        else:
            signed = field != "velocity"
            quantity = f"{field.title()} ({unit})"
    category = {"seismic_section": "shot_record", "ip_section": "velocity_model"}.get(key, key)
    category = category if category in TaskType._value2member_map_ else "research"
    width = cfg["width"]
    height = max(2.8, width * 0.655)
    if key in MULTI:
        height = 5.7 if key != "multi_method_comparison" or len(cfg["methods"]) > 2 else 3.45
    elif key == "azimuth_rose":
        height = width
    elif key == "error_map":
        height += 0.38
    return FigureTask(
        task_type=category,
        title=cfg["title"],
        x_label=xlabel,
        y_label=ylabel,
        colorbar_label=quantity or None,
        symmetric_clim=signed,
        clip_percentile=cfg["percentile"],
        dx=s.get("dx"),
        dt=s.get("dy") if temporal else None,
        dz=None if temporal else s.get("dy"),
        x0=s.get("x0", 0),
        z0=s.get("y0", 0) if not temporal else 0,
        t0=s.get("y0", 0) if temporal else 0,
        figure_size=(width, height),
        method_names=cfg["methods"],
        dpi=cfg["dpi"],
        export_formats=(),
        parameters={
            "data_layout": "nt_nx" if temporal else "nz_nx",
            "cmap": cfg["palette"],
            "skip": cfg["skip"],
            "gain": cfg["gain"],
            "error_mode": cfg["error_mode"],
        },
    )


# Screen previews need enough detail for the large canvas and its focus mode.
# Keep archive previews and the axes measurement pass at their original density.
SCREEN_DPI = 240
PREVIEW_DPI = 150


def review_and_measure(task, result, spec):
    fig = result.figure
    if fig.get_layout_engine() is None:
        fig.set_layout_engine("constrained")
    for text in fig.findobj(Text):
        text.set_fontfamily(fonts())
    # Input titles and method names stay plain text. Only renderer-generated
    # numeric log ticks can contain Matplotlib's exponent markup.
    fig.set_dpi(PREVIEW_DPI)
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            if axis.get_scale() == "log":
                for tick in [*axis.get_major_ticks(), *axis.get_minor_ticks()]:
                    tick.label1.set_parse_math(True)
                    tick.label2.set_parse_math(True)
    fig.canvas.draw()
    # A second layout pass at save time moves equal-aspect maps relative to
    # the axes reported to the pointer readout. Freeze the reviewed layout.
    fig.set_layout_engine("none")
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            if axis.get_scale() == "log":
                require(
                    all(
                        t.get_parse_math() or r"\mathdefault" not in t.get_text()
                        for t in axis.get_ticklabels()
                    ),
                    "对数刻度排版异常",
                )
    messages = run_review(task, result)
    errors = [m for m in messages if m.startswith("ERROR")]
    require(not errors, " ".join(errors))
    axes = []
    renderer = fig.canvas.get_renderer()
    for ax in fig.axes:
        if (
            not ax.get_visible()
            or getattr(ax, "_colorbar", None) is not None
            or ax.get_label() == "numeric-summary"
        ):
            continue
        for labels in (ax.get_xticklabels(), ax.get_yticklabels()):
            require(any(t.get_text().strip() for t in labels), "物理坐标缺少可读刻度值")
        pos = ax.get_position()
        row = dict(
            x=ax.get_xlabel(),
            y=ax.get_ylabel(),
            xlabel_scale=ax.get_xscale(),
            ylabel_scale=ax.get_yscale(),
            xlim=list(ax.get_xlim()),
            ylim=list(ax.get_ylim()),
            bounds=[pos.x0, 1 - pos.y1, pos.width, pos.height],
            polar=ax.name == "polar",
        )
        if ax.images:
            image = ax.images[0]
            row.update(
                clim=list(image.get_clim()),
                cmap=image.get_cmap().name,
                shape=list(image.get_array().shape),
            )
        if ax.get_title():
            row["panel"] = ax.get_title()
        axes.append(row)
    for t in fig.findobj(Text):
        if not t.get_visible() or not t.get_text():
            continue
        # Tick locators also yield invisible out-of-domain labels. Check page titles
        # and axis labels, not these extra ticks.
        if t in [fig._suptitle, fig._supxlabel] or any(
            t in (ax.title, ax.xaxis.label, ax.yaxis.label) for ax in fig.axes
        ):
            box = t.get_window_extent(renderer)
            require(
                box.x0 >= -1
                and box.x1 <= fig.bbox.width + 1
                and box.y0 >= -1
                and box.y1 <= fig.bbox.height + 1,
                "标签超出页面，请缩短标题或改用更宽的版面",
            )
    meta = result.metadata
    checks = ["数值有效", "物理坐标与单位", "图件边界"]
    if meta.get("expected_y_direction") == "down":
        checks.append("深度或时间向下")
    if meta.get("symmetric_clim"):
        checks.append("正负色限对称")
    if meta.get("shared_clim"):
        checks.append("全局色限与单一色条")
    if spec["quantity"] and spec["palette"]:
        require(
            any(
                getattr(ax, "_colorbar", None) is not None and (ax.get_ylabel() or ax.get_xlabel())
                for ax in fig.axes
            ),
            "缺少带单位的色条",
        )
        checks.append("色条标注")
    return dict(
        axes=axes,
        checks=checks,
        warnings=messages,
        quantity=task.colorbar_label,
        metadata=meta,
        figure_size=list(task.figure_size),
    )


def residual_page(config, arrays, names, metrics):
    """A separate paper page. Residuals never share the range of the original panels."""
    mode = config["residuals"]
    signed = mode != "absolute"
    one = len(arrays) == 2
    spec = CATALOG["error_map" if one else "multi_method_comparison"]
    baseline = names[0]
    title = f"{mode.title()} error vs {baseline}"
    cfg = dict(
        config,
        figure=spec["id"],
        palette="RdBu_r" if signed else "viridis",
        title=f"{names[1]} vs {baseline}" if one else title,
        methods=[] if one else names[1:],
        error_mode=mode,
    )
    task = make_task(spec, cfg)
    task.symmetric_clim = signed
    unit = UNITS[config["field"]]
    task.colorbar_label = (
        "Relative error (1)" if mode == "relative" else f"{mode.title()} error ({unit})"
    )
    values = arrays[::-1] if one else tuple(error_values(a, arrays[0], mode) for a in arrays[1:])
    result = section(task, spec, values, cfg)
    if len(values) == 3:
        panel_table(result.figure, metrics, first=0)
    result.figure.supxlabel(ERROR_FORMULAS[mode], fontsize=10)
    result.metadata.update(
        reference=baseline,
        error_mode=mode,
        formula=ERROR_FORMULAS[mode],
        methods=names[1:],
    )
    return result.figure, review_and_measure(task, result, spec)


def draw(config, arrays, sources=()):
    spec = CATALOG[config["figure"]]
    key = spec["id"]
    arrays = prepare(config, spec, arrays, sources)
    if key in PAIRS:
        config, arrays, x, y, values, names = window(config, arrays)
    task = make_task(spec, config)
    if spec["layout"] != "table" or key == "time_frequency":
        result = section(task, spec, arrays, config)
    else:
        result = chart(task, spec, arrays[0])
    if limits := config.get("clim"):
        for ax in result.figure.axes:
            for image in ax.images:
                image.set_clim(*limits)
                require(list(image.get_clim()) == list(limits), "无法应用指定色限")
        result.metadata["fixed_clim"] = limits
    attachments = {}
    if key in PAIRS:
        if profile := analyze(result, config, x, y, values, names):
            attachments["profile"] = profile
        metrics = result.metadata["metrics"]
        if len(arrays) == 3:
            panel_table(result.figure, metrics, first=1)
        if config.get("residuals"):
            page, info = residual_page(config, arrays, names, metrics)
            attachments["residuals"] = page
            result.metadata["residuals"] = info
    report = review_and_measure(task, result, spec)
    if "residuals" in attachments:
        report["checks"].append("残差组图单独审查")
        report["warnings"].extend(info["warnings"])
    return result.figure, report, attachments
