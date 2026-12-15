"""Declarative grid layout and reusable multi-panel composition."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from copy import deepcopy
import math

import matplotlib
from .config import merge
from .figure_sizing import figure_options
from .dataset_config import DatasetConfig, PLOT_TYPES
from .plot_api import prepare_datasets, resolve_dataset, draw_prepared, dataset_axes
from .palette import resolve_palette, palette_rcparams
from .overlays import validate_overlays


@dataclass(frozen=True)
class PanelConfig:
    """One panel's settings; position uses zero-based (row, column)."""
    id: str
    position: tuple | None = None
    rowspan: int = 1
    colspan: int = 1
    axes: dict = field(default_factory=dict)
    legend: dict = field(default_factory=dict)
    overlays: list = field(default_factory=list)
    shared_histogram_bins: bool = False
    style: dict = field(default_factory=dict)
    title: str | None = None
    label: str | None = None


@dataclass(frozen=True)
class FigureConfig:
    """Grid settings and optional shared legend, independent of data loading."""
    nrows: int
    ncols: int
    sharex: bool | str = False
    sharey: bool | str = False
    width_ratios: list | None = None
    height_ratios: list | None = None
    hspace: float | None = None
    wspace: float | None = None
    legend: dict = field(default_factory=dict)
    shared_labels: dict = field(default_factory=dict)


def _positive_int(value):
    return type(value) is int and value > 0


def _cells(position, rowspan, colspan, config):
    if (not isinstance(position, (list, tuple)) or len(position) != 2
            or any(type(v) is not int or v < 0 for v in position)
            or not _positive_int(rowspan) or not _positive_int(colspan)):
        raise ValueError("Panel position and spans require nonnegative integer coordinates and positive spans")
    r, c = position
    if r + rowspan > config.nrows or c + colspan > config.ncols:
        raise ValueError("Panel exceeds grid bounds")
    return {(i, j) for i in range(r, r + rowspan) for j in range(c, c + colspan)}


def grid_positions(config, panels):
    """Reserve explicit cells first, then assign automatic cells row-major."""
    if not _positive_int(config.nrows) or not _positive_int(config.ncols):
        raise ValueError("Grid dimensions must be positive integers")
    for value in (config.sharex, config.sharey):
        if type(value) is not bool and value not in ("all", "row", "col", "none"):
            raise ValueError("sharex/sharey must be boolean or all/row/col/none")
    for values, length in ((config.width_ratios, config.ncols), (config.height_ratios, config.nrows)):
        if values is not None and (not isinstance(values, (list, tuple)) or len(values) != length
                or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in values)):
            raise ValueError("Grid ratios must be positive finite numbers matching grid dimensions")
    for gap in (config.hspace, config.wspace):
        if gap is not None and (type(gap) not in (int, float) or not math.isfinite(gap) or gap < 0):
            raise ValueError("Grid spacing must be nonnegative and finite")
    if not panels or any(not isinstance(p.id, str) or not p.id for p in panels):
        raise ValueError("At least one named panel is required")
    if len({p.id for p in panels}) != len(panels):
        raise ValueError("Duplicate panel ID")
    occupied = set()
    positions = {}
    if not isinstance(config.legend, dict):
        raise ValueError("Figure legend must be a mapping")
    mode = config.legend.get("mode", "panel")
    if mode not in ("panel", "individual", "shared", "none"):
        raise ValueError("legend.mode must be individual, shared or none (panel is an alias)")
    if (not isinstance(config.shared_labels, dict) or set(config.shared_labels) - {"xlabel", "ylabel"}
            or any(not isinstance(v, str) for v in config.shared_labels.values())):
        raise ValueError("shared_labels supports string xlabel and ylabel")
    slot = config.legend.get("position")
    if slot is not None:
        if mode != "shared":
            raise ValueError("Legend position requires shared mode")
        occupied |= _cells(slot, 1, 1, config)
    for panel in panels:
        if not _positive_int(panel.rowspan) or not _positive_int(panel.colspan):
            raise ValueError("Panel spans must be positive integers")
        if panel.position is not None:
            cells = _cells(panel.position, panel.rowspan, panel.colspan, config)
            if occupied & cells:
                raise ValueError("Overlapping panel or legend cells")
            occupied |= cells
            positions[panel.id] = tuple(panel.position)
    for panel in panels:
        if panel.id in positions:
            continue
        for r in range(config.nrows):
            for c in range(config.ncols):
                if r + panel.rowspan > config.nrows or c + panel.colspan > config.ncols:
                    continue
                cells = _cells((r, c), panel.rowspan, panel.colspan, config)
                if not occupied & cells:
                    positions[panel.id] = (r, c)
                    occupied |= cells
                    break
            if panel.id in positions:
                break
        if panel.id not in positions:
            raise ValueError("No free grid cells for panel " + panel.id)
    return positions


def _multipanel_figure_options(style):
    """Use a layout-aware canvas unless explicitly opting out.

    Keep native Figure.layout and legacy constructor options compatible;
    layout_engine is a multipanel style alias for the native layout keyword.
    """
    options, _ = figure_options(style, allow_autosize=False)
    if "layout_engine" in options:
        engine = options.pop("layout_engine")
        if "layout" in options and options["layout"] != engine:
            raise ValueError("Conflicting figure.layout and figure.layout_engine")
        options["layout"] = engine
    legacy = any(key in options for key in ("tight_layout", "constrained_layout"))
    if "layout" in options:
        if legacy:
            raise ValueError("Use figure.layout or legacy layout options, not both")
        if options["layout"] is None:
            options["layout"] = "none"
        if options["layout"] not in ("constrained", "compressed", "tight", "none"):
            raise ValueError("figure.layout must be constrained, compressed, tight or none")
    elif not legacy:
        options["layout"] = "constrained"
    return options


def _create_multipanel_canvas(config, style):
    import matplotlib.pyplot as plt
    fig = plt.figure(**_multipanel_figure_options(style))
    try:
        # Keep explicit spacing and ratios on GridSpec, not subplots_adjust.
        # Both automatic engines consume GridSpec spacing directly.
        grid = fig.add_gridspec(config.nrows, config.ncols, width_ratios=config.width_ratios,
                               height_ratios=config.height_ratios, hspace=config.hspace,
                               wspace=config.wspace)
    except BaseException:
        plt.close(fig)
        raise
    return fig, grid


def panel_definitions(figure, global_style):
    """Resolve YAML panel defaults; return layout, figure style and panel mappings.

    The same mappings are consumed by classification, rendering and provenance.
    """
    if figure.get("datasets") or figure.get("generator"):
        raise ValueError("Multipanel figures use panels, not top-level datasets or generators")
    # Global cosmetics, multi-panel defaults, then explicit figure overrides.
    local_style = figure.get("style", {})
    profile = merge(global_style.get("multipanel", {}), local_style.get("multipanel", {}))
    style = merge(merge(global_style, profile), local_style)
    _multipanel_figure_options(style)
    layout = merge(style.get("layout", {}), figure.get("layout", {}))
    config = FigureConfig(**layout, legend=figure.get("legend", {}),
                          shared_labels=figure.get("shared_labels", {}))
    defaults = figure.get("panel_defaults", {})
    if not isinstance(defaults, dict):
        raise ValueError("panel_defaults must be a mapping")
    allowed_defaults = {"type", "title", "axes", "legend", "overlays", "style",
                        "source_defaults", "parameters", "statistics", "label_template",
                        "fit", "shared_histogram_bins", "datasets"}
    if set(defaults) - allowed_defaults:
        raise ValueError("Unknown panel_defaults keys: " + ", ".join(sorted(set(defaults) - allowed_defaults)))
    panels = figure.get("panels")
    if not isinstance(panels, list) or not panels:
        raise ValueError("Multipanel figures require a nonempty panels list")
    result = []
    for i, raw in enumerate(panels):
        if not isinstance(raw, dict):
            raise ValueError("Panel must be a mapping")
        allowed = {"id", "type", "position", "rowspan", "colspan", "title", "label", "axes",
                   "legend", "overlays", "style", "source_defaults", "parameters",
                   "statistics", "label_template", "fit", "shared_histogram_bins", "datasets"}
        if set(raw) - allowed:
            raise ValueError("Unknown panel keys: " + ", ".join(sorted(set(raw) - allowed)))
        effective = {k: deepcopy(figure[k]) for k in ("source_defaults", "parameters", "statistics",
                     "label_template", "fit", "shared_histogram_bins", "axes", "overlays") if k in figure}
        effective = merge(merge(effective, defaults), raw)
        if effective.get("type") not in PLOT_TYPES:
            raise ValueError("Panel requires a standard plot type")
        if not isinstance(effective.get("datasets"), list) or not effective["datasets"]:
            raise ValueError("Panel requires a nonempty datasets list")
        # Only per-panel artist defaults and axis/legend cosmetics are local.
        local = effective.get("style", {})
        if not isinstance(local, dict) or set(local) - {"plot_types", "palette", "axes", "legend", "overlay_styles"}:
            raise ValueError("Panel style supports plot_types, palette, axes, legend and overlay_styles")
        panel_style = merge(style, local)
        axes = merge(panel_style.get("axes", {}), effective.get("axes", {}))
        title = effective.get("title")
        if title is None:
            title = axes.pop("title", None)
        else:
            axes.pop("title", None)
        panel = PanelConfig(id=raw.get("id", f"panel_{i}"), position=raw.get("position"),
                            rowspan=raw.get("rowspan", 1), colspan=raw.get("colspan", 1),
                            axes=axes, legend=merge(panel_style.get("legend", {}), effective.get("legend", {})),
                            overlays=effective.get("overlays", []),
                            shared_histogram_bins=effective.get("shared_histogram_bins", False),
                            style=panel_style, title=title, label=raw.get("label"))
        validate_overlays(panel.overlays, style=panel_style)
        result.append((panel, effective))
    grid_positions(config, [p for p, _ in result])
    return config, style, result


def _sharing_key(mode, position, axis):
    if mode is True or mode == "all":
        return "all"
    if mode == "row":
        return position[0]
    if mode == "col":
        return position[1]
    return None


@contextmanager
def draw_multipanel_prepared(config, panels, *, style=None):
    """Compose resolved panel datasets. Yields (figure, axes_by_panel_id)."""
    import matplotlib.pyplot as plt
    style = style or {}
    panels = list(panels)
    positions = grid_positions(config, [p for p, _ in panels])
    groups = {"x": {}, "y": {}}
    # Reject conflicting explicit limits/scales/ticks on shared axes.
    settings = {}
    for p, pairs in panels:
        axes = dataset_axes(pairs, p.axes)
        for axis in ("x", "y"):
            key = _sharing_key(getattr(config, "share" + axis), positions[p.id], axis)
            if key is not None:
                shared = settings.setdefault((axis, key), {})
                for suffix in ("lim", "scale", "ticks", "_major_step"):
                    name = axis + suffix
                    if name in axes:
                        if name in shared and shared[name] != axes[name]:
                            raise ValueError("Conflicting shared axis setting: " + name)
                        shared[name] = axes[name]
    with matplotlib.rc_context(palette_rcparams(style, resolve_palette(style))):
        fig, grid = _create_multipanel_canvas(config, style)
        try:
            axes_by_id = {}
            mode = config.legend.get("mode", "panel")
            for p, pairs in panels:
                r, c = positions[p.id]
                keys = {a: _sharing_key(getattr(config, "share" + a), (r, c), a) for a in ("x", "y")}
                ax = fig.add_subplot(grid[r:r+p.rowspan, c:c+p.colspan],
                                     sharex=groups["x"].get(keys["x"]), sharey=groups["y"].get(keys["y"]))
                axes_by_id[p.id] = ax
                for a, key in keys.items():
                    if key is not None:
                        groups[a].setdefault(key, ax)
                axes = dict(p.axes)
                for a, key in keys.items():
                    axes.update(settings.get((a, key), {}))
                draw_prepared(fig, ax, pairs, axes=axes, overlays=p.overlays,
                              legend={k: v for k, v in p.legend.items() if k != "show"},
                              show_legend=mode in ("panel", "individual") and p.legend.get("show", True),
                              style=merge(style, p.style))
                if p.title is not None:
                    ax.set_title(p.title, **style.get("panel_title", {}))
                if p.label is not None:
                    label_style = {"x": 0.02, "y": 0.98, "ha": "left", "va": "top",
                                   **style.get("panel_label", {})}
                    x, y = label_style.pop("x"), label_style.pop("y")
                    ax.text(x, y, p.label, transform=ax.transAxes, **label_style)
            # Shared tick labels only at the outer edge, for actual occupied cells.
            for p, _ in panels:
                ax = axes_by_id[p.id]
                r, c = positions[p.id]
                for a in ("x", "y"):
                    key = _sharing_key(getattr(config, "share" + a), (r, c), a)
                    if key is None:
                        continue
                    others = [(q, positions[q.id]) for q, _ in panels if q.id != p.id
                              and _sharing_key(getattr(config, "share" + a), positions[q.id], a) == key]
                    if a == "x" and any(rr >= r+p.rowspan and cc < c+p.colspan and cc+q.colspan > c
                                         for q, (rr, cc) in others):
                        ax.tick_params(labelbottom=False)
                    if a == "y" and any(cc+q.colspan <= c and rr < r+p.rowspan and rr+q.rowspan > r
                                         for q, (rr, cc) in others):
                        ax.tick_params(labelleft=False)
            if mode == "shared":
                handles = {}
                for ax in axes_by_id.values():
                    for handle, label in zip(*ax.get_legend_handles_labels()):
                        handles.setdefault(label, handle)
                opts = merge(style.get("legend", {}), {k: v for k, v in config.legend.items()
                                                       if k not in ("mode", "position")})
                slot = config.legend.get("position")
                if slot is not None:
                    legend_ax = fig.add_subplot(grid[slot[0], slot[1]])
                    legend_ax.axis("off")
                    if handles:
                        opts.setdefault("loc", "center")
                        legend_ax.legend(list(handles.values()), list(handles), **opts)
                elif handles:
                    fig.legend(list(handles.values()), list(handles), **opts)
            # The automatic layout engine reserves physical space for these
            # artists at draw/save time, independent of the canvas height.
            # Do not supply normalized x/y positions or fixed margins.
            if "xlabel" in config.shared_labels:
                fig.supxlabel(config.shared_labels["xlabel"])
            if "ylabel" in config.shared_labels:
                fig.supylabel(config.shared_labels["ylabel"])
            yield fig, axes_by_id
        finally:
            plt.close(fig)


@contextmanager
def draw_multipanel(config, panels, *, style=None):
    """Direct Python API: panels are (PanelConfig, [(DatasetConfig, data), ...]).

    Build dataset configurations with from_arrays using the desired merged style.
    Panel style may override palette; no YAML or source files are required.
    """
    style = style or {}
    # Direct callers inherit the same cosmetic profile as file-based figures.
    style = merge(style, style.get("multipanel", {}))
    resolved = []
    for panel, pairs in panels:
        loaded = prepare_datasets(pairs, merge(style, panel.style),
                                  shared_histogram_bins=panel.shared_histogram_bins,
                                  axes=panel.axes)
        resolved.append((panel, [(resolve_dataset(cfg, data)[0], data) for cfg, data in loaded]))
    with draw_multipanel_prepared(config, resolved, style=style) as result:
        yield result
