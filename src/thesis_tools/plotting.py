"""Render scientific plots with isolated Matplotlib style contexts."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from .config import merge, safe_output
from .data import load_dataset
from .static_images import IMAGE_TYPES, prepare_image
from .generators import draw_generator
from .histograms import draw_histogram_1d, draw_histogram_2d
from .validation import validate_dataset
from .provenance import manifest, write_manifest

TYPES = {"histogram_1d", "histogram_2d", "scatter", "line", "errorbar", "heatmap", "python"}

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
    loaded = [(ds, validate_dataset(kind, load_dataset(ds["source"], project["data"], kind=kind, project=project))) for ds in datasets]
    with plt.rc_context(style.get("rcParams", {})):
        fig, ax = plt.subplots(**style.get("figure", {}))
        try:
            if kind == "python":
                ax.set(**merge(merge(style.get("axes", {}), profile.get("axes", {})), figure.get("axes", {})))
                draw_generator(fig, ax, figure, project, style)
            for ds, data in loaded:
                options = merge(style.get("plot_types", {}).get(kind, {}), figure.get("parameters", {}))
                options = merge(options, ds.get("style", {}))
                if ds.get("label"):
                    options["label"] = ds["label"]
                if kind == "histogram_1d":
                    draw_histogram_1d(ax, data, options)
                elif kind == "histogram_2d":
                    image = draw_histogram_2d(ax, data, options)
                    colorbar = fig.colorbar(image, ax=ax)
                    if ds.get("label"):
                        colorbar.set_label(ds["label"])
                elif kind == "scatter":
                    ax.scatter(data["x"], data["y"], **options)
                elif kind == "line":
                    ax.plot(data["x"], data["y"], **options)
                elif kind == "errorbar":
                    ax.errorbar(data["x"], data["y"], xerr=data.get("xerr"), yerr=data.get("yerr"), **options)
                elif kind == "heatmap":
                    options.pop("label", None)
                    image = ax.imshow(data["values"], **options)
                    fig.colorbar(image, ax=ax)
            if kind != "python":
                axes = {}
                for ds, _ in loaded:
                    for key, value in ds.get("axes", {}).items():
                        if key not in ("xlabel", "ylabel"):
                            raise ValueError("Dataset axes supports xlabel and ylabel only")
                        if key in axes and axes[key] != value and key not in figure.get("axes", {}):
                            raise ValueError(f"Conflicting dataset {key}; specify figure axes")
                        axes[key] = value
                ax.set(**merge(axes, figure.get("axes", {})))
            if ax.get_legend() is None and ax.get_legend_handles_labels()[0]:
                legend = merge(style.get("legend", {}), profile.get("legend", {})) if kind == "python" else style.get("legend", {})
                ax.legend(**merge(legend, figure.get("legend", {})))
            if not dry_run:
                output.parent.mkdir(parents=True, exist_ok=True)
                fig.savefig(output, **style.get("export", {}))
                write_manifest(metadata, manifest(figure, project, output))
        finally:
            plt.close(fig)
    return output
