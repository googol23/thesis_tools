"""Render scientific plots with isolated Matplotlib style contexts."""
import matplotlib
matplotlib.use("Agg")
from .config import merge, safe_output
from .axes import configure_axes
from .figure_sizing import figure_options, autosize_figure, figure_export_options
from .overlays import draw_overlays, validate_overlays
from .data import load_dataset
from .extraction_context import ExtractionContext
from .static_images import IMAGE_TYPES, prepare_image
from .generators import draw_generator
from .dataset_config import DatasetConfig, PLOT_TYPES
from .plot_api import prepare_datasets, resolve_dataset, figure_context, draw_prepared
from .provenance import manifest, write_manifest

from .multipanel import panel_definitions, draw_multipanel_prepared

TYPES = PLOT_TYPES | {'python', 'multipanel'}

def render_multipanel(figure, project, *, overwrite=False, dry_run=False):
    config, style, definitions = panel_definitions(figure, project["style"])
    output = safe_output(project["output"], figure["output"])
    metadata = output.with_name(output.name + ".json")
    if (output.exists() or metadata.exists()) and not overwrite:
        raise FileExistsError(output)
    context = ExtractionContext()
    resolved = []
    index = 0
    for panel, definition in definitions:
        loaded = []
        first = index
        for ds in definition["datasets"]:
            cfg = DatasetConfig.from_mapping(ds, definition, panel.style)
            context.begin_dataset(index, cfg.id)
            context.record_metadata("panel_id", panel.id)
            data = load_dataset(cfg.source, project["data"], kind=cfg.kind,
                                project=project, context=context)
            loaded.append((cfg, data))
            index += 1
        loaded = prepare_datasets(loaded, panel.style, shared_histogram_bins=panel.shared_histogram_bins,
                                  axes=panel.axes)
        pairs = []
        for offset, (cfg, data) in enumerate(loaded):
            context.select_dataset(first + offset)
            cfg, stats = resolve_dataset(cfg, data, context.metadata[str(first + offset)]["values"])
            for name, value in stats.items():
                context.record_metadata(name, value)
            pairs.append((cfg, data))
        resolved.append((panel, pairs))
    with draw_multipanel_prepared(config, resolved, style=style) as (fig, _):
        if not dry_run:
            output.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(output, **style.get("export", {}))
            record = manifest(figure, project, output)
            record["extraction_metadata"] = context.snapshot()
            write_manifest(metadata, record)
    return output


def render(figure, project, *, overwrite=False, dry_run=False):
    kind = figure["type"]
    if kind == "multipanel":
        return render_multipanel(figure, project, overwrite=overwrite, dry_run=dry_run)
    if kind in IMAGE_TYPES:
        output, info = prepare_image(figure, project, overwrite=overwrite, dry_run=dry_run)
        if not dry_run:
            record = manifest(figure, project, output)
            record["image_processing"] = info
            write_manifest(output.with_name(output.name + ".json"), record)
        return output
    if kind not in TYPES:
        raise ValueError(f"Unsupported plot type: {kind}")
    style = merge(project["style"], figure.get("style", {}))
    profile = {}
    if kind == "python":
        profile_name = figure["generator"].get("style_profile", "")
        profile = style.get("generators", {}).get(profile_name, {})
        style["figure"] = merge(merge(project["style"].get("figure", {}), profile.get("figure", {})),
                                figure.get("style", {}).get("figure", {}))
        figure_options(style, allow_autosize=False)
    output = safe_output(project["output"], figure["output"])
    metadata = output.with_name(output.name + ".json")
    if (output.exists() or metadata.exists()) and not overwrite:
        raise FileExistsError(output)
    datasets = figure.get("datasets", [])
    if kind == "python" and datasets:
        raise ValueError("Python generators use generator.inputs instead of datasets")
    if kind != "python" and not datasets:
        raise ValueError("At least one dataset is required")
    overlays = figure.get("overlays", [])
    # Generator profiles may override shared defaults; figure style wins.
    overlay_style = merge(merge(project["style"], profile), figure.get("style", {}))
    validate_overlays(overlays, style=overlay_style)
    configs = [DatasetConfig.from_mapping(ds, figure, style) for ds in datasets]
    context = ExtractionContext()
    loaded = []
    for index, cfg in enumerate(configs):
        context.begin_dataset(index, cfg.id)
        data = load_dataset(cfg.source, project["data"], kind=cfg.kind,
                            project=project, context=context)
        loaded.append((cfg, data))
    loaded = prepare_datasets(loaded, style, shared_histogram_bins=figure.get("shared_histogram_bins", False),
                              axes=figure.get("axes", {}))
    resolved = []
    for index, (cfg, data) in enumerate(loaded):
        # Revisit the existing metadata without resetting extractor records.
        context.select_dataset(index)
        fields = context.metadata[str(index)]["values"]
        cfg, stats = resolve_dataset(cfg, data, fields)
        for name, value in stats.items():
            context.record_metadata(name, value)
        resolved.append((cfg, data))
    loaded = resolved
    with figure_context(style) as (fig, ax):
        if kind == "python":
            configure_axes(ax, merge(merge(style.get("axes", {}), profile.get("axes", {})), figure.get("axes", {})))
            draw_generator(fig, ax, figure, project, style)
            draw_overlays(ax, overlays, style=overlay_style)
            if ax.get_legend() is None and ax.get_legend_handles_labels()[0]:
                legend = merge(style.get("legend", {}), profile.get("legend", {}))
                ax.legend(**merge(legend, figure.get("legend", {})))
        else:
            draw_prepared(fig, ax, loaded, axes=figure.get("axes", {}), overlays=overlays,
                          legend=merge(style.get("legend", {}), figure.get("legend", {})),
                          style=overlay_style)
            autosize_figure(fig, ax, style)
        if not dry_run:
            output.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(output, **figure_export_options(fig, style))
            record = manifest(figure, project, output)
            record["extraction_metadata"] = context.snapshot()
            write_manifest(metadata, record)
    return output
