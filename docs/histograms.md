# Histogram templates

ROOT support: install with `python -m pip install -e ".[test,root]"`.
The ROOT adapter accepts TH1/TH2 objects only, not trees. The object path
is relative to the ROOT file, including directories. Underflow and overflow
are not displayed. Bin edges and contents are preserved, not rebinned.
ROOT statistical errors are not displayed in this version.

## 1D example: overlay ROOT and ASCII counts

```yaml
schema_version: 1
figures:
  charge:
    type: histogram_1d
    original_image: images/charge.png
    output: charge.pdf
    axes:
      xlabel: Charge [fC]
      ylabel: Counts
    datasets:
      - id: measured
        label: Measurement
        source:
          format: root
          file: measurements.root
          object: QA/hCharge
        style:
          color: blue
      - id: reference
        label: Reference
        source:
          format: ascii
          file: charge.txt
        style:
          color: red
          linestyle: dashed
```

ASCII content (whitespace-separated, no header):

```text
0.5 10
1.5 25
2.5 12
```

## 2D example

```yaml
schema_version: 1
figures:
  occupancy:
    type: histogram_2d
    original_image: images/occupancy.png
    output: occupancy.pdf
    axes:
      xlabel: X [mm]
      ylabel: Y [mm]
    datasets:
      - id: occupancy
        label: Counts
        source:
          format: ascii
          file: occupancy.txt
        style:
          cmap: viridis
```

```text
0.5 0.5 10
0.5 1.5 20
1.5 0.5 30
1.5 1.5 40
```

Use format: root and object: QA/hOccupancy instead for a TH2.
ASCII tables require all grid cells, including zero-count cells, once each.
Uniform center spacing determines edges; single-bin and nonuniform axes
require explicit source.edges (1D) or source.xedges/source.yedges (2D).
Optional source.delimiter and source.skiprows control ASCII parsing.
For 1D the dataset label appears in the legend; for 2D it labels the colorbar.
Dataset axes.xlabel and axes.ylabel can supply shared axis labels;
figure-level labels take precedence. Multiple 2D datasets currently overlay
on the same axes; use a single dataset per figure for unambiguous display.
Raw-event binning settings (bins, range, density) are not valid for pre-binned
sources. Existing CSV raw-event configurations still work. All source files
are resolved relative to the project's data root (absolute paths also work).


## Sensor hitmaps with equal spatial scale

For pre-binned 2D hitmaps of different sensor heights, specify the same
physical axes width and X limits in each figure. The Y limits determine
the data rectangle height:

```yaml
axes:
  xlabel: X [cm]
  ylabel: Y [cm]
  aspect: equal
  xlim: [-3.1, 3.1]
style:
  figure:
    axes_width: 3.0
parameters:
  norm: log
  cmap: inferno
```

axes_width is in inches, excluding margins and colorbars. No manual
margin overrides are required. The shared export.bbox_inches: tight
setting trims surrounding whitespace without rescaling the axes;
export.pad_inches controls the remaining padding in inches.
No histogram rebinning or
normalization of bin contents is performed; logarithmic color
normalization masks nonpositive bins. See
[physical axes width](plotting-api.md#physical-axes-width-for-thesis-figures)
for layout requirements and LaTeX inclusion advice.

## ROOT histogram statistics

Set `statistics: true` at figure level (or on individual datasets) to
append mean and standard deviation to TH1 legend labels. These use the
stored ROOT moments fTsumw, fTsumwx and fTsumwx2, with the ROOT
population-width convention, not a Gaussian fit or bin-center estimate.
Statistics describe the stored moments, including the original ROOT
overflow policy, and are not recalculated for axes.xlim. Histograms with
missing or zero total stored weight cannot report these statistics.
Unweighted raw-event histograms retain their existing N, mean and sample
standard deviation labels. Pre-binned ASCII statistics remain unsupported.


## Custom statistical legend labels

Enable statistics and set a figure-level label_template:

```yaml
statistics: true
label_template: '{label}: μ = {mean:.0f} e, σ = {sigma:.1f} e'
```

Fields are label (the base dataset label), id, mean, sigma, entries,
raw_mean, raw_sigma and raw_rms.
Use Python scalar format specifications (.0f, .2f, .3g, .2e, etc.).
Units are explicit literal text, never inferred or converted. A dataset can
override the figure template, or set label_template: null to restore the
automatic statistics label. Double-quoted YAML supports newline escapes.
Without a template, previous automatic labels are preserved. Statistics
are calculated before label resolution and saved alongside the final label
in extraction_metadata.datasets. ROOT moments and raw sample statistics
retain their existing definitions. Set statistics: true when using numeric
statistical fields; other extractor metadata can be used without it.


## ROOT TH1 as scatter or line data

For histograms storing one measurement per channel, set the figure or
dataset type to scatter or line. The ROOT adapter automatically converts
each regular TH1 bin to an XY point: x is its bin center and y its content.
Variable bin widths are supported. Zero-content bins are retained; no
channels are renumbered, filtered, or normalized. Underflow and overflow
are excluded. TH2 objects remain incompatible with scatter and line.
This conversion does not infer error bars or calculate gain statistics.

```yaml
type: scatter
datasets:
  - label: n-side
    source:
      format: root
      file: module.root
      object: h_gain_elect
    style:
      marker: s
      facecolors: none
      edgecolors: tab:red
      linewidths: 1.0
      s: 18
```

## Gaussian histogram fits

Install/update with python -m pip install -e ".[test]". SciPy is a core dependency.
Set fit at figure level or per dataset (a dataset fit: null disables the
figure default). The first registered model is gaussian; the model registry
in fitting.py is the extension point for other numerical models.

```yaml
statistics: true
label_template: '{label}: N={entries:.0f}, μ={mean:.3f}, σ={sigma:.3f}'
fit:
  model: gaussian
  range: null
  on_failure: error
```

Fits are unweighted least-squares fits of integrated Gaussian expected counts
(SciPy curve_fit), using the same raw count bins as the plotted histogram,
including empty bins. Fit range selects bins by their centers, without
cutting bins or filtering the plotted samples. Omit range or use null for
all displayed histogram bins (axes.xlim does not determine the bins).
The amplitude is the Gaussian integral over the full real line, in counts.
Raw unweighted noncumulative samples and pre-binned ROOT/ASCII histograms
with finite nonnegative contents are supported. Stored bin edges and contents
are fitted directly without rebinning or synthesizing samples. The same
unweighted bin-content least-squares objective applies; stored ROOT bin
uncertainties are not used. Density histograms of raw samples may be displayed,
but the fit still uses raw bin counts.
There must be at least four selected bins and three occupied bins.
The fit is not a goodness-of-fit test or an uncertainty estimate for a
non-Gaussian distribution. Fit curves can optionally be drawn as described below.

With statistics enabled, mean/sigma refer to fitted parameters; raw_mean,
raw_sigma, raw_rms, fit_mean, fit_sigma, fit_amplitude, fit_entries, fit_bins and
fit_success are available in templates and provenance. entries is the full
sample count for raw samples or stored ROOT fEntries; fit_entries is the
sum of contents in the selected bins (possibly fractional for pre-binned
inputs). For pre-binned data without stored ROOT moments, fitted mean/sigma
are available but raw_mean, raw_sigma, raw_rms and entries are not; bin_content_sum
records the full bin-content sum. Raw fallback requires valid raw statistics.
The fit_input field distinguishes raw from prebinned inputs. The resolved
fit bin interval, method, model and SciPy version are saved in provenance.
By default a failed fit raises an error. on_failure: raw instead warns and
uses a clearly marked raw-statistics label (ignoring the custom template on
failure); it never substitutes raw values into fit_mean or fit_sigma.


### Draw the fitted model

```yaml
fit:
  model: gaussian
  range: null
  on_failure: error
  draw: true
  points: 400
  style:
    linestyle: '--'
    linewidth: 1.8
    alpha: 0.9
  legend:
    show: false
    label: '{label} fit'
```

Drawing is opt-in (draw defaults to false), preserving existing figures.
The line inherits the actual histogram color unless fit.style.color is
specified. A separate legend entry is opt-in; its label accepts {label}
(the original dataset label), {id}, fit statistics and available raw
statistics, with scalar numeric formatting. Unknown fields and nested
formats are rejected. The resolved label is saved as fit_legend_label in
provenance. The model is evaluated over the
selected bin interval, with the expected count integrated over a sliding
window of the actual bin width. At bin centers this matches the fitted
count model exactly. For density histograms, divide by the total in-range
count times bin width, not the number of fitted entries. Uniform bins are
required for drawing; nonuniform bins remain supported for fitting alone.
Horizontal histograms are supported. Stacked histograms and bottom offsets
are not supported for fit overlays. Failed fits with raw fallback do not
draw a curve. The same fitted parameters are used for both label and line,
without a second optimization. Bin width and total histogram entries are
recorded in provenance.


## Stored ROOT canvas export

When a displayed histogram is a canvas primitive rather than a top-level
ROOT key, set `source.canvas` to the stored TCanvas key and `source.object`
to the primitive name. This explicitly requests an automatic temporary ROOT
export during render/validate, using PyROOT followed by the existing Uproot
adapter. Each file/canvas pair is exported once per figure, and the temporary
file is removed after reading. The YAML and manifest retain the original
source file, canvas and object, and the manifest records the export mode and
ROOT/Uproot versions. Without canvas, the existing Uproot path is unchanged.

Install the root extra and initialize a compatible CERN ROOT environment
so both `import ROOT` and `import uproot` work in the same interpreter.
TH1/TH2 and TF1 primitives are exported from the canvas and recursively from
all nested TPad objects. Use the histogram name as source.object, without a
pad prefix; source.canvas remains the stored TCanvas key. Names must be unique
across the entire canvas, including all pads. Duplicate supported primitive
names raise an error instead of silently selecting one. Graphs are not
supported. The original file is never modified.

```yaml
source_defaults:
  format: root
  file: original.root
  canvas: stored_canvas
datasets:
  - type: scatter
    source:
      object: h_med_even
      drop_zero_bins: true
```

The optional boolean drop_zero_bins removes exactly zero-valued regular TH1
bins from scatter/line data only, preserving the original x coordinates.
It defaults to false. It is not appropriate when zeros are real measurements.
All-zero selections raise an error; omit empty datasets.

For a 2D histogram named ht0 inside a pad of canvas can2:

```yaml
type: histogram_2d
source_defaults:
  format: root
  file: original.root
  canvas: can2
datasets:
  - id: T0
    source:
      object: ht0
```

To keep a standalone export for inspection instead of the temporary one:

```bash
python -m thesis_tools.root_canvas original.root --canvas stored_canvas --output exported.root
```

The explicit export refuses to overwrite an existing file. For reproducible
automatic extraction, keep the original file and canvas in the figure YAML.


### Constant TF1 canvas functions as line datasets

A stored formula-backed TF1 of the form [0] (one constant parameter) can
be selected by its primitive name with dataset type line. Its two endpoint
coordinates come from GetXmin/GetXmax and GetParameter(0). No values or
ranges need to be duplicated in YAML. The domain, formula and parameter
are recorded in extraction metadata. Two adjacent functions remain two
independent segments; no connecting line is invented.

```yaml
- type: line
  label: Sensor reference
  source:
    object: f_enc_ana
  style:
    color: black
    linestyle: '--'
    marker: 'None'
```

This uses the original source.canvas selection. Standalone export also
writes TF1 objects, but the numerical adapter currently supports constant
TF1 only through a canvas; nonconstant or non-formula-backed functions
are rejected when selected, not evaluated. Histogram extraction is
unchanged. No arbitrary function evaluation is performed.


## ASCII numerical XY tables

For line, scatter and errorbar datasets, use format: ascii with integer
column indices. Indices start at zero; negative indices count from the
end of each row. Only selected columns need to be numeric. The default
delimiter is whitespace (null); specify a single character for other
separators. skiprows skips physical header lines and defaults to zero.
Rows retain their input order; no sorting, scaling or normalization is
performed. Errorbar datasets may also select xerr and yerr columns.

```yaml
type: line
datasets:
  - source:
      format: ascii
      file: reference.txt
      skiprows: 1
      columns:
        x: 0
        y: -1
```

Pre-binned ASCII histogram behavior is unchanged.


## XY unit conversions

For line, scatter and errorbar datasets, source.scale accepts finite, nonzero signed
numeric x and/or y multiplication factors, including compact scientific
notation such as 1e6, -1e6 and 1e-3 (even when YAML parses them as strings). It applies after source
extraction, regardless of format (including Python extractors and ROOT
XY data). Corresponding xerr/yerr arrays are scaled by the absolute factors.
Negative factors reflect the coordinates and exchange lower/upper errors
for asymmetric uncertainties.
Original data and cached arrays are not modified. The effective factors
are recorded in extraction metadata. Use source_defaults.scale for a
figure-wide conversion, and override individual factors with 1 to disable
that conversion for a dataset.

```yaml
source_defaults:
  scale:
    y: 1e6
axes:
  ylabel: 'Leakage current [$\mu$A]'
```

Axis limits, tick spacing and overlay coordinates must be expressed in
the converted units. Extractor-provided metadata is not automatically
converted; its fields may represent other quantities. Histogram and
heatmap scaling are not supported by this option.


## Separate measured and fitted legend statistics

```yaml
statistics: true
label_template: '{label}: Mean={raw_mean:.1f}, RMS={raw_rms:.1f} °C'
fit:
  model: gaussian
  draw: true
  legend:
    show: true
    label: 'Gaussian fit: μ={fit_mean:.1f}, σ={fit_sigma:.1f} °C'
```

raw_rms follows the ROOT histogram convention (centered population standard
deviation, NumPy std with ddof=0 for raw samples, stored ROOT sigma for TH1).
It is not the uncentered root mean square sqrt(mean(x**2)). raw_sigma retains
the existing sample standard deviation (ddof=1) for raw samples, or ROOT
population width for TH1. Raw statistics describe the full loaded dataset,
independent of histogram range, axis limits or fit interval. These explicit
raw fields are also available without a fit when statistics is enabled.
Existing mean/sigma templates still refer to fitted parameters when a fit
succeeds; their default behavior is unchanged. Pre-binned data without
stored moments do not acquire estimated raw statistics. Fit legend templates
may use the actual available scalar fit fields (fit_mean, fit_sigma,
fit_amplitude, fit_entries, fit_bins, fit_success, fit_model, fit_input,
fit_method, fit_bin_min, fit_bin_max, fit_bin_width, fit_histogram_entries)
and raw_mean, raw_sigma, raw_rms, entries or bin_content_sum when available.
