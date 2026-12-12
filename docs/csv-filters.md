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


## Missing measurements

Use an explicit policy on named-column tables when different measurements
have different acquisition ranges:

```yaml
source_defaults:
  format: csv
  file: IV_L3DL100112.csv
  missing: drop
datasets:
  - id: T4
    source:
      columns: {x: Voltage, y: M3DL1T4001124A2}
  - id: T2
    source:
      columns: {x: Voltage, y: M3DL1T2001122A2}
```

With missing: drop, a row is discarded for a dataset only when one or
more of its selected numeric columns contain an empty/whitespace cell,
NaN, NA or N/A (case insensitive). Missing cells in unselected columns
do not affect that dataset. All selected fields, including uncertainties
and weights, stay aligned. Filters are applied before the missing-value
policy; scaling and normal scientific validation occur afterward.
The original file is not changed. No missing value is imputed or
extrapolated; line plots connect the remaining points, including across
interior missing rows. For an explicit gap, split the data into segments.

The default remains strict finite-data validation with the existing
adapter; explicitly setting missing: error rejects recognized missing
tokens at loading time. Both explicit policies use the rectangular,
named-column parser also used by source.filters. Every record must
have the same number of columns as the header, even when values are
absent (include trailing delimiters in CSV). Arbitrary nonnumeric text
and infinities are errors, even on a row with a missing measurement
in another selected column. Whitespace-delimited tables must use an
explicit missing token rather than omitting a field. Empty datasets
are errors. Other source formats reject source.missing.

Per-dataset provenance records missing_policy, total_rows, matched_rows
(before dropping missing rows), dropped_missing_rows and retained_rows
when a policy is explicitly configured. Existing filters-only provenance
is unchanged.
