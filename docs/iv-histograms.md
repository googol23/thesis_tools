# IV histogram overlays

Install the optional DB driver with `python -m pip install -e ".[db]"` and
make the sibling `sts_db_api` source importable (see the installation steps in
[README](../README.md)). Configure `sts_db_api` credentials using its
`db_credentials.json` (POSIX mode `0600`) or `DB_*` environment variables,
and ensure the read-only PostgreSQL database is reachable. These histograms
require live database access; other plot types do not.

Copy `examples/extractors/chapter_02/{iv_helpers,iv_histogram_eol}.py` into
`integration/extractors/chapter_02/`. Merge the figure entry from
`examples/extractors/iv_eol_figure.yaml` into your registry. Set
`source_defaults.file` to the IV root containing five-digit sensor directories,
relative to `data.root` or as an absolute path. Python extractors may opt into
directory inputs via `input_kind: directory`. Other inputs remain files.

For every ladder returned by `list_ladder_names`, the extractor requests its
latest module revisions with `get_latest_modules_for_ladder`, looks up each
module's sensor ID with `get_module_sensor`, then reads only those sensor
folders under the configured IV root (each sensor at most once). Ladders with
no modules are ignored. Sensors without a valid five-digit ID or a matching IV
directory are skipped with warnings. If none are available, or if a voltage group is empty, extraction
fails. An unavailable database is an error; it never silently falls back to
all IV folders. Only modules associated with a ladder in the database are
included.

The extractor preserves final-row voltage grouping and column-5 normalization
to nA/mm². The newest filename timestamp is selected before data validation;
invalid latest measurements are skipped with warnings, not replaced by older
files. No CSV export or extra temperature correction is performed.

`input_glob` describes files fingerprinted for provenance; it does **not**
filter the extractor. The example fingerprints all matching candidates,
including unrelated sensors and older measurements, not just selected files.
Hashes are computed after rendering; keep inputs stable during the run. The extraction_metadata section records the actual database module/sensor associations,
selected IDs, consumed file hashes (from bytes parsed), rejected measurements,
and counts by voltage. One collection is cached per figure render; subsequent
renders query again. This records the observed selection, not a transactional
snapshot of the entire database.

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
