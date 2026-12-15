---
name: figure-review
description: Review a figure task for geophysical convention compliance — checks colorbar/axis labels, DPI ≥ 300, symmetric color limits on amplitude data, and unified clim on multi-panel comparisons — returning warnings without modifying the figure. Runs by default in PlottingAgent; invoke explicitly for a standalone pre-submission check.
---

# Skill: figure-review

## Purpose

Automatically review geophysical figures for convention compliance before submission.
Returns a list of warnings and suggestions — does not modify the figure.

## When to Use

- Before exporting a figure for a paper submission.
- When you want to verify that all geophysical plotting conventions are followed.
- When performing batch quality checks on multiple figures.

## What Is Checked

The configuration check warns about empty x/y labels, DPI below 300 and missing
colorbar labels for tasks other than performance, wiggle and research. It flags
an unspecified comparison symmetry setting or explicitly disabled symmetry for
shots and snapshots. A title over 60 characters produces an informational
message. The check cannot infer whether a label has the correct physical unit.

The rendered review inspects visible Matplotlib data axes and colorbar labels.
Given the corresponding result metadata, it verifies image count and shape,
downward axis limits, signed color symmetry and shared comparison limits,
extent, colormap and colorbar count. Non-Matplotlib handles need separate
inspection.

Check CIGVis global order restoration in the backend tests. Check fonts, paper
widths and the files actually exported separately against the publication
targets in the root plotting skill. These properties are outside the automatic
figure review.

## Inputs

Any `FigureTask` — the reviewer checks the task configuration.
Optionally, a `FigureResult` with a matplotlib Figure for deeper inspection.

## Outputs

- `FigureResult.review_messages`: list of error, warning and information messages
- `FigureResult.summary`: message count for a standalone review task

## Integration

FigureReviewSkill runs automatically after every plotting skill in `PlottingAgent`
(controlled by `auto_review=True`, the default).
It can also be called explicitly:

```python
from geophysics_forward_plotting.agent.review import run_review
messages = run_review(task, result)
```

Use the CLI for a configuration-only check. It does not render or inspect an image.
```bash
gfp review examples/configs/shot_record.yaml
```

## Geophysical Conventions

- Require physical axis labels with units for distance, depth, time, velocity, and performance.
- Require depth and time axes to increase downward for image-like seismic displays.
- Require symmetric color limits for signed amplitudes and signed errors.
- Require one global color limit and a shared colorbar for multi-method comparisons.
- Require explicit error definitions and performance baselines when applicable.

## Common Mistakes to Avoid

- Omitted colorbar labels (very common).
- Using DPI=72 (screen resolution) instead of 600 (publication).
- Forgetting to confirm unified clim in comparison figures.
- Non-symmetric clim in amplitude figures.
- Accepting correct labels on an image that CIGVis transposed.

Do not treat a clean configuration review as proof that rendered labels, clipping,
or panel alignment are correct. Inspect the figure object when it is available.

## Default Behavior

- Run after every plotting skill when `PlottingAgent.auto_review` is enabled.
- Return warnings and information without mutating the task or figure.
- Use 300 dpi as the minimum raster threshold and 600 dpi as the export default.
- Escalate missing units, invalid amplitude scaling, and non-unified comparison limits.
- Inspect rendered image shape and actual y-axis limits, not only task metadata.

## Example Prompt

```
Review the configuration for a shot record figure:
- task_type: shot_record
- colorbar_label: None (missing)
- dpi: 150

Expected messages include
  WARNING: colorbar_label is missing
  WARNING: DPI=150 is below the 300 dpi minimum
```
