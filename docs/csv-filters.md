# Native tabular row filters

Use source.filters to select rows before plotting numeric columns. CSV,
TSV and named-column whitespace TXT/DAT tables are supported. No trusted
Python extractor is required.

```yaml
type: histogram_1d
shared_histogram_bins: true
statistics: true
parameters:
  bins: 20
  histtype: step
source_defaults:
  format: csv
  file: output_csv/VDDM_temperature_values.csv
  columns:
    x: vddm_mv
datasets:
  - id: vddm_n
    label: n-side
    source:
      filters:
        side: N
    style:
      color_role: n_side
  - id: vddm_p
    label: p-side
    source:
      filters:
        side: P
    style:
      color_role: p_side
```

Add the usual output and axes fields to the figure. Define the semantic
roles in the global palette. The same file can be used for temperature
by mapping x to temperature_c instead.

## Filter semantics

```yaml
filters:
  side: N
  module: [M1, M2]
  hw_addr: 1
```

Different columns are combined with AND; alternatives within a list are
combined with OR. Strings match case-sensitively after trimming outer
whitespace; quote numeric-looking identifiers (e.g. '01') to preserve
leading zeros. Numeric filters compare exact decimal values, without
tolerance. Only strings and finite numbers are accepted; no expressions,
regex, inequalities, null or boolean values. An empty mapping selects
all rows. Missing columns, empty lists and zero matches are errors.

Filtered CSV/TSV reads honor quoted fields and original header names
(after trimming). Whitespace TXT/DAT uses whitespace splitting and skips
blank/comment lines. Filtered tables require a single-character delimiter
or whitespace mode; header names must be unique. Only selected plot
columns are converted to numeric arrays, and the normal finite-data
validation still applies. Unfiltered reads retain the previous adapter.

Filters can be inherited through source_defaults; mappings are merged
by the normal configuration rules. Statistics and fits operate on the
selected rows, and shared histogram edges are computed from the selected
datasets together. Provenance records row_filters, total_rows and
matched_rows per dataset, plus the original source fingerprint.
Other source formats do not support filters and reject the key.
