"""Render scientific plots with isolated Matplotlib style contexts."""
import matplotlib
matplotlib.use("Agg")
from .config import merge, safe_output
from .axes import configure_axes
from .overlays import draw_overlays, validate_overlays
from .data import load_dataset
from .extraction_context import ExtractionContext
from .static_images import IMAGE_TYPES, prepare_image
from .generators import draw_generator
from .dataset_config import DatasetConfig, PLOT_TYPES
from .plot_api import prepare_datasets, resolve_dataset, figure_context, draw_prepared
from .provenance import manifest, write_manifest

TYPES = PLOT_TYPES | {'python'}

def render(figure, project, *, overwrite=False, dry_run=False):
    kind = figure["type"]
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
    validate_overlays(overlays)
    configs = [DatasetConfig.from_mapping(ds, figure, style) for ds in datasets]
    context = ExtractionContext()
    loaded = []
    for index, cfg in enumerate(configs):
        context.begin_dataset(index, cfg.id)
        data = load_dataset(cfg.source, project["data"], kind=cfg.kind,
                            project=project, context=context)
        loaded.append((cfg, data))
    loaded = prepare_datasets(loaded, style, shared_histogram_bins=figure.get("shared_histogram_bins", False))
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
            draw_overlays(ax, overlays)
            if ax.get_legend() is None and ax.get_legend_handles_labels()[0]:
                legend = merge(style.get("legend", {}), profile.get("legend", {}))
                ax.legend(**merge(legend, figure.get("legend", {})))
        else:
            draw_prepared(fig, ax, loaded, axes=figure.get("axes", {}), overlays=overlays,
                          legend=merge(style.get("legend", {}), figure.get("legend", {})))
        if not dry_run:
            output.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(output, **style.get("export", {}))
            record = manifest(figure, project, output)
            record["extraction_metadata"] = context.snapshot()
            write_manifest(metadata, record)
    return output
