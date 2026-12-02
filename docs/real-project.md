# Testing an external thesis

Keep thesis source, data and generated figures outside the tools repository.
Create a local working directory with a project.yaml, style.yaml and figures.yaml.
Set project.root to the absolute thesis clone path, project.main_tex to the
actual entry point, data.root to your local scientific data directory, and
output.directory to a separate directory outside the thesis.

Start figures.yaml with schema_version: 1 and figures: {}.
Copy configs/style.yaml as your starting style.

Run:
```bash
thesis-tools --config /path/to/project.yaml scan
thesis-tools --config /path/to/project.yaml list --status used --format csv
thesis-tools --config /path/to/project.yaml init-config --image images/chapter_01/example.pdf --output /path/to/pilot.yaml
```

Repeat --image for each selected image. Existing definitions are preserved,
so start with an empty figures file for a small pilot. Review the generated
pilot.yaml and point config.figures in project.yaml to it. Classify each
entry, add original dataset paths and axis labels, then validate and render
one figure at a time with --id. Do not copy generated plots over originals
until scientific and visual review is complete. Unclassified entries are
not rendered. Static images should use type: static.

Static scanning cannot expand arbitrary TeX macros or replicate all TeX
search semantics. Inspect unresolved references before treating a figure
as unused.
