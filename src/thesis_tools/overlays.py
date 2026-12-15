"""Reference artists independent of scientific datasets and autoscaling."""
import math
from matplotlib.lines import Line2D
from matplotlib.text import Text

FIELDS = {"line": {"slope", "intercept"}, "vline": {"x"},
          "hline": {"y"}, "segment": {"start", "end"},
          "box": {"start", "end"}, "text": {"x", "y", "text", "rotation"}}

_TEXT_STYLE_KEYS = {
    "color", "alpha", "zorder", "fontsize", "fontweight", "fontstyle",
    "fontfamily", "horizontalalignment", "verticalalignment",
    "multialignment", "ha", "va", "bbox",
}


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Overlay {name} must be a finite number")
    return float(value)


def _text_fontsize(style):
    """Absolute point size, independent of the current Matplotlib rc context."""
    defaults = (style or {}).get("overlay_styles", {})
    if not isinstance(defaults, dict) or set(defaults) - {"text"}:
        raise ValueError("overlay_styles must be a mapping with optional text defaults")
    text = defaults.get("text", {})
    if not isinstance(text, dict) or set(text) - {"fontsize"}:
        raise ValueError("overlay_styles.text supports fontsize")
    size = _number(text.get("fontsize", 12), "default text fontsize")
    if size <= 0:
        raise ValueError("Overlay default text fontsize must be positive")
    return size


def _validate_text(item, fontsize):
    """Validate an axes text annotation separately from line artist styles."""
    if set(item) - (FIELDS["text"] | {"type", "style"}):
        raise ValueError("Unknown fields for text overlay")
    content = item.get("text")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Overlay text must be a nonempty string")
    geometry = {"x": _number(item.get("x"), "x"),
                "y": _number(item.get("y"), "y"),
                "text": content}
    rotation = _number(item.get("rotation", 0), "rotation")
    style = item.get("style", {})
    if not isinstance(style, dict) or set(style) - _TEXT_STYLE_KEYS:
        raise ValueError("Invalid text overlay style keys")
    style = dict(style)
    for short, full in (("ha", "horizontalalignment"), ("va", "verticalalignment")):
        if short in style:
            if full in style:
                raise ValueError(f"Text overlay style cannot combine {short} and {full}")
            style[full] = style.pop(short)
    if "bbox" in style and style["bbox"] is not None and not isinstance(style["bbox"], dict):
        raise ValueError("Text overlay bbox must be a mapping or null")
    options = {"color": "black", "zorder": 3, "fontsize": fontsize,
               "horizontalalignment": "center", "verticalalignment": "center",
               "multialignment": "center", **style,
               "rotation": rotation, "rotation_mode": "anchor",
               "clip_on": True}
    # Validate text and box artist properties before any overlays are drawn.
    try:
        Text(0, 0, content, **options)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(f"Invalid text overlay style: {exc}") from exc
    return "text", geometry, options


def validate_overlays(overlays, *, style=None):
    if not isinstance(overlays, list):
        raise ValueError("overlays must be a list")
    result = []
    for item in overlays:
        if not isinstance(item, dict):
            raise ValueError("Each overlay must be a mapping")
        kind = item.get("type")
        if not isinstance(kind, str) or kind not in FIELDS:
            raise ValueError(f"Unsupported overlay type: {kind}")
        if kind == "text":
            result.append(_validate_text(item, _text_fontsize(style)))
            continue
        if set(item) - (FIELDS[kind] | {"type", "style", "label"}):
            raise ValueError(f"Unknown fields for {kind} overlay")
        local_style = item.get("style", {})
        if not isinstance(local_style, dict) or set(local_style) - {
            "color", "linestyle", "linewidth", "alpha", "zorder", "marker", "markersize"
        }:
            raise ValueError("Invalid overlay style keys")
        label = item.get("label")
        if label is not None and not isinstance(label, str):
            raise ValueError("Overlay label must be a string")
        options = {"color": "black", "linestyle": "--", "linewidth": 1.5,
                   "zorder": 2, **local_style, "label": label or "_nolegend_"}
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


def draw_overlays(ax, overlays, *, style=None):
    """Add artists without altering data limits or consuming cycle colors."""
    specs = validate_overlays(overlays, style=style)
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
        elif kind == "text":
            if ((ax.get_xscale() == "log" and geometry["x"] <= 0) or
                    (ax.get_yscale() == "log" and geometry["y"] <= 0)):
                raise ValueError("Overlay text coordinates must be positive on logarithmic axes")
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
            elif kind == "text":
                artist = ax.text(g["x"], g["y"], g["text"], **style)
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
