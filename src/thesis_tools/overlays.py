"""Reference artists independent of scientific datasets and autoscaling."""
import math
from matplotlib.lines import Line2D

FIELDS = {"line": {"slope", "intercept"}, "vline": {"x"},
          "hline": {"y"}, "segment": {"start", "end"},
          "box": {"start", "end"}}


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Overlay {name} must be a finite number")
    return float(value)


def validate_overlays(overlays):
    if not isinstance(overlays, list):
        raise ValueError("overlays must be a list")
    result = []
    for item in overlays:
        if not isinstance(item, dict):
            raise ValueError("Each overlay must be a mapping")
        kind = item.get("type")
        if not isinstance(kind, str) or kind not in FIELDS:
            raise ValueError(f"Unsupported overlay type: {kind}")
        if set(item) - (FIELDS[kind] | {"type", "style", "label"}):
            raise ValueError(f"Unknown fields for {kind} overlay")
        style = item.get("style", {})
        if not isinstance(style, dict) or set(style) - {
            "color", "linestyle", "linewidth", "alpha", "zorder", "marker", "markersize"
        }:
            raise ValueError("Invalid overlay style keys")
        label = item.get("label")
        if label is not None and not isinstance(label, str):
            raise ValueError("Overlay label must be a string")
        options = {"color": "black", "linestyle": "--", "linewidth": 1.5,
                   "zorder": 2, **style, "label": label or "_nolegend_"}
        # Validate artist properties before rendering.
        Line2D([], [], **options)
        geometry = {}
        for key in FIELDS[kind]:
            value = item.get(key, 0.0 if key == "intercept" else None)
            if key in ("start", "end"):
                if not isinstance(value, (list, tuple)) or len(value) != 2:
                    raise ValueError(f"Overlay {key} must contain two coordinates")
                geometry[key] = tuple(_number(v, key) for v in value)
            else:
                geometry[key] = _number(value, key)
        if kind == "segment" and geometry["start"] == geometry["end"]:
            raise ValueError("Overlay segment endpoints must differ")
        if kind == "box":
            x0, y0 = geometry["start"]
            x1, y1 = geometry["end"]
            if x0 == x1 or y0 == y1:
                raise ValueError("Overlay box must have nonzero width and height")
        result.append((kind, geometry, options))
    return result


def draw_overlays(ax, overlays):
    """Add artists without altering data limits or consuming cycle colors."""
    specs = validate_overlays(overlays)
    if any(kind == "line" for kind, _, _ in specs) and (
            ax.get_xscale() != "linear" or ax.get_yscale() != "linear"):
        raise ValueError("Slope/intercept overlays require linear axes")
    for kind, geometry, _ in specs:
        if kind == "box":
            x0, y0 = geometry["start"]
            x1, y1 = geometry["end"]
            if ((ax.get_xscale() == "log" and min(x0, x1) <= 0) or
                    (ax.get_yscale() == "log" and min(y0, y1) <= 0)):
                raise ValueError("Overlay box coordinates must be positive on logarithmic axes")
    # Resolve pending autoscaling from scientific datasets before adding artists.
    xlim, ylim = ax.get_xlim(), ax.get_ylim()
    data_lim = ax.dataLim.frozen()
    auto_x, auto_y = ax.get_autoscalex_on(), ax.get_autoscaley_on()
    artists = []
    try:
        for kind, g, style in specs:
            if kind == "line":
                artist = ax.axline((0, g["intercept"]), slope=g["slope"], **style)
            elif kind == "vline":
                artist = ax.axvline(g["x"], **style)
            elif kind == "hline":
                artist = ax.axhline(g["y"], **style)
            elif kind == "box":
                x0, y0 = g["start"]
                x1, y1 = g["end"]
                artist = Line2D([x0, x1, x1, x0, x0],
                                [y0, y0, y1, y1, y0], **style)
                ax.add_line(artist)
            else:
                artist = Line2D([g["start"][0], g["end"][0]],
                                [g["start"][1], g["end"][1]], **style)
                ax.add_line(artist)
            artists.append(artist)
    finally:
        if specs:
            ax.dataLim.set(data_lim)
            ax.set_xlim(xlim, auto=auto_x)
            ax.set_ylim(ylim, auto=auto_y)
            # axvline/axhline may have queued autoscaling; resolve it against
            # restored data limits, then restore exact view limits once more.
            ax.get_xlim()
            ax.get_ylim()
            ax.set_xlim(xlim, auto=auto_x)
            ax.set_ylim(ylim, auto=auto_y)
    return artists
