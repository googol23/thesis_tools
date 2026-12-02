"""Render scientific plots with isolated Matplotlib style contexts."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from .config import merge, safe_output
from .data import load_dataset
from .validation import validate_dataset
from .provenance import manifest, write_manifest

TYPES = {"histogram_1d", "histogram_2d", "scatter", "line", "errorbar", "heatmap"}

def render(figure, project, *, overwrite=False, dry_run=False):
    kind = figure["type"]
    if kind not in TYPES:
        raise ValueError(f"Unsupported plot type: {kind}")
    style = merge(project["style"], figure.get("style", {}))
    output = safe_output(project["output"], figure["output"])
    metadata = output.with_name(output.name + ".json")
    if (output.exists() or metadata.exists()) and not overwrite:
        raise FileExistsError(output)
    datasets = figure["datasets"]
    if not datasets:
        raise ValueError("At least one dataset is required")
    loaded = [(ds, validate_dataset(kind, load_dataset(ds["source"], project["data"]))) for ds in datasets]
    with plt.rc_context(style.get("rcParams", {})):
        fig, ax = plt.subplots(**style.get("figure", {}))
        try:
            for ds, data in loaded:
                options = merge(style.get("plot_types", {}).get(kind, {}), figure.get("parameters", {}))
                options = merge(options, ds.get("style", {}))
                if ds.get("label"):
                    options["label"] = ds["label"]
                if kind == "histogram_1d":
                    if "edges" in data:
                        options.pop("histtype", None)
                        if any(k in options for k in ("bins", "range", "density")):
                            raise ValueError("Pre-binned histogram cannot be rebinned or normalized implicitly")
                        ax.stairs(data["values"], data["edges"], **options)
                    else:
                        ax.hist(data["x"], weights=data.get("weights"), **options)
                elif kind == "histogram_2d":
                    options.pop("label", None)
                    image = ax.hist2d(data["x"], data["y"], weights=data.get("weights"), **options)[3]
                    fig.colorbar(image, ax=ax)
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
            ax.set(**figure.get("axes", {}))
            if ax.get_legend_handles_labels()[0]:
                ax.legend(**figure.get("legend", {}))
            if not dry_run:
                output.parent.mkdir(parents=True, exist_ok=True)
                fig.savefig(output, **style.get("export", {}))
                write_manifest(metadata, manifest(figure, project, output))
        finally:
            plt.close(fig)
    return output
