# IV histogram overlays

Copy examples/extractors/chapter_02/{iv_helpers,iv_histogram_eol}.py into
integration/extractors/chapter_02/. Merge the figure entry from
examples/extractors/iv_eol_figure.yaml into your registry. Set source_defaults.file
to the IV root containing five-digit directories, relative to data.root or
an absolute path. Python extractors may opt into directory inputs via
input_kind: directory. Other inputs remain files. input_glob describes
the directory files to fingerprint for provenance; it does not filter
the extractor. The example fingerprints all matching candidates, including
older measurements, not just selected files. Hashes are computed after
rendering; keep inputs stable during the run. The directory is scanned
separately for each voltage. No persistent extraction cache is used.

The extractor preserves final-row voltage grouping and column-5
normalization to nA/mm². Newest filename timestamp is selected before
data validation; invalid latest measurements are skipped with warnings,
not replaced by older files. Empty voltage groups fail explicitly.
No CSV export or extra temperature correction is performed.

The generic histogram method receives raw values and DatasetConfig.
statistics: true adds N, mean and sample standard deviation (zero for
one entry) to the label. Statistics include all samples, including those
outside any explicit histogram range, as in the original script.
Only unweighted raw samples support this option. shared_histogram_bins:
true computes a common set of edges from pooled samples (or the explicit
parameters.range). This intentionally improves comparability over the
old default of separate automatic ranges. Set false for independent bins.
To reproduce an explicitly supplied original range, set parameters.range
and optionally axes.xlim. Global histogram styles remain unchanged.

    thesis-tools --config integration/project.yaml --trust-python-extractors validate --id images_chapter_02_IV_histograms_EOL_stats
    thesis-tools --config integration/project.yaml --trust-python-extractors render --overwrite --id images_chapter_02_IV_histograms_EOL_stats
