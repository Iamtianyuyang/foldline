---
name: geophysics-forward-plotting
description: Entry point and router for the CIGVis-first geophysical forward-modeling plotting framework. Read this first to understand the convention-enforcing workflow and to pick the right sub-skill (velocity model, shot record, wavefield snapshot, multi-method comparison, wiggle, error map, performance, 3D volume, sliceviewer) for a given seismic figure.
---

# Skill: geophysics-forward-plotting (Root)

## Purpose

This is the entry-point skill description for the `geophysics-forward-plotting` framework.
It describes the overall design philosophy and delegates to sub-skills for specific figure types.

This project is **built on CIGVis** as the primary visualization backend.
- CIGVis repository: https://github.com/JintaoLee-Roger/cigvis
- CIGVis Gallery: https://cigvis.readthedocs.io/en/latest/gallery/index.html

After this router, read `cigvis-api-plotting/SKILL.md` for every geophysical
1D/2D/3D task. It contains the API routing and axis-order contract shared by
the specialized figure skills.

## When to Use

Use this root skill description when:
- You need to understand the overall plotting workflow.
- You need to select the correct sub-skill for a given geophysical figure type.
- You need to understand the CIGVis-first architecture.

## Inputs

- A natural-language plotting request or a `FigureTask`/YAML configuration.
- One or more NumPy arrays or NPY/BIN/SEG-Y/SU paths. For BIN, require shape,
  dtype, endianness, and memory order instead of guessing.
- Physical sampling metadata (`dx`, `dz`, `dt`, origins, and units) whenever available.
- Optional method names, error definitions, performance baselines, overlays, and export formats.

## Outputs

- A routed task plan naming the selected executable skill.
- A `FigureResult` containing the figure object, saved paths, summary, and review messages.
- Clear `BackendUnavailableError` guidance for 3D or SliceViewer requests without CIGVis.

## Architecture

For executable interfaces and ownership, see the repository's
`docs/subsystems/python.md` and `docs/subsystems/science.md`. The installed
descriptions guide task choice and do not register executable classes.

- The Python API accepts a `FigureTask` directly. The YAML path creates it with
  `Planner`. `PlottingAgent.run` inspects the data, routes the task and calls the
  selected skill. The skill can save files during execution. Review the result
  and its messages before distributing any files.
- Studio prepares physical input, composes the figure, measures its axes and
  performs review before publishing an export. Some templates call the Python
  agent and others use a specialized plotting function.
- Use the repository's CIGVis adapter for supported geophysical views. The
  framework also uses Matplotlib for charts and supported 2D fallback paths.

## Sub-skills

| Task Type                | Sub-skill SKILL.md                            |
|--------------------------|-----------------------------------------------|
| Inspect inputs           | data-inspector/SKILL.md                       |
| Evaluate a method        | method-evaluation/SKILL.md                    |
| CIGVis API selection     | cigvis-api-plotting/SKILL.md                  |
| velocity_model           | velocity-model-plotting/SKILL.md              |
| shot_record              | shot-record-plotting/SKILL.md                 |
| wavefield_snapshot       | wavefield-snapshot-plotting/SKILL.md          |
| multi_method_comparison  | multi-method-comparison/SKILL.md              |
| wiggle                   | wiggle-plotting/SKILL.md                      |
| error_map                | error-map-plotting/SKILL.md                   |
| performance              | performance-plotting/SKILL.md                 |
| volume_3d                | volume-3d-plotting/SKILL.md                   |
| sliceviewer              | sliceviewer-plotting/SKILL.md                 |
| figure_review            | figure-review/SKILL.md                        |

## Geophysical Conventions

These conventions apply to ALL sub-skills unless explicitly overridden:

1. Show increasing depth downward on image-like sections.
2. Show increasing time downward on seismic sections and gathers.
3. **Physical coordinates**, not array indices, must be used for axis labels.
4. **Units must be shown** in axis labels: `Distance (km)`, `Time (s)`, `Depth (km)`.
5. **Multi-panel figures use unified clim** — never independent per-panel normalization.
6. **DPI = 600** for publication (≥ 300 minimum).
7. **Colorbar labels are mandatory** on all figures with color encoding.
8. **Export both PDF (vector) and PNG (preview)** for static figures.

## Typography and Figure Sizing (Paper Standards)

These are paper preparation targets. Set the size and export formats explicitly.
The standalone Python task defaults to a 7 × 4.5 in canvas and PNG. Studio
enforces separate template-specific widths and exports both PDF and PNG.

### Font

- **Family:** serif (Times New Roman primary; STIXGeneral fallback).
- **Math:** STIX mathtext (`mathtext.fontset = stix`).
- Use LaTeX-style labels when possible: `Velocity (m s$^{-1}$)` instead of `Velocity (m/s)`.

### Font Sizes

| Element              | Size (pt) |
|----------------------|-----------|
| Suptitle (fig title) | 14        |
| Subplot title        | 13        |
| Axis label           | 11        |
| Colorbar label       | 11        |
| Tick labels          | 10        |
| Annotations          | 10        |

### Figure Sizes (Journal Column Widths)

| Layout         | Width (in) | Use when               |
|----------------|------------|------------------------|
| Single column  | 3.5        | Velocity, wavefield, performance |
| 1.5 column     | 5.5        | Shot record, wiggle, error map   |
| Double column  | 7.0        | Multi-method comparison (2×2)    |

Height should preserve a reasonable aspect ratio (typically width × 0.7–0.9).

### Axis Labels

- Shot records and gathers: x = `Offset (km)`, y = `Time (s)`.
- Spatial sections: x = `Distance (km)`, y = `Depth (km)`.
- Colorbar: use physical units with LaTeX: `Velocity (m s$^{-1}$)`, `Pressure (Pa)`.

### Tick and Spine Style

- Tick width: 0.6–0.8 pt, inward direction, labelsize = 10.
- Top and right spines hidden for bar/line charts.
- Grid lines: `alpha=0.25`, dashed, behind data (`zorder=0`).

## Common Mistakes to Avoid

- Plotting with array indices instead of physical coordinates.
- Using independent normalization in multi-method comparison figures.
- Forgetting colorbar labels.
- Setting time or depth axis to point upward.
- Using a non-symmetric colormap for amplitude data.
- Using DPI < 300 for publication figures.
- Calling raw CIGVis APIs without applying the declared data-layout conversion.
- Assuming CIGVis `LINE_FIRST=True` is safe for `(nz, nx)` or `(nt, nx)` data.

## Default Behavior

- Read this root skill first, then `cigvis-api-plotting`, one specialized
  plotting skill, and `figure-review`.
- Inspect data before rendering when only paths or ambiguous arrays are supplied.
- Prefer CIGVis for geophysical views and Matplotlib for statistics or 2D fallback.
- Review every rendered result and check convention messages before sharing.
- Ask for missing physical metadata when guessing would change scientific meaning.

## Example Prompt

```
Plot a velocity model from velocity_model.npy with dx=0.025 km, dz=0.025 km.
Use the geophysics-forward-plotting framework with task_type="velocity_model".
Apply all standard geophysical conventions (depth down, colorbar in m/s).
Export as PNG at 600 dpi and PDF.
```
