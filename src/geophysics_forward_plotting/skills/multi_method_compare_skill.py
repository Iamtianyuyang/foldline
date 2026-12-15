"""MultiMethodCompareSkill：多方法结果对比图。

关键约定（反复强调，防止大模型错误调用）
--------------------------------------
1. 所有 panel 必须使用统一 clim（全局 clim，禁止独立归一化）。
2. 坐标轴必须对齐（相同 extent）。
3. 使用共享 colorbar，而非每个子图各自一个 colorbar。
4. 2x2 布局时 figsize 应适当放大。
5. method_names 与 data_paths 数量必须一致。
"""

from __future__ import annotations

import numpy as np

from geophysics_forward_plotting.backend import cigvis_backend
from geophysics_forward_plotting.backend.adapters import (
    apply_publication_style,
    to_vertical_first_2d,
    vertical_sampling,
)
from geophysics_forward_plotting.backend.matplotlib_backend import _get_mpl
from geophysics_forward_plotting.core.enums import TaskType
from geophysics_forward_plotting.core.exceptions import DataValidationError
from geophysics_forward_plotting.core.models import DataContext, FigureResult, FigureTask, PlotStyle
from geophysics_forward_plotting.skills.base import BaseSkill
from geophysics_forward_plotting.utils.axes import extent_from_task
from geophysics_forward_plotting.utils.colors import pick_clim
from geophysics_forward_plotting.utils.export import save_figure


class MultiMethodCompareSkill(BaseSkill):
    """对比 2~4 个方法的结果，统一 clim，共享 colorbar。"""

    def __init__(self) -> None:
        super().__init__(
            name="multi_method_compare",
            description="多方法对比图：统一色标、共享 colorbar、2x2 或横排布局",
            priority=10,
        )

    def can_handle(self, task: FigureTask) -> bool:
        return TaskType(task.task_type) is TaskType.MULTI_METHOD_COMPARISON

    def run(self, task: FigureTask, context: DataContext) -> FigureResult:
        arrays = [
            to_vertical_first_2d(array, context.inferred_layout)
            for array in context.raw_data
        ]
        if len(arrays) < 2:
            raise DataValidationError("多方法对比至少需要两个数组")
        if len({a.shape for a in arrays}) != 1:
            raise DataValidationError("对比图必须使用形状相同的物理网格")

        n = len(arrays)
        if n > 4:
            raise DataValidationError("对比图最多支持 4 个方法")

        names = list(task.method_names) or [f"Method {i+1}" for i in range(n)]
        if len(names) != n:
            raise DataValidationError("方法名与数组数量不一致")

        # 全局 clim（禁止各面板独立归一化）
        all_data = np.concatenate([a.ravel() for a in arrays])
        sym = True if task.symmetric_clim is None else bool(task.symmetric_clim)
        pct = task.clip_percentile or 99.0
        vmin, vmax = pick_clim(all_data, symmetric=sym, clip_percentile=pct)

        style = PlotStyle()
        cmap = task.parameters.get("cmap", style.diverging_cmap if sym else style.sequential_cmap)

        # figure_size describes the full page, including the shared colorbar.
        ncols = min(n, 2)
        nrows = 1 if n <= 2 else 2

        plt = _get_mpl()

        # 用 GridSpec 预留 colorbar 列，避免 tight_layout 后叠加
        fig = plt.figure(figsize=task.figure_size, dpi=task.dpi, layout="constrained")
        gs = fig.add_gridspec(
            nrows, ncols + 1,
            width_ratios=[1] * ncols + [0.05],
        )

        axes = []
        for r in range(nrows):
            row_axes = []
            for c in range(ncols):
                row_axes.append(fig.add_subplot(gs[r, c]))
            axes.append(row_axes)

        # 创建 colorbar 专用 axes — 跨所有行的最后一列
        cbar_ax = fig.add_subplot(gs[:, -1])

        dx = task.dx or 1.0
        dz, y0, temporal = vertical_sampling(task, context)
        nt_or_nz, nx = arrays[0].shape
        ext = extent_from_task(nx=nx, ny=nt_or_nz, dx=dx, dy=dz, x0=task.x0, y0=y0)
        xsample = np.arange(nx, dtype=float) * dx + task.x0
        ysample = np.arange(nt_or_nz, dtype=float) * dz + y0

        last_im = None
        for idx, (arr, name) in enumerate(zip(arrays, names, strict=True)):
            row, col = divmod(idx, ncols)
            ax = axes[row][col]
            im = cigvis_backend.plot2d_on_axes(
                arr,
                ax=ax,
                extent=ext,
                cmap=cmap,
                clim=(vmin, vmax),
                x_label=task.x_label or "Distance (km)",
                y_label=task.y_label or ("Time (s)" if temporal else "Depth (km)"),
                title=f"({chr(97 + idx)}) {name}",
                xsample=xsample,
                ysample=ysample,
                downward=True,
            )
            last_im = im

        # 隐藏多余子图
        total_slots = nrows * ncols
        for idx in range(n, total_slots):
            row, col = divmod(idx, ncols)
            axes[row][col].set_visible(False)

        # 共享 colorbar
        if last_im is not None:
            from geophysics_forward_plotting.core.defaults import (
                COLORBAR_LABEL_FONT_SIZE,
                DEFAULT_FONT_SIZE,
            )
            cb = fig.colorbar(last_im, cax=cbar_ax)
            cb.set_label(task.colorbar_label or "Amplitude", fontsize=COLORBAR_LABEL_FONT_SIZE)
            cb.ax.tick_params(labelsize=DEFAULT_FONT_SIZE)

        from geophysics_forward_plotting.core.defaults import SUPTITLE_FONT_SIZE
        fig.suptitle(task.title, fontsize=SUPTITLE_FONT_SIZE)
        apply_publication_style(fig, style)

        saved = save_figure(
            fig,
            stem="multi_method_compare",
            output_dir=task.output_dir,
            formats=task.export_formats,
            dpi=task.dpi,
        )
        return FigureResult(
            figure=fig,
            saved_paths=saved,
            summary=f"多方法对比图已保存至 {[str(p) for p in saved]}",
            metadata={
                "expected_image_shapes": [array.shape for array in arrays],
                "expected_y_direction": "down",
                "shared_clim": True,
                "symmetric_clim": sym,
                "clim": (vmin, vmax),
            },
        )
