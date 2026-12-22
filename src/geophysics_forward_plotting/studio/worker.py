"""One request per line on a private pipe. Stdout is reserved for IPC."""

from __future__ import annotations

import base64
import contextlib
import csv
import gc
import hashlib
import io
import json
import sys
import traceback
import warnings
from importlib.metadata import version
from pathlib import Path

import matplotlib as mpl
import numpy as np

mpl.use("Agg")
from matplotlib import pyplot as plt

from geophysics_forward_plotting import __version__
from geophysics_forward_plotting.backend.cigvis_backend import is_available
from geophysics_forward_plotting.core.exceptions import GeophysicsForwardPlottingError
from geophysics_forward_plotting.utils.colors import pick_clim
from geophysics_forward_plotting.utils.export import save_figure

from .datasets.data import (
    CATALOG,
    read,
    require,
    save_plane,
    snapshot,
    source_metadata,
    validate_values,
)
from .datasets.samples import SEED, samples
from .datasets.volumes import probe, read_plane
from .figures.comparison import save_profile
from .figures.render import PREVIEW_DPI, SCREEN_DPI, draw, style


def versions():
    return dict(
        gfp=__version__,
        python=sys.version.split()[0],
        matplotlib=mpl.__version__,
        numpy=np.__version__,
        cigvis=version("cigvis") if is_available() else None,
        figures=len(CATALOG),
    )


def example(key, folder):
    spec = CATALOG[key]
    files = []
    for i, a in enumerate(samples(spec)):
        stem = f"{key}_{i + 1}"
        if spec["layout"] == "table":
            path = folder / (stem + ".csv")
            np.savetxt(
                path,
                a,
                delimiter=",",
                header=",".join(spec["columns"]),
                comments="",
                encoding="utf-8",
                fmt="%.16g",
            )
        else:
            path = folder / (stem + ".npy")
            np.save(path, a, allow_pickle=False)
        files.append(path.name)
    return {"files": files}


def render(cfg, inputs, folder, export):
    spec = CATALOG[cfg["figure"]]
    sources = []
    if cfg["source"] == "demo":
        arrays = samples(spec, len(cfg["methods"]))
        for a in arrays:
            sources.append(
                dict(
                    synthetic=True,
                    seed=SEED,
                    shape=list(a.shape),
                    dtype=str(a.dtype),
                    minimum=float(a.min()),
                    maximum=float(a.max()),
                    sha256=hashlib.sha256(a.tobytes()).hexdigest(),
                )
            )
    else:
        arrays = []
        for entry in inputs:
            path = Path(entry["path"])
            options = entry["options"]
            if (
                path.suffix.lower() == ".su"
                and "trace_count" not in entry
                and "endian" not in options
            ):
                # SU imports from older workspaces used segyio's big-endian default.
                options = dict(options, endian="big")
            array, meta = read(path, options)
            require(meta["sha256"] == entry["sha256"], "原始文件已改变，请重新导入")
            if "volume" in entry:
                meta.update(source_metadata(entry["volume"]))
            arrays.append(array)
            sources.append(dict(meta, id=entry["id"], name=entry["name"], options=options))
    with style(), warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always", UserWarning)
        fig, report, attachments = draw(cfg, arrays, sources)
        report["input_columns"] = spec["columns"]
        report["input_note"] = spec["note"]
        files = ["preview.png"]
        fig.savefig(folder / "preview.png", dpi=PREVIEW_DPI if export else SCREEN_DPI)
        formats = ("png", "pdf", "svg") if cfg["svg"] else ("png", "pdf")
        if "profile" in attachments:
            files += save_profile(attachments["profile"], folder, cfg, export)
        if "residuals" in attachments:
            page = attachments["residuals"]
            if export:
                paths = save_figure(
                    page, "residuals", folder, formats, cfg["dpi"], preserve_size=True
                )
                files += [p.name for p in paths]
            else:
                page.savefig(folder / "residuals-preview.png", dpi=150)
        if export:
            paths = save_figure(fig, "figure", folder, formats, cfg["dpi"], preserve_size=True)
            files += [p.name for p in paths]
            if rows := report["metadata"].get("metrics"):
                with (folder / "metrics.csv").open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
                files.append("metrics.csv")
        for warning in notices:
            msg = str(warning.message)
            if "Glyph" in msg:
                raise ValueError("当前系统字体缺少所选字符，请安装相应字体或更换图题")
            if "constrained_layout not applied" in msg:
                raise ValueError("图件排版空间不足，请缩短标签或扩大版面")
            if msg not in report["warnings"] and len(report["warnings"]) < 8:
                report["warnings"].append(msg[:240])
        return dict(report, sources=sources, files=files, versions=versions())


def preview_plane(path, options, folder=None):
    """An index-space orientation check. Only the miniature is downsampled."""
    plane, volume = read_plane(path, options)
    low, high = validate_values(plane)
    ratio = min(1.0, 512 / max(plane.shape))
    axes = [np.linspace(0, n - 1, max(1, round(n * ratio)), dtype=int) for n in plane.shape]
    thumbnail = plane[np.ix_(*axes)]
    clim = pick_clim(thumbnail, symmetric=low < 0 or "trace_count" in volume)
    origin = "lower" if volume.get("data_layout") == "line_trace" else "upper"
    with io.BytesIO() as stream:
        plt.imsave(
            stream, thumbnail, format="png", cmap="gray", origin=origin, vmin=clim[0], vmax=clim[1]
        )
        image = base64.b64encode(stream.getvalue()).decode("ascii")
    reply = dict(
        image=image,
        shape=list(plane.shape),
        minimum=low,
        maximum=high,
        origin=origin,
        display_axes=volume["display_axes"],
        clim=clim,
    )
    if folder is not None:
        reply["snapshot"] = save_plane(folder, plane, volume, (low, high))
    return reply


def process(msg):
    op = msg["op"]
    if op == "doctor":
        return versions()
    if op == "inspect":
        return read(Path(msg["path"]), msg["options"])[1]
    if op == "probe":
        return probe(Path(msg["path"]))
    if op == "slice":
        if msg.get("preview"):
            folder = Path(msg["folder"]) if msg.get("folder") else None
            return preview_plane(Path(msg["path"]), msg["options"], folder)
        return snapshot(Path(msg["path"]), msg["options"], Path(msg["folder"]))
    if op == "example":
        return example(msg["figure"], Path(msg["folder"]))
    if op in ("preview", "render"):
        return render(msg["config"], msg["inputs"], Path(msg["folder"]), op == "render")
    raise ValueError("未知工作进程指令")


def main():
    for line in sys.stdin:
        try:
            with contextlib.redirect_stdout(sys.stderr):
                data = process(json.loads(line))
                reply = json.dumps(
                    {"result": data, "version": __version__, "catalog_size": len(CATALOG)},
                    allow_nan=False,
                )
        except (ValueError, GeophysicsForwardPlottingError, UnicodeError) as exc:
            reply = json.dumps({"error": str(exc)[:450]})
        except OSError:
            reply = json.dumps({"error": "文件读写失败，请核对访问权限、文件状态和可用空间"})
        except Exception as exc:
            # Include call sites for diagnosis, without printing user paths or data.
            sites = traceback.extract_tb(exc.__traceback__)
            locations = " > ".join(f"{site.name}:{site.lineno}" for site in sites)
            print(f"{type(exc).__name__} at {locations}", file=sys.stderr)
            reply = json.dumps({"failure": "绘图引擎异常，详情请查看本地日志"})
        finally:
            plt.close("all")
            gc.collect()
        print(reply, flush=True)


if __name__ == "__main__":
    main()
