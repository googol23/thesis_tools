# Multi-panel figures

Use type: multipanel to compose standard plot types on a GridSpec grid.
No additional dependency or custom generator is needed. Existing single-panel
definitions are unchanged.

```yaml
noise_stack:
  type: multipanel
  output: images/noise_stack.png
  style:
    figure:
      figsize: [7, 18]
  layout:
    nrows: 5
    ncols: 1
    sharex: true
    sharey: true
    hspace: 0.08
  shared_labels:
    xlabel: "N-side ENC [e]"
    ylabel: "P-side ENC [e]"
  panel_defaults:
    type: scatter
    overlays:
      - {type: line, slope: 1, intercept: 0}
  source_defaults:
    format: csv
    file: module_test_results.csv
    delimiter: ","
    filters: {}
    columns:
      x: AVERAGE_ADC_ENC_N-side_mean
      y: AVERAGE_ADC_ENC_P-side_mean
  panels:
    - id: all
      title: All modules
      datasets:
        - {label: All, source: {}}
    - id: size22
      title: 2.2 cm
      datasets:
        - {label: 2.2 cm, source: {filters: {SENSOR_SIZE: 2.2}}}
    - id: size42
      title: 4.2 cm
      datasets:
        - {label: 4.2 cm, source: {filters: {SENSOR_SIZE: 4.2}}}
    - id: size62
      title: 6.2 cm
      datasets:
        - {label: 6.2 cm, source: {filters: {SENSOR_SIZE: 6.2}}}
    - id: size124
      title: 12.4 cm
      datasets:
        - {label: 12.4 cm, source: {filters: {SENSOR_SIZE: 12.4}}}
```

Layout accepts nrows/ncols (positive integers), sharex/sharey (false, true,
all, none, row, col), width_ratios/height_ratios, hspace/wspace. Layout defaults
may live in global style.multipanel.layout or figure.style.layout. A panel accepts id
(default panel_0 etc.), position [row,col] (zero-based), rowspan, colspan.
Explicit cells are reserved before automatic row-major placement.
Overlaps and overflow are rejected. Unoccupied cells have no axes.

## Automatic layout and shared labels

Multipanel figures use Matplotlib constrained layout by default, even on
very tall stacks. The shared xlabel and ylabel use supxlabel/supylabel;
the layout engine reserves space for these and tick labels in physical
units, rather than relying on fixed fractions of the figure height.
No per-figure label coordinates or bottom-margin adjustments are needed.
Figure size, GridSpec ratios and explicit hspace/wspace are retained;
GridSpec supplies spacing directly to the layout engine. Tight export
cropping is independent of layout and remains optional.

To override the default for a single figure or the centralized
multipanel style profile:

```yaml
style:
  figure:
    figsize: [8, 24]
    layout: constrained
```

The supported native layout values are constrained (default), compressed
(for fixed-aspect panels), tight, and none (manual/legacy margins).
figure.layout_engine is accepted as an alias; prefer figure.layout for
consistency with Matplotlib and the rest of the toolkit. Do not mix
conflicting layout settings. Explicit legacy figure.tight_layout or
figure.constrained_layout constructor options remain supported when no
layout is specified. Layout none preserves manual margins and does not
automatically adjust shared-label spacing. Existing single-panel sizing
and layout behavior are unaffected.

Shared tick visibility is based on the occupied cells and sharing groups;
spanning panels and gaps remain supported. Figure-level shared legends
without a reserved grid cell may overlap panels (Matplotlib does not
automatically reserve space for all fig.legend placements). For reliable
layout, use legend.position to reserve a grid cell or set a suitable
external placement explicitly.

Panel type is any standard numerical plot type. Dataset type overrides work.
Figure source_defaults, parameters, axes, statistics, label_template, fit,
shared_histogram_bins and overlays are inherited by panels; mappings merge
recursively, lists replace. panel_defaults overrides inherited top-level settings, then individual panel settings override panel_defaults. An empty list clears an inherited list. panel_defaults cannot assign panel IDs or positions. Shared histogram bins apply within each panel.
Panel title is a string; optional label adds panel annotation text in axes-relative coordinates. shared_labels.xlabel/ylabel create figure-wide labels. Global style axes apply to every panel;
panel style supports plot_types, palette, axes, legend. Global/figure style
sets rcParams, figure size, export, and default artist cosmetics. Color
cycles reset per panel; semantic roles preserve consistent colors.
Shared axis settings must agree when explicitly specified. Shared tick labels
are suppressed on interior occupied rows/columns, not explicit axis labels.
Panel legends default to inherited style.legend; panel legend.show false
hides one. Top-level legend.mode is individual (panel is the backward-compatible default alias), none, or shared.
Shared legend deduplicates labels (first artist wins); optional
legend.position [row,col] reserves one grid cell. Without position the
shared legend uses fig.legend; supply loc/bbox_to_anchor as needed.
Legend cosmetic options at figure level apply to shared mode only.

## Python API

```python
from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.multipanel import FigureConfig, PanelConfig, draw_multipanel
from thesis_tools.config import load_mapping

style = load_mapping("integration/style.yaml")
cfg = DatasetConfig.from_arrays("scatter", global_style=style)
panels = [
    (PanelConfig(id=str(i), axes={"title": f"Panel {i}"}),
     [(cfg, {"x": [1, 2], "y": [i, i+1]})])
    for i in range(5)
]
with draw_multipanel(FigureConfig(5, 1, sharex=True), panels, style=style) as (fig, axes):
    fig.savefig("stack.png", **style.get("export", {}))
```

Arrays in this example are illustrative. Direct Python callers supply resolved
dataset configs (from_arrays), panel settings and style explicitly. The
context closes the figure on exit. Axes are returned by panel ID.
File rendering uses a single extraction context across panels, and adds
panel_id to source fingerprints and dataset metadata. Validate/render and
inventory classification support multipanel. Existing publication code
recognizes the type, but no publishing action is performed by rendering.

Initial limitations: no nested grids, custom generator panels, categorical
geometry or bar charts, figure-wide shared colorbar, or cross-panel bin
sharing. Panel rcParams/figure overrides are not supported. Shared legend
deduplication is by label, so use identical labels only for equivalent
artists. For shared row/column groups, a spanning panel belongs to its
starting row/column. All panels use one Matplotlib figure.


## Centralized multi-panel cosmetics

Merge this section into the existing style file; do not replace global style.

```yaml
multipanel:
  figure:
    figsize: [8, 8]
  layout:
    hspace: 0.15
    wspace: 0.15
  panel_title:
    fontsize: 12
    fontweight: normal
  panel_label:
    fontsize: 12
    fontweight: bold
  legend:
    frameon: false
```

Global style is inherited, then the multipanel profile, then explicit
figure.style overrides. Figure layout overrides style layout.
panel_title accepts Matplotlib set_title keyword arguments; panel_label
accepts text keyword arguments plus x/y in axes-relative coordinates
(default 0.02/0.98). A panel label is optional; no automatic labels are
generated. Shared figure labels inherit rcParams. Direct Python callers
may set FigureConfig.shared_labels and PanelConfig.title/label.
Explicit FigureConfig dimensions and spacing are used by the direct API;
style layout defaults are resolved by the YAML adapter.
