"""Reusable drawing methods accepting a resolved DatasetConfig."""
from .histograms import draw_histogram_1d, draw_histogram_2d


def draw_line(fig, ax, data, config):
    return ax.plot(data["x"], data["y"], **config.artist_options())


def draw_scatter(fig, ax, data, config):
    return ax.scatter(data["x"], data["y"], **config.artist_options())


def draw_errorbar(fig, ax, data, config):
    return ax.errorbar(data["x"], data["y"], xerr=data.get("xerr"),
                       yerr=data.get("yerr"), **config.artist_options())


def draw_histogram(fig, ax, data, config):
    return draw_histogram_1d(ax, data, config.artist_options())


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
