# Organize unused thesis images

The gallery command uses the same inventory scanner as list/report.
It moves unused images into a flat images/gallery directory in the
configured thesis root, not into the toolkit's generated output.

```bash
thesis-tools --config integration/project.yaml gallery
thesis-tools --config integration/project.yaml gallery --apply
```

Dry run is the default and prints a JSON source/destination mapping.
Optionally restrict the candidates to a saved, unfiltered or unused-only
JSON inventory:

```bash
thesis-tools --config integration/project.yaml list --status unused --format json > inventory-unused.json
thesis-tools --config integration/project.yaml gallery --inventory inventory-unused.json
thesis-tools --config integration/project.yaml gallery --inventory inventory-unused.json --apply
```

A fresh scan always rechecks usage. References found in inactive TeX files
are also protected. Existing gallery images are not moved again. Duplicate
basenames receive a deterministic suffix, and existing files are never
overwritten. Unresolved references block apply unless explicitly accepted
with --allow-unresolved after review. The scanner is static: macro-generated
paths, custom commands and non-TeX references are not guaranteed detectable.
Review the plan, keep a Git checkpoint and compile before pushing.

Moves use hard links and unlink on the same filesystem; failures trigger
rollback of completed moves. Filesystems without hard-link support fail
rather than silently copying. The command does not edit TeX, delete empty
directories, modify figure configuration or commit/push Git changes.
The mapping reports affected figure IDs; update original_image and any
related source/output paths manually if retaining those figure definitions.
