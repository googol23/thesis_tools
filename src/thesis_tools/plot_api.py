"""File-independent figure composition, shared with the thesis renderer."""
from contextlib import contextmanager
from dataclasses import replace
from copy import deepcopy

import matplotlib
import numpy as np
from .axes import configure_axes
from .figure_sizing import figure_options, autosize_figure
from .config import merge
from .overlays import draw_overlays, validate_overlays
from .palette import (assign_colors, assign_proximity_colors, palette_rcparams,
                      resolve_palette, color_metadata)
from .plot_methods import draw_dataset, resolve_histogram_label
from .validation import validate_dataset


def prepare_datasets(datasets, style, *, shared_histogram_bins=False, axes=None):
    """Validate (DatasetConfig, data) pairs, assign colors and share raw bins.

    Return new pairs; never modify caller arrays or configuration mappings.
    Data arrays are read-only by convention, not copied unnecessarily.
    """
    pairs = list(datasets)
    palette = resolve_palette(style)
    configs = assign_colors([cfg for cfg, _ in pairs], palette)
    loaded = [(cfg, validate_dataset(cfg.kind, data))
              for cfg, (_, data) in zip(configs, pairs)]
    if palette["assignment"] == "proximity":
        loaded = assign_proximity_colors(loaded, palette, axes)
    if shared_histogram_bins:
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
    return loaded


def resolve_dataset(config, data, metadata=None):
    """Resolve labels, statistics and fits; return (configuration, metadata)."""
    fields = metadata or {}
    if config.kind == "histogram_1d":
        config, stats = resolve_histogram_label(config, data, fields)
    else:
        config = config.resolve_label({**fields, "label": config.label or config.id,
                                       "id": config.id})
        stats = {}
    return config, {**stats, "resolved_label": config.label, **color_metadata(config)}


def dataset_axes(datasets, axes):
    """Merge dataset xlabel/ylabel; explicit figure axes resolve conflicts."""
    resolved = {}
    for cfg, _ in datasets:
        for key, value in cfg.axes.items():
            if key not in ("xlabel", "ylabel"):
                raise ValueError("Dataset axes supports xlabel and ylabel only")
            if key in resolved and resolved[key] != value and key not in axes:
                raise ValueError(f"Conflicting dataset {key}; specify figure axes")
            resolved[key] = value
    return merge(resolved, axes)


@contextmanager
def figure_context(style):
    """Create (fig, ax) with isolated global style; close the figure on exit.

    Save or display inside this context. Backend selection is left to callers.
    """
    import matplotlib.pyplot as plt
    with matplotlib.rc_context(palette_rcparams(style, resolve_palette(style))):
        options, _ = figure_options(style)
        fig, ax = plt.subplots(**options)
        try:
            yield fig, ax
        finally:
            plt.close(fig)


def draw_prepared(fig, ax, datasets, *, axes=None, overlays=None, legend=None, show_legend=True,
                  style=None):
    """Draw resolved datasets onto caller-owned axes and finalize decorations."""
    axes = dataset_axes(datasets, axes or {})
    overlays = [] if overlays is None else overlays
    validate_overlays(overlays, style=style)
    artists = [draw_dataset(fig, ax, data, cfg) for cfg, data in datasets]
    configure_axes(ax, axes)
    draw_overlays(ax, overlays, style=style)
    if show_legend and ax.get_legend() is None and ax.get_legend_handles_labels()[0]:
        ax.legend(**(legend or {}))
    return artists


@contextmanager
def draw_figure(datasets, *, style=None, axes=None, legend=None, overlays=None,
                shared_histogram_bins=False, metadata=None):
    """Compose in-memory arrays using the same preparation as YAML rendering.

    datasets: iterable of (DatasetConfig, data mapping) pairs. Build configs
    using DatasetConfig.from_arrays with the same global style mapping.
    metadata: optional sequence of scalar metadata dictionaries, one per pair.
    Yields (fig, ax); use fig.savefig inside the context. No filesystem reads,
    extraction, provenance files or global backend changes are performed.
    """
    style = deepcopy(style or {})
    loaded = prepare_datasets(datasets, style, shared_histogram_bins=shared_histogram_bins,
                              axes=axes)
    fields = [{} for _ in loaded] if metadata is None else list(metadata)
    if len(fields) != len(loaded):
        raise ValueError("metadata must contain one mapping per dataset")
    resolved = [(resolve_dataset(cfg, data, field)[0], data)
                for (cfg, data), field in zip(loaded, fields)]
    with figure_context(style) as (fig, ax):
        draw_prepared(fig, ax, resolved, axes=axes, overlays=overlays,
                      legend=merge(style.get("legend", {}), legend or {}), style=style)
        autosize_figure(fig, ax, style)
        yield fig, ax
