# Python dataset extraction

Use source.format: python, source.file (relative to data.root) and
source.script (relative to extractors.root, default extractors/ beside
project.yaml). Optional source.parameters is a mapping and source.dependencies
lists helper scripts relative to extractors.root. Implement
extract(path, *, parameters) returning a mapping of numeric arrays such as
{"x": x, "y": y}. The existing plot-specific validation checks these arrays.
The same extractor can be reused for every dataset, with independent file
paths and parameters. Extractors should not draw plots or modify input files.
Only run trusted scripts using --trust-python-extractors, including validate.
This executes arbitrary Python and is not a sandbox. Inventory does not
execute scripts. Source and declared helper fingerprints are recorded.

Copy examples/extractors/iv_leakage.py into integration/extractors/.
Merge the entry from iv_figure.yaml into your existing figure registry.
Replace the four placeholder filenames and labels. The extractor reads
the exact seven-column IV header, skips that header and returns column 1
and half of (column 5 + absolute column 7). No unit conversion is performed.
Shared scatter cosmetics are set under plot_types.scatter in style.yaml;
figure parameters and dataset style override these defaults.

    thesis-tools --config integration/project.yaml --trust-python-extractors validate --id images_chapter_02_IV_grades_depV
    thesis-tools --config integration/project.yaml --trust-python-extractors render --id images_chapter_02_IV_grades_depV
