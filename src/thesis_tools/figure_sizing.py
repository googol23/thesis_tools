"""Opt-in single-panel figure sizing without changing scientific limits."""
import math


_AUTOSIZE_KEYS = ("autosize_from_data_aspect", "base_width", "min_height", "max_height")


def figure_options(style, *, allow_autosize=True):
    """Separate renderer sizing policy from Matplotlib figure kwargs."""
    options = dict(style.get("figure", {}))
    sizing = {key: options.pop(key) for key in _AUTOSIZE_KEYS if key in options}
    enabled = sizing.get("autosize_from_data_aspect", False)
    if type(enabled) is not bool:
        raise ValueError("figure.autosize_from_data_aspect must be a boolean")
    if not enabled:
        return options, None
    if not allow_autosize:
        raise ValueError("figure.autosize_from_data_aspect requires a standard single-panel figure")
    for key in ("base_width", "min_height", "max_height"):
        if key in sizing:
            value = sizing[key]
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"figure.{key} must be a positive finite number")
    if sizing.get("min_height", 0) > sizing.get("max_height", math.inf):
        raise ValueError("figure.min_height must not exceed figure.max_height")
    return options, sizing


def autosize_figure(fig, ax, style):
    """Fit figure height to the allocated data axes at fixed figure width.

    Use the original axes allocation (before aspect-related shrinking), which
    includes space reserved by colorbars and subplot margins. Fixed subplot
    layout makes the physical data width independent of figure height.
    """
    _, sizing = figure_options(style)
    if sizing is None:
        return
    if fig.get_layout_engine() is not None:
        raise ValueError("Automatic figure sizing requires fixed subplot layout (figure.layout: none)")
    if ax.get_xscale() != "linear" or ax.get_yscale() != "linear":
        raise ValueError("figure.autosize_from_data_aspect requires linear x/y axes")
    aspect = ax.get_aspect()
    if aspect == "auto" or ax.get_adjustable() != "box" or ax.get_box_aspect() is not None:
        raise ValueError("figure.autosize_from_data_aspect requires a fixed axes.aspect, adjustable: box, and no box_aspect")
    ratio = float(aspect) * ax.get_data_ratio()
    if not math.isfinite(ratio) or ratio <= 0:
        raise ValueError("figure.autosize_from_data_aspect requires finite positive data aspect")
    width = sizing.get("base_width", float(fig.get_size_inches()[0]))
    slot = ax.get_position(original=True)
    if slot.width <= 0 or slot.height <= 0:
        raise ValueError("Automatic figure sizing requires a nonempty axes allocation")
    height = width * slot.width / slot.height * ratio
    if not math.isfinite(height) or height <= 0:
        raise ValueError("Cannot determine a positive finite figure height from the axes allocation")
    height = min(sizing.get("max_height", math.inf), max(sizing.get("min_height", 0), height))
    fig.set_size_inches(width, height)
