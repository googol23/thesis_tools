# thesis_tools

Python utilities for inventorying LaTeX thesis images and regenerating scientific plots from source data with consistent, configurable styling.

## Getting started

### 1. Requirements

- Python 3.11 or newer
- Git
- pip and Python virtual environment support

### 2. Installation

On Linux or macOS:

```bash
git clone https://github.com/googol23/thesis_tools.git
cd thesis_tools

python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -e .
```

On Windows PowerShell, create the environment with `python -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1` instead.

For development and automated tests:

```bash
python -m pip install -e ".[test]"
```

For optional CERN ROOT histogram object support through Uproot:

```bash
python -m pip install -e ".[test,root]"
```

For IV histograms backed by the STS database, install the optional PostgreSQL
client and make the sibling `sts_db_api` source package importable:

```bash
python -m pip install -e ".[db]"
export PYTHONPATH="/absolute/path/to/sts_tools${PYTHONPATH:+:$PYTHONPATH}"
python -c "from sts_db_api.db_api import get_conn; print('STS DB API available')"
```

The `sts_db_api` workspace currently has no Python distribution metadata, so
`[db]` installs the DB driver but **cannot install the sibling package**.
Set `PYTHONPATH` to the directory containing `sts_db_api` (on PowerShell, use
`$env:PYTHONPATH = 'C:\path\to\sts_tools'`). Configure its read-only DB
credentials as described in `sts_db_api/README.md`; no database access is
needed for ordinary plots. See [IV histogram overlays](docs/iv-histograms.md).

### 3. Verify the installation

```bash
thesis-tools --help
python -m pip check
python -m pytest -v
```

The last command requires the test extra.

### 4. Run the included example

From the repository root:

```bash
thesis-tools scan
thesis-tools validate
thesis-tools render --all
ls generated/
```

The example uses synthetic data and deliberately missing original images to demonstrate unresolved-reference reporting. Rendering produces `generated/histogram.pdf` and `generated/scatter.png`, each accompanied by a JSON provenance file. Existing generated outputs are protected; use `--overwrite` only when intentionally regenerating them.

## Using your own LaTeX thesis

Keep your thesis clone and scientific datasets independent of this repository. A temporary clone inside the workspace must be excluded from Git (for example via `.git/info/exclude`). Never commit Overleaf credentials, private thesis files or datasets.

Create a local integration workspace:

```bash
mkdir -p integration/{data,generated}
cp configs/style.yaml integration/style.yaml
```

Create `integration/project.yaml`:

```yaml
schema_version: 1
project:
  root: /absolute/path/to/thesis
  main_tex: main.tex
  image_directories: [images]
data:
  root: data
output:
  directory: generated
config:
  style: style.yaml
  figures: figures.yaml
```

Replace the thesis root with your actual clone path. Relative paths are resolved against the project configuration directory. The output directory must be outside the thesis root.

Create `integration/figures.yaml`:

```yaml
schema_version: 1
figures: {}
```

Scan the thesis and export the inventory:

```bash
thesis-tools --config integration/project.yaml scan > integration/inventory.json
thesis-tools --config integration/project.yaml list --format csv > integration/inventory.csv
```

The scanner follows standard LaTeX input/include references recursively from the main entry point and inventories nested image directories. It does not expand arbitrary TeX macros or evaluate conditional compilation.

Generate configuration for a small subset of images (replace the example path with an actual inventory entry):

```bash
thesis-tools --config integration/project.yaml init-config \
    --image images/chapter_01/example.pdf \
    --output integration/figures_selected.yaml
```

Repeat `--image` for additional figures. To export only images referenced by the scanned LaTeX documents, use:

```bash
thesis-tools --config integration/project.yaml init-config --status used --output integration/figures_used.yaml
```

Existing definitions for selected images retain their IDs and source data. The original registry is not changed. Review unresolved references before treating an image as unused.

To copy original referenced images into a local review directory:

```bash
thesis-tools --config integration/project.yaml preview --status used --output-dir preview
```

The default selection is used images. The destination is relative to the project YAML, so this creates `integration/preview/` while retaining the original image paths and formats. Selection follows the current LaTeX inventory, not the figure registry. Existing copies are skipped unless `--overwrite` is supplied. Stale copies are not deleted; choose a fresh directory for an exact new snapshot. The preview must be outside and separate from the thesis root.

Review the generated file, classify the figures, specify source datasets and axis labels, then set `config.figures` in project.yaml to `figures_selected.yaml`.

Validate and render one configured figure (replace FIGURE_ID with its configuration key):

```bash
thesis-tools --config integration/project.yaml validate --id FIGURE_ID
thesis-tools --config integration/project.yaml render --id FIGURE_ID
```

See [real-project integration instructions](docs/real-project.md) for additional guidance and [example figure definitions](configs/figures.yaml) for configuration syntax.

### Reorganizing unused figures

Consolidate unused thesis images into a flat `images/gallery/` folder in
the local Overleaf clone. Referenced images stay in their chapter folders.
You can later move a gallery image into the appropriate chapter folder
when you need it.

From the toolkit directory, first generate and inspect the relocation plan:

```bash
thesis-tools --config integration/project.yaml gallery > gallery_plan.json
jq '{move_count, blocked, unresolved}' gallery_plan.json
```

The command is a dry run by default and scans the current thesis directly,
without requiring a saved inventory or reconciling figure definitions.
After reviewing the proposed moves, apply them:

```bash
thesis-tools --config integration/project.yaml gallery --apply > gallery_result.json
```

If unresolved LaTeX references block the operation, inspect them with
`jq '.unresolved | unique' gallery_plan.json`. Only after confirming that
they do not refer to images being moved, explicitly allow them:

```bash
thesis-tools --config integration/project.yaml gallery --apply --allow-unresolved > gallery_result.json
```

Run `gallery` again to verify that no additional moves are planned.
In the Overleaf Git clone, review `git status`, compile the thesis, then
stage and inspect the image changes before committing and pushing:

```bash
git add -A -- images/
git diff --cached --stat
git commit -m "Consolidate unused images into gallery"
git push
```

The scanner is static; custom macros and dynamic image paths need manual
review. Existing files are not overwritten. The gallery command does not
rewrite LaTeX or figure definitions, nor commit or push changes. For saved
inventories, collision handling and other safeguards, see
[gallery documentation](docs/gallery.md).

### Normalizing figure filenames

Use [rename-figures](docs/rename-figures.md) to plan lowercase ASCII image
names and update literal LaTeX references and the configured figure registry together. The default scope is
used images; add `--scope all` for the gallery as well. Review the saved
JSON plan before applying.

```bash
thesis-tools --config integration/project.yaml rename-figures > rename_plan.json
thesis-tools --config integration/project.yaml rename-figures --plan rename_plan.json --apply
```

## Updating

```bash
git pull --ff-only origin main
python -m pip install -e ".[test]"
python -m pytest -v
```

Run these commands from the repository root with the virtual environment activated.

## Current scope

Supported plot types include 1D and 2D histograms, scatter plots, line plots, error bars and heatmaps. YAML/JSON figure definitions and shared cosmetic settings drive rendering. Trusted Python style files can be enabled explicitly with `--trust-python-style`. Missing source data is registered for future recovery; image digitization is not implemented yet.

See [histogram templates](docs/histograms.md) for ROOT TH1/TH2 and ASCII bin-table examples.

Complex custom plots can use trusted Python generators; see [generator interface and ENC example](docs/generators.md).

Diagrams and photographs can be copied unchanged, resized to a target print resolution or annotated directly in YAML. See [static image processing](docs/static-images.md) and [image annotations](docs/image-annotations.md).

Python dataset extractors can transform raw measurement files into numerical arrays for standard plot templates. See [dataset extraction](docs/extractors.md).

Standard plot methods consume a shared `DatasetConfig`. For direct Python use without a project YAML, see the [Python plotting API and per-type configuration reference](docs/plotting-api.md). See [dataset configuration](docs/dataset-config.md) for mixed dataset types and the four-stage ENC line example.

See [IV histogram overlays](docs/iv-histograms.md) for directory extractors, shared histogram bins and statistical legends.

See [shared scientific libraries](docs/shared-library.md) and [dataset configuration](docs/dataset-config.md) for per-render caching and dynamic labels.

See [native CSV and tabular row filters](docs/csv-filters.md) for selecting datasets from a shared source table without Python extractors.

See [reference line overlays](docs/overlays.md) for identity lines, thresholds, finite segments and equal-axis scaling.


## Publish regenerated figures

See [Publishing generated figures](docs/publish.md) for the reviewed dry-run and apply workflow.

## Multi-panel figures

See [multi-panel layout and configuration](docs/multipanel.md) for declarative grids and the direct Python API.
