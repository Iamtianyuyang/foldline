"""One request per line on a private pipe. Stdout is reserved for IPC."""

from __future__ import annotations

import contextlib
import csv
import gc
import hashlib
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
from geophysics_forward_plotting.utils.export import save_figure

from .comparison import save_profile
from .data import CATALOG, read, require
from .render import PREVIEW_DPI, SCREEN_DPI, draw, style
from .samples import SEED, samples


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
            array, meta = read(Path(entry["path"]), entry["options"])
            require(meta["sha256"] == entry["sha256"], "原始文件已改变，请重新导入")
            arrays.append(array)
            sources.append(dict(meta, id=entry["id"], name=entry["name"]))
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


def process(msg):
    op = msg["op"]
    if op == "doctor":
        return versions()
    if op == "inspect":
        return read(Path(msg["path"]), msg["options"])[1]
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
        except Exception:
            traceback.print_exc(file=sys.stderr)
            reply = json.dumps({"failure": "绘图引擎异常，详情请查看本地日志"})
        finally:
            plt.close("all")
            gc.collect()
        print(reply, flush=True)


if __name__ == "__main__":
    main()
