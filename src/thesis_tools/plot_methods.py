"""Reusable drawing methods accepting a resolved DatasetConfig."""
import numpy as np
from .histograms import draw_histogram_1d, draw_histogram_2d


def draw_line(fig, ax, data, config):
    return ax.plot(data["x"], data["y"], **config.artist_options())


def draw_scatter(fig, ax, data, config):
    return ax.scatter(data["x"], data["y"], **config.artist_options())


def draw_errorbar(fig, ax, data, config):
    return ax.errorbar(data["x"], data["y"], xerr=data.get("xerr"),
                       yerr=data.get("yerr"), **config.artist_options())


def draw_histogram(fig, ax, data, config):
    options = config.artist_options()
    if config.statistics:
        prefix = config.label or config.id
        if "edges" in data:
            if not all(key in data for key in ("root_mean", "root_sigma", "root_entries")):
                raise ValueError("Pre-binned statistics require valid stored ROOT moments")
            mean, sigma = float(data["root_mean"]), float(data["root_sigma"])
            options["label"] = f"{prefix}: μ={mean:.3g}, σ={sigma:.3g}"
        else:
            if "weights" in data:
                raise ValueError("Sample statistics require unweighted raw histogram data")
            x = data["x"]
            n = len(x)
            sigma = np.std(x, ddof=1) if n > 1 else 0.
            options["label"] = f"{prefix}: N={n}, μ={np.mean(x):.3g}, σ={sigma:.3g}"
    return draw_histogram_1d(ax, data, options)


def draw_histogram2d(fig, ax, data, config):
    image = draw_histogram_2d(ax, data, config.artist_options())
    colorbar = fig.colorbar(image, ax=ax)
    if config.label:
        colorbar.set_label(config.label)
    return image


def draw_heatmap(fig, ax, data, config):
    options = config.artist_options()
    options.pop("label", None)
    image = ax.imshow(data["values"], **options)
    fig.colorbar(image, ax=ax)
    return image


METHODS = {"line": draw_line, "scatter": draw_scatter, "errorbar": draw_errorbar,
           "histogram_1d": draw_histogram, "histogram_2d": draw_histogram2d,
           "heatmap": draw_heatmap}


def draw_dataset(fig, ax, data, config):
    return METHODS[config.kind](fig, ax, data, config)
