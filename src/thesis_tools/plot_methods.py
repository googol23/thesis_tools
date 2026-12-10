"""Reusable drawing methods accepting a resolved DatasetConfig."""
import numpy as np
from .histograms import draw_histogram_1d, draw_histogram_2d


def draw_line(fig, ax, data, config):
    """Draw x/y as a line; return the list of Line2D artists."""
    return ax.plot(data["x"], data["y"], **config.artist_options())


def draw_scatter(fig, ax, data, config):
    """Draw x/y as points; return a PathCollection. Errors are not drawn."""
    return ax.scatter(data["x"], data["y"], **config.artist_options())


def draw_errorbar(fig, ax, data, config):
    """Draw x/y and optional xerr/yerr; return an ErrorbarContainer."""
    return ax.errorbar(data["x"], data["y"], xerr=data.get("xerr"),
                       yerr=data.get("yerr"), **config.artist_options())


def histogram_statistics(data):
    """Return scalar statistics without changing binning or samples."""
    if "edges" in data:
        if not all(key in data for key in ("root_mean", "root_sigma", "root_entries")):
            raise ValueError("Pre-binned statistics require valid stored ROOT moments")
        return {"mean": float(data["root_mean"]), "sigma": float(data["root_sigma"]),
                "entries": float(data["root_entries"])}
    if "weights" in data:
        raise ValueError("Sample statistics require unweighted raw histogram data")
    x = data["x"]
    n = len(x)
    return {"mean": float(np.mean(x)),
            "sigma": float(np.std(x, ddof=1)) if n > 1 else 0.,
            "entries": n}


def resolve_histogram_label(config, data, metadata):
    """Resolve explicit templates first; preserve existing automatic labels."""
    from dataclasses import replace
    stats = histogram_statistics(data) if config.statistics or config.fit is not None else {}
    result = None
    if config.fit is not None:
        from .fitting import fit_histogram, FitError
        import warnings
        stats.update(raw_mean=stats["mean"], raw_sigma=stats["sigma"])
        try:
            result = fit_histogram(data, config.fit, config.options)
        except FitError as exc:
            if config.fit["on_failure"] != "raw":
                raise ValueError(f"{config.id}: {exc}") from exc
            warnings.warn(f"{config.id}: {exc}; displaying raw statistics", UserWarning)
            stats.update(fit_success=False, fit_model=config.fit["model"],
                         fit_error=str(exc), statistics_source="raw_fallback")
            # An explicit fit-only template must never label raw values as fitted.
            prefix = config.label or config.id
            label = f"{prefix}: N={stats['entries']}, μ={stats['mean']:.3g}, σ={stats['sigma']:.3g} (raw; fit failed)"
            resolved = replace(config, label=label, options={**config.options, "label": label})
            return replace(resolved, statistics=False, label_template=None, fit=None), stats
        stats.update(result)
        stats.update(mean=result["fit_mean"], sigma=result["fit_sigma"],
                     statistics_source="fit")
    fields = {**metadata, **stats, "label": config.label or config.id,
              "id": config.id}
    if config.label_template is not None:
        resolved = config.resolve_label(fields)
    elif config.statistics:
        prefix = fields["label"]
        mean, sigma = stats["mean"], stats["sigma"]
        count = "" if "edges" in data else f"N={stats['entries']}, "
        label = f"{prefix}: {count}μ={mean:.3g}, σ={sigma:.3g}"
        resolved = replace(config, label=label, options={**config.options, "label": label})
    else:
        resolved = config
    draw_options = None
    if result is not None and config.fit["draw"]:
        draw_options = dict(config.fit)
        legend = config.fit["legend"]
        draw_options["legend_label"] = (legend["label"].format(label=config.label or config.id,
                                                              id=config.id)
                                        if legend["show"] else "_nolegend_")
    return replace(resolved, statistics=False, label_template=None, fit=None,
                   fit_result=result, fit_draw_options=draw_options), stats


def draw_histogram(fig, ax, data, config):
    """Draw raw samples or pre-binned 1D data, with optional statistics/fit.

    Return ax.hist's tuple for raw samples or a StepPatch for pre-binned data."""
    # Direct callers retain the same label behavior as the render pipeline.
    if config.statistics or config.label_template is not None or config.fit is not None:
        config, _ = resolve_histogram_label(config, data, {})
    options = config.artist_options()
    artist = draw_histogram_1d(ax, data, options)
    if config.fit_result is not None and config.fit_draw_options is not None:
        from .fitting import evaluate_fit_curve
        draw = config.fit_draw_options
        x, y = evaluate_fit_curve(config.fit_result, draw, options)
        # ax.hist returns (counts, edges, patches). Use the actual histogram
        # color, including automatic Matplotlib color cycling.
        patch = artist[2][0]
        color = patch.get_edgecolor() if options.get("histtype", "bar") == "step" else patch.get_facecolor()
        style = {"color": color, "linestyle": "--", "linewidth": 1.8,
                 "zorder": 3, **draw["style"], "label": draw["legend_label"]}
        if options.get("orientation", "vertical") == "horizontal":
            ax.plot(y, x, **style)
        else:
            ax.plot(x, y, **style)
    return artist


def draw_histogram2d(fig, ax, data, config):
    """Draw raw x/y events or a pre-binned grid; return the QuadMesh.

    Adds a colorbar; config.label supplies its label."""
    image = draw_histogram_2d(ax, data, config.artist_options())
    colorbar = fig.colorbar(image, ax=ax)
    if config.label:
        colorbar.set_label(config.label)
    return image


def draw_heatmap(fig, ax, data, config):
    """Draw a 2D values array with imshow; return the AxesImage.

    Adds an unlabeled colorbar."""
    options = config.artist_options()
    options.pop("label", None)
    image = ax.imshow(data["values"], **options)
    fig.colorbar(image, ax=ax)
    return image


METHODS = {"line": draw_line, "scatter": draw_scatter, "errorbar": draw_errorbar,
           "histogram_1d": draw_histogram, "histogram_2d": draw_histogram2d,
           "heatmap": draw_heatmap}


def draw_dataset(fig, ax, data, config):
    """Dispatch a resolved DatasetConfig to the corresponding drawing method."""
    return METHODS[config.kind](fig, ax, data, config)
