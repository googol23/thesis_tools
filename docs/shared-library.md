# Shared scientific libraries

Optionally add to project.yaml:

    library:
      root: library

The path is relative to project.yaml. Generators and extractors can import
helpers from that directory. Declare each dependency as library:filename.py
in the corresponding dependencies list; legacy script-root-relative paths
remain supported. Both are fingerprinted in the existing provenance.
The script directory is searched first for backward compatibility. Remove
or archive duplicate local helper copies when migrating to the library,
otherwise those copies can shadow the canonical model.

Example migration: copy examples/generators/chapter_02/enc_model.py and
examples/extractors/chapter_02/iv_helpers.py into integration/library.
Change their respective dependencies entries to library:enc_model.py and
library:iv_helpers.py. The Python import statements do not change.

The common loader temporarily displaces modules with local Python module
or regular package names and restores the previous import environment
even on errors. It supports sequential execution, not concurrent rendering,
namespace packages or a security sandbox. Only execute trusted scripts.


## IV EOL physical constants

Copy examples/extractors/chapter_02/iv_physics.yaml into the same shared
library directory as iv_helpers.py. The optional extractor parameter
projection: eol loads this file; projection: none (default) retains raw
area-normalized currents. The projected extractor also imports the existing
enc_model.temperature_scale, so declare iv_helpers.py, iv_physics.yaml and
enc_model.py as dependencies using library: paths for the shared layout.

The configured damage constant is in A/cm, fluence in neq/cm², thickness
in mm, and both reference and target temperatures in Celsius. Measured
temperature is taken from column 3 of the selected IV row, current from
column 5. The radiation term uses the configured reference temperature.
The effective constants and consumed YAML fingerprint are recorded in
extraction metadata. The existing ENC model is unchanged; its own numerical
defaults are not redirected to this IV-specific YAML.

See examples/extractors/iv_projected_eol_figure.yaml for the repository
example (local IV helper and YAML, with the library root pointing to
examples/generators/chapter_02 for enc_model.py). In a shared integration
layout, use library:iv_helpers.py, library:iv_physics.yaml, and
library:enc_model.py instead. Do not retain duplicate local helpers.


## IV availability report

Copy iv_report.py and the updated iv_helpers.py from
examples/extractors/chapter_02 into integration/library. Run:

    python integration/library/iv_report.py --iv-root /path/to/SUID --output-dir integration/reports/iv

The standalone utility uses the same latest-module database selection and
latest-file naming rules as the IV extractor. It produces a compact terminal
summary, detailed JSON and one CSV row per unique selected sensor. The
report distinguishes final-voltage eligibility from availability of a 150 V
row; it does not round unsupported voltages or fall back to older files.
Projected EOL eligibility checks the final-row temperature and geometry,
not the full numerical projection. The report does not modify database
records or measurement files. Existing report files require --overwrite.

The terminal summary also includes a table of unsupported final voltages
with sensor UID, all associated latest module names and 150 V row availability.
The JSON summary preserves the voltage-frequency counts and adds
unsupported_final_voltage_details, including ladder names and selected file.

## IV current ratios

Set quantity: current_ratio, reference_voltage: 150, measurement: final,
and projection: none in extractor parameters. The ratio uses column 5 of
the final row and the last matching reference row from the same latest IV
file. Missing reference rows, zero or nonfinite denominators and nonfinite
ratios are rejected and recorded in provenance. No area normalization,
temperature correction or fluence term is applied. Geometry is not needed
for this dimensionless quantity. The existing voltage groups are unchanged.
See examples/extractors/iv_ratio_figure.yaml. The availability report is
unchanged and does not yet include a separate ratio eligibility flag.
