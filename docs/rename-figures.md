# Portable figure filenames

The default scope includes images referenced by any scanned TeX file, including
inactive chapters. Use --scope all to include unreferenced images and gallery
files. Only basenames are renamed; directories and image contents are unchanged.
Names use lowercase ASCII letters, digits, underscores and hyphens, with a
single dot before the lowercase extension. Accents are transliterated where
possible; other characters become separators or are dropped. Collisions receive
a deterministic suffix; existing files are not overwritten.

```bash
thesis-tools --config integration/project.yaml rename-figures > rename_plan.json
jq '{rename_count, renames, tex_changes, registry_changes, unresolved}' rename_plan.json
thesis-tools --config integration/project.yaml rename-figures --plan rename_plan.json --apply > rename_result.json
```

For all images, specify --scope all on both commands. Apply requires an unchanged
reviewed plan, including file hashes. Unresolved references block apply unless
--allow-unresolved is explicitly supplied after review. Literal includegraphics
arguments are rewritten to explicit thesis-root-relative paths with extensions;
comments, captions, labels and other text remain unchanged. The static inventory
does not expand macros, custom commands, verbatim environments or conditional
TeX. Review these manually and compile before publishing. The command checks
reference resolution after applying and attempts rollback on failure. Use a
clean Git checkpoint and do not edit the project concurrently. Hard links must
be supported on the local filesystem.

The configured figure registry (config.figures in project.yaml) is updated
in the same operation. The plan lists registry_changes, including old and
new IDs, original_image and output paths. IDs are normalized from the existing unique figure IDs, using lowercase ASCII
and underscores, independently of the original image basename. Matching uses
original_image exclusively, so multiple split definitions all receive the new
original path while retaining their separate identities.
Collisions receive a deterministic suffix. Existing definitions are retained,
including datasets, styles, extractors and comments. Output paths following
the old image stem are updated while retaining their rendering extension;
custom output basenames are normalized independently, preserving their distinct
names and directories. Other arbitrary path strings are not
rewritten. Shared original_image values are supported by registry reconciliation. JSON and
CSV reports expose figure_ids and figure_statuses; figure_id remains populated
only for a single match. Mixed statuses are reported as mixed.
The registry hash is part of the reviewed plan and registry edits participate
in rollback. Complex aliases/merge keys that cannot be edited safely are
rejected. Back up the local registry before applying. Regenerate older plans
after upgrading (plan schema version 5). Generated artifacts are not renamed;
render again with the new IDs. Commit the image and TeX changes together in
the Overleaf clone after reviewing git diff and compiling. Keep private
registry files outside the public toolkit repository.


## Custom destinations and existing output names

Keep the existing registry as the source of scientific configuration.
The plan reports output_name_suggestions for images with exactly one
matching definition and an output in the same directory. To prefer these
names automatically, use --prefer-output-names during planning. The original
image extension is retained; no format conversion occurs. Shared original
images are not assigned one of their split outputs automatically.

For manual choices, create a JSON mapping, e.g.:

```json
{"images/chapter_02/ADC_comparison2.png": "images/chapter_02/adc_comparison.png"}
```

```bash
thesis-tools --config integration/project.yaml rename-figures --destinations rename_overrides.json > rename_plan.json
thesis-tools --config integration/project.yaml rename-figures --plan rename_plan.json --apply
```

Overrides must be same-directory portable filenames with the original
extension lowercased. Explicit destination collisions fail rather than
silently changing the requested name. The complete plan is regenerated
and verified at apply. Do not edit derived plan sections directly.
Inventory-derived IDs follow the new image path; custom IDs are normalized
independently. Split definitions retain distinct identities. Existing
scientific configuration, comments and fields without explicit outputs
remain unchanged.

If an override source is outside the selected inventory, the error lists
all offending paths. Existing unused images require --scope all; missing
paths include possible filename matches when available (for example after
a gallery relocation). Suggestions are diagnostic only, never automatic
path substitutions. Correct the override file and generate a fresh plan.

Explicit overrides also align the output basename for a single matching
figure definition when its output is in the original image directory,
retaining the output extension. Multiple split definitions retain their
individual output basenames (normalized for portability). Outputs in other
directories retain their independently chosen basenames. Regenerate the
reviewed plan after upgrading.
