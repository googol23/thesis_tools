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

Fields are label (the base dataset label), id, mean, sigma and entries.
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
