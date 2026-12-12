# Dataset configuration

For direct Python composition and the complete per-type data/artist option reference, see [Python plotting API](plotting-api.md).

Each standard dataset is resolved into a DatasetConfig before loading or drawing.
It contains id, kind, source, label, axes and artist options. Methods in
plot_methods.py consume (fig, ax, data, config). Options are copied so a
method cannot mutate the shared YAML style. A dataset can override its plot
type using type (e.g. scatter inside line). Existing YAML stays compatible.
Common source fields and numerical parameters can be declared once in
figure.source_defaults, with dataset.source overriding recursively.
Resolved sources are used for inventory checks, numerical loading and provenance.
Source defaults are not artist parameters.

## ENC four-stage migration

Use examples/extractors/enc_4stages_figure.yaml instead of the original
Python figure generator definition. Copy the two scripts from
examples/generators/chapter_02/{enc_model,enc_extract}.py into
integration/extractors/chapter_02/. The repository has one canonical model;
local copies must be kept synchronized if both legacy generators and extractors
are used. Existing extractor root need not change. Set the actual IV file path
relative to data.root. The figure declares 19 datasets including the reference,
four totals, four current curves, four markers, four horizontal guides and
the two shared noise curves. All are rendered through draw_line; no bespoke
plotting macro is needed. The stage-specific leakage convention is unchanged.
The calculated 90 ns values are plotted and interpolated into the legend via label_template. Source defaults use explicit dependencies for provenance. Extractors share an optional per-render cache through the extraction context.

## Dynamic labels and extraction context

Python extractors may accept an optional context keyword. Use context.get_or_compute(key, factory) for per-render caching and context.record_metadata(name, value) for JSON-compatible dataset metadata. Legacy extractors remain supported. Use an explicit label_template (e.g. 'ENC={enc90:.0f} e') to format scalar metadata into a label. Ordinary labels, including LaTeX braces, are untouched. Missing metadata fails explicitly. The ENC extractor caches the IV baseline and records the calculated ENC at the configured reference time. The metadata name enc90 is retained for the default 90 ns use case; mark_tau_ns records the actual reference time.


## Regular axis tick intervals

For channel plots, configure the figure axes:

```yaml
axes:
  xlabel: Channel number
  xlim: [0, 1024]
  x_major_step: 128
```

The shared axis utility uses Matplotlib MultipleLocator, anchored at zero.
Both x_major_step and y_major_step are optional positive finite numbers,
valid for linear axes only. They are incompatible with explicit xticks or
yticks on the same axis. Explicit axis limits are preserved; the interval
does not change data, select channels, or rebin histograms. Use xlim to
include zero and the desired final channel boundary. Standard plots apply
these settings after drawing; Python generators receive them before drawing
and can deliberately override them. Unspecified intervals preserve existing
Matplotlib tick behavior.


## Incomplete tabular measurements

Set source_defaults.missing: drop to remove incomplete rows independently
for each dataset in a shared CSV/TSV/TXT/DAT file. A dataset can override
the policy with source.missing: error. The default remains strict
finite-data validation. See [native tabular filters and missing measurements](csv-filters.md#missing-measurements)
for supported tokens, row-width requirements and provenance.
