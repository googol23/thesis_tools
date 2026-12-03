# Dataset configuration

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
The calculated 90 ns values are plotted, but not interpolated into legend
text in this version. Source defaults use explicit dependencies for provenance.
Each dataset is extracted independently (no caching).
