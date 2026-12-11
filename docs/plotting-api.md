# Python plotting API

## Architecture and review

The public composition layer is thesis_tools.plot_api. It is independent of
project YAML, LaTeX, file adapters and the CLI. The file-based renderer uses
the same preparation and drawing functions. Numerical extraction remains
separate. Use plot_methods for low-level drawing on an existing Axes;
use plot_api.draw_figure for full figure composition.

There is one resolved DatasetConfig for every standard plot type. Its
options mapping is deliberately open to Matplotlib artist keyword arguments;
it is not a closed schema. The table below defines the data contract,
framework-specific behavior and useful artist options. Matplotlib validates
remaining artist arguments. Do not mix options from different methods.
No categorical bar plot is implemented yet.

## Direct Python usage

```python
import numpy as np
from thesis_tools.config import load_mapping
from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.plot_api import draw_figure

style = load_mapping("integration/style.yaml")  # optional; a Python dict also works
n = np.array([1., 2., 2., 3., 4.])
p = np.array([2., 3., 3., 4., 5.])
datasets = [
    (DatasetConfig.from_arrays("histogram_1d", id=side, label=side,
        global_style=style, color_role=role, statistics=True,
        parameters={"bins": 5, "range": [0, 5], "histtype": "step"}),
     {"x": values})
    for side, role, values in [("n-side", "n_side", n), ("p-side", "p_side", p)]
]
with draw_figure(datasets, style=style, shared_histogram_bins=True,
                 axes={"xlabel": "Broken channels", "ylabel": "Modules", "yscale": "log"}) as (fig, ax):
    fig.savefig("broken_channels.png", **style.get("export", {}))
```

All arrays above are illustrative. No project configuration or source file
is required. To avoid YAML entirely, define the shared style as a Python
mapping or load a trusted Python STYLE file with load_mapping(...,
python_style=True). The caller owns output naming and provenance for direct
Python use. draw_figure closes the figure when its context exits; save or
display inside the context. The caller chooses the Matplotlib backend.
The existing file-based rendering entry point selects Agg.

## Configuration object

| Field | Contract |
|---|---|
| id | String dataset identifier |
| kind | line, scatter, errorbar, histogram_1d, histogram_2d, heatmap |
| source | Resolved file adapter mapping; empty for in-memory data |
| label | Static legend label, or 2D histogram colorbar label |
| axes | Dataset xlabel/ylabel only; figure axes override conflicts |
| options | Resolved artist keyword arguments, not source fields |
| statistics | Boolean, 1D histogram only |
| label_template | Optional scalar metadata format string |
| fit | Optional validated 1D Gaussian fit mapping |
| color_role | Semantic palette role for single-color plots |
| color_source | Internal palette precedence state |
| fit_result, fit_draw_options | Internal resolved fit state; not user input |

Use DatasetConfig.from_mapping(dataset, figure, merged_style) for file-backed
definitions; use DatasetConfig.from_arrays(kind, ...) for direct Python.
The latter accepts id, label, style (dataset artist overrides), parameters
(figure-level artist overrides), axes, statistics, label_template, fit,
color_role and global_style. Supply global_style at construction and the
same style to draw_figure. from_arrays does not read or store numerical
arrays: pass them separately as (config, data) pairs. The dataclass is frozen
but its nested dictionaries are mutable; use the factories and avoid
mutating resolved fields. artist_options() returns a defensive copy.

## Styling precedence

Global style (rcParams, figure, plot_types, palette, legend, export) is a
single mapping shared by Python and YAML. For YAML, figure.style recursively
overrides global style before constructing configurations. Artist precedence
is merged_style.plot_types[kind], then figure.parameters, then dataset.style.
An explicit dataset color overrides a semantic role; a semantic role
overrides inherited color; otherwise use inherited color or the central
cycle. Only automatically colored datasets advance the deterministic cycle.
Use global_style with from_arrays for the same precedence; use style for
local artist overrides. Axes settings go in draw_figure(axes=...), not artist
options. Standard plots currently do not merge global style.axes into
figure axes; configure these explicitly. Global rcParams still apply.
legend=... overrides the shared legend. export options are passed explicitly
to fig.savefig by the Python caller. No rcParams changes leak after exit.

## Physical axes width for thesis figures

To standardize the length of the X axis (the data rectangle, excluding
labels, margins and colorbars), specify its physical width in inches:

```yaml
axes:
  aspect: equal
style:
  figure:
    axes_width: 3.0
```

This activates aspect-aware sizing without a separate autosize switch.
The plotted axes are exactly 3 inches (76.2 mm) wide. The height is
derived from the final axis limits and aspect. With equal aspect and
identical X limits, all plots have the same physical data-unit scale.
Font sizes, tick lengths and colorbar thickness are not scaled.
The renderer reserves space for decorations and expands the surrounding
canvas if they would otherwise be clipped. Export respects the existing
style.export settings independently of axes sizing. Use the standard
Matplotlib tight bounding box to remove excess surrounding whitespace:

```yaml
export:
  bbox_inches: tight
  pad_inches: 0.02
```

Set this once in the shared style or override it under a figure's style.
Padding is in inches. Tight cropping changes the exported canvas extent,
not the physical axes width, data scale or typography. If bbox_inches is
omitted, axes_width figures export the complete measured canvas. Explicit
bbox_inches: null retains Matplotlib's normal savefig behavior (full
canvas with default savefig.bbox rcParams).

Use the same axes_width in the shared style or individual figures.
If placing PDFs in LaTeX, use their natural size or the same scale
factor for all plots; specifying an identical outer width can change
the physical axes size when decoration widths differ. Identical axis
width does not imply identical outer canvas width for arbitrary labels.

The mode supports fixed-aspect standard single-panel plots with linear
X/Y axes, adjustable: box, no box_aspect, and fixed subplot layout.
It cannot be combined with base_width, min_height or max_height,
because those could conflict with the exact axes dimension.
Setting autosize_from_data_aspect: false disables inherited sizing.
For the direct Python API, use draw_figure with style.figure.axes_width
and save with figure_sizing.figure_export_options(fig, style).
Existing base_width configurations remain supported as described below.

## Equal data-unit aspect and automatic figure sizing

For spatial plots such as sensor hitmaps, use axes.aspect: equal to make
one unit of x the same physical length as one unit of y. Enable automatic
figure sizing to adjust the canvas height to the final axis limits, while
holding its width fixed:

```yaml
axes:
  xlabel: X [cm]
  ylabel: Y [cm]
  aspect: equal
style:
  figure:
    autosize_from_data_aspect: true
    base_width: 4.0
```

These settings belong under the existing figure.style.figure mapping in
YAML (or the figure mapping of the shared style file / Python style dict).
The optional base_width is the full figure width in inches; if omitted,
the width from figsize or Matplotlib's default is used. The configured
figsize height is replaced. Optional min_height and max_height bound the
full figure height in inches. A bound can leave unused space or reduce
the usable axes width; it never stretches the data or changes the limits.

The renderer calculates the height after drawing the datasets, colorbars,
and axes settings. It keeps subplot margins and vertical colorbar thickness
fixed in inches, rather than allowing them to scale with figure height.
The default margins use the original subplot settings, reference figsize
and font sizes; the original figsize height is a reference for margins
and colorbar thickness only. With the same width, X span and layout,
different Y extents grow only the data area. Numeric positive axes.aspect
values are also supported. Explicit xlim/ylim, including reversed limits,
take precedence over the full data extent.

For a series of plots requiring identical geometry, use an explicit
shared layout if desired:

```yaml
style:
  figure:
    autosize_from_data_aspect: true
    base_width: 5.0
    margins_inches: {left: 0.8, right: 0.65, bottom: 0.7, top: 0.3}
    colorbar_width: 0.15
  export:
    bbox_inches: null
```

All four margins are optional nonnegative distances in inches.
colorbar_width is an optional positive vertical colorbar thickness in
inches, constrained by the allocated colorbar space. The right margin
reserves room outside the subplot allocation; the colorbar and its gap
remain within that allocation. Increase margins if using unusually large
fonts, long labels or other decorations. Height bounds smaller than the
fixed vertical margins are rejected.

Autosizing is opt-in and is supported for standard single-panel plots
through both render and draw_figure. It requires linear X and Y axes, a
fixed aspect, adjustable: box and no box_aspect. A logarithmic color
normalization is independent of X/Y scaling and is supported. Use fixed
subplot layout (the default; set style.figure.layout: none if an automatic
layout engine was enabled). Tight/constrained/compressed layout engines,
custom Python generators and multipanel autosizing are not supported;
use explicit figure sizes there. Setting autosize_from_data_aspect: false
disables an inherited autosizing policy.

For identical exported widths, explicitly set style.export.bbox_inches:
null (with Matplotlib's default savefig.bbox setting). Tight cropping can
change the outer canvas width and shift axes relative to each other.
The fixed physical margins are intended to prevent clipping without tight
cropping; increase them if custom decorations need additional space.
Use the same export DPI, X limits and LaTeX inclusion width for the
entire series to preserve physical scale and typography.

For Python, pass the same figure mapping to draw_figure(style=...) and
axes={"aspect": "equal"} to draw_figure. Low-level drawing functions do
not resize caller-owned figures.

## Standard plot methods and data contracts

All draw_* methods use (fig, ax, data, config). Data is a mapping of numeric
arrays. The full composition API validates nonempty finite real arrays.
For x/y and weights the arrays must be 1D and of equal length. Errors can
be scalar, length N, or (2,N), nonnegative. For individual low-level calls,
validate_dataset and palette assignment are the caller's responsibility.
The low-level methods do not set figure axes, legends or global styles.

| kind / method | Required data | Optional data | Artist options (common examples) | Return |
|---|---|---|---|---|
| line / draw_line | x, y | none | color, linestyle, linewidth, marker, markersize, alpha, zorder, label | list of Line2D |
| scatter / draw_scatter | x, y | none | s, marker, color/c, facecolors, edgecolors, linewidths, alpha, cmap, norm, vmin, vmax, zorder, label | PathCollection |
| errorbar / draw_errorbar | x, y | xerr, yerr | fmt, color, ecolor, elinewidth, capsize, capthick, marker, linestyle, linewidth, alpha, label | ErrorbarContainer |
| histogram_1d / draw_histogram (raw) | x | weights | bins, range, density, histtype, cumulative, orientation, rwidth, bottom, stacked, color, linewidth, alpha, label | (counts, edges, patches) |
| histogram_1d / draw_histogram (pre-binned) | edges, values | root_mean, root_sigma, root_entries | histtype (step or stepfilled), fill, baseline, orientation, color, linewidth, linestyle, alpha, label | StepPatch |
| histogram_2d / draw_histogram2d (raw) | x, y | weights | bins, range, density, cmin, cmax, cmap, norm, vmin, vmax | QuadMesh |
| histogram_2d / draw_histogram2d (pre-binned) | xedges, yedges, values | none | shading, cmap, norm, vmin, vmax, alpha | QuadMesh |
| heatmap / draw_heatmap | values (2D) | none | cmap, norm, vmin, vmax, origin, extent, aspect, interpolation, alpha | AxesImage |

For pre-binned 1D data, edges are strictly increasing and len(edges) =
len(values)+1; bins, range and density are rejected. Pre-binned 2D values
have shape (len(xedges)-1, len(yedges)-1), x index first; the drawing method
transposes them for pcolormesh. Raw-event binning and normalization options
are rejected for pre-binned grids. Both 2D histogram methods add a colorbar;
label is its title. Heatmaps add an unlabeled colorbar. Multiple 2D datasets
produce multiple colorbars. Scatter ignores xerr/yerr; use errorbar to draw
uncertainties. Do not pass weights/xerr/yerr again through artist options
when a method already supplies them from data.

The Matplotlib API is the authoritative reference for additional artist
kwargs: [plot](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.plot.html),
[scatter](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.scatter.html),
[errorbar](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.errorbar.html),
[hist](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.hist.html),
[stairs](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.stairs.html),
[hist2d](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.hist2d.html),
[pcolormesh](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.pcolormesh.html),
[imshow](https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.imshow.html).

## Statistics and fits

For raw unweighted 1D histograms, statistics use the full sample, not the
visible range: entries, arithmetic mean, sample sigma (ddof=1, zero for
one entry). Pre-binned statistics require ROOT moments, never reconstructed
from bin centers. Weighted raw statistics are not supported. Gaussian fitting also accepts pre-binned nonnegative contents directly; without stored moments, only fitted statistics and bin-content sums are available. See the histogram reference for details. Explicit
label_template takes precedence over automatic labels and accepts scalar
metadata, label and id. Supply metadata=[{...}, ...] to draw_figure for
in-memory custom fields. See [histograms](histograms.md) for fit keys and
constraints. Shared bins require raw 1D histograms with identical bins and
range settings; combined data determine the shared edges.

## Advanced composition

prepare_datasets validates data, resolves palette colors and shared bins;
resolve_dataset resolves labels and fits and returns metadata; figure_context
creates styled figure/axes; draw_prepared draws already-resolved pairs,
sets axes, overlays and legend. These helpers are also called by the YAML
renderer. For a multi-panel figure, construct axes yourself under
matplotlib.rc_context and call the low-level methods with resolved
configurations. Direct Python calls do not execute extractors or generators,
write render manifests or perform publication. Keep the project's YAML
renderer when provenance and Overleaf integration are required.

See also [dataset configuration](dataset-config.md), [palette](palette.md),
[overlays](overlays.md), [extractors](extractors.md) and
[generators](generators.md).

For GridSpec-based multi-panel composition, see [multi-panel figures](multipanel.md).
