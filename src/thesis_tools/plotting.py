"""Render scientific plots with isolated Matplotlib style contexts."""
import matplotlib
import numpy as np
from dataclasses import replace
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from .config import merge, safe_output
from .axes import configure_axes
from .overlays import draw_overlays, validate_overlays
from .data import load_dataset
from .extraction_context import ExtractionContext
from .static_images import IMAGE_TYPES, prepare_image
from .generators import draw_generator
from .dataset_config import DatasetConfig, PLOT_TYPES
from .plot_methods import draw_dataset, resolve_histogram_label
from .validation import validate_dataset
from .palette import resolve_palette, assign_colors, palette_rcparams, color_metadata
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
    palette = resolve_palette(style)
    configs = assign_colors([DatasetConfig.from_mapping(ds, figure, style) for ds in datasets], palette)
    context = ExtractionContext()
    loaded = []
    for index, cfg in enumerate(configs):
        context.begin_dataset(index, cfg.id)
        data = load_dataset(cfg.source, project["data"], kind=cfg.kind,
                            project=project, context=context)
        data = validate_dataset(cfg.kind, data)
        loaded.append((cfg, data))
    if figure.get("shared_histogram_bins", False):
        if not loaded or any(cfg.kind != "histogram_1d" or "edges" in data for cfg, data in loaded):
            raise ValueError("shared_histogram_bins requires raw 1D histogram datasets")
        first = loaded[0][0].options
        bins, limits = first.get("bins", 10), first.get("range")
        for cfg, _ in loaded:
            if not np.array_equal(cfg.options.get("bins", 10), bins) or not np.array_equal(cfg.options.get("range"), limits):
                raise ValueError("Shared histogram bins require identical bins and range options")
        edges = np.histogram_bin_edges(np.concatenate([data["x"] for _, data in loaded]),
                                       bins=bins, range=limits)
        loaded = [(replace(cfg, options={**cfg.options, "bins": edges}), data) for cfg, data in loaded]
    resolved = []
    for index, (cfg, data) in enumerate(loaded):
        # Revisit the existing metadata without resetting extractor records.
        context.select_dataset(index)
        fields = context.metadata[str(index)]["values"]
        if cfg.kind == "histogram_1d":
            cfg, stats = resolve_histogram_label(cfg, data, fields)
            for name, value in stats.items():
                context.record_metadata(name, value)
        else:
            cfg = cfg.resolve_label({**fields, "label": cfg.label or cfg.id, "id": cfg.id})
        context.record_metadata("resolved_label", cfg.label)
        for name, value in color_metadata(cfg).items():
            context.record_metadata(name, value)
        resolved.append((cfg, data))
    loaded = resolved
    with plt.rc_context(palette_rcparams(style, palette)):
        fig, ax = plt.subplots(**style.get("figure", {}))
        try:
            if kind == "python":
                configure_axes(ax, merge(merge(style.get("axes", {}), profile.get("axes", {})), figure.get("axes", {})))
                draw_generator(fig, ax, figure, project, style)
            for cfg, data in loaded:
                draw_dataset(fig, ax, data, cfg)
            if kind != "python":
                axes = {}
                for cfg, _ in loaded:
                    for key, value in cfg.axes.items():
                        if key not in ("xlabel", "ylabel"):
                            raise ValueError("Dataset axes supports xlabel and ylabel only")
                        if key in axes and axes[key] != value and key not in figure.get("axes", {}):
                            raise ValueError(f"Conflicting dataset {key}; specify figure axes")
                        axes[key] = value
                configure_axes(ax, merge(axes, figure.get("axes", {})))
            draw_overlays(ax, overlays)
            if ax.get_legend() is None and ax.get_legend_handles_labels()[0]:
                legend = merge(style.get("legend", {}), profile.get("legend", {})) if kind == "python" else style.get("legend", {})
                ax.legend(**merge(legend, figure.get("legend", {})))
            if not dry_run:
                output.parent.mkdir(parents=True, exist_ok=True)
                fig.savefig(output, **style.get("export", {}))
                record = manifest(figure, project, output)
                record["extraction_metadata"] = context.snapshot()
                write_manifest(metadata, record)
        finally:
            plt.close(fig)
    return output
