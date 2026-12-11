"""Opt-in single-panel figure sizing without changing scientific limits."""
import math

from matplotlib import rcParams
from matplotlib.font_manager import FontProperties


_AUTOSIZE_KEYS = ("autosize_from_data_aspect", "base_width", "min_height", "max_height",
                  "margins_inches", "colorbar_width", "axes_width")


def figure_options(style, *, allow_autosize=True):
    """Separate renderer sizing policy from Matplotlib figure kwargs."""
    options = dict(style.get("figure", {}))
    sizing = {key: options.pop(key) for key in _AUTOSIZE_KEYS if key in options}
    enabled = sizing.get("autosize_from_data_aspect", "axes_width" in sizing)
    if type(enabled) is not bool:
        raise ValueError("figure.autosize_from_data_aspect must be a boolean")
    if not enabled:
        return options, None
    if not allow_autosize:
        raise ValueError("figure.autosize_from_data_aspect requires a standard single-panel figure")
    for key in ("base_width", "min_height", "max_height", "colorbar_width", "axes_width"):
        if key in sizing:
            value = sizing[key]
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"figure.{key} must be a positive finite number")
    if sizing.get("min_height", 0) > sizing.get("max_height", math.inf):
        raise ValueError("figure.min_height must not exceed figure.max_height")
    if "axes_width" in sizing and any(k in sizing for k in ("base_width", "min_height", "max_height")):
        raise ValueError("figure.axes_width cannot be combined with base_width, min_height or max_height")
    margins = sizing.get("margins_inches", {})
    if not isinstance(margins, dict) or set(margins) - {"left", "right", "bottom", "top"}:
        raise ValueError("figure.margins_inches must map left/right/bottom/top to inches")
    for value in margins.values():
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("figure.margins_inches values must be nonnegative finite numbers")
    return options, sizing


def _font_inches(key):
    return FontProperties(size=rcParams[key]).get_size_in_points() / 72


def _physical_margins(fig, width, reference_height, sizing):
    """Use style-based, data-independent margins with room for typography."""
    subplot = fig.subplotpars
    xfont = max(_font_inches("axes.labelsize"), _font_inches("xtick.labelsize"))
    yfont = max(_font_inches("axes.labelsize"), _font_inches("ytick.labelsize"))
    return {
        "left": max(width * subplot.left, 4 * yfont),
        "right": max(width * (1 - subplot.right), 3 * yfont),
        "bottom": max(reference_height * subplot.bottom, 4 * xfont),
        "top": max(reference_height * (1 - subplot.top), 2 * _font_inches("axes.titlesize")),
        **sizing.get("margins_inches", {}),
    }


def _vertical_colorbars(ax, reference_height, sizing):
    """Keep the colorbar's physical thickness independent of sensor height."""
    result = []
    for artist in [*ax.collections, *ax.images]:
        bar = getattr(artist, "colorbar", None)
        if bar is None or bar.orientation != "vertical":
            continue
        cax = bar.ax
        aspect = cax.get_box_aspect()
        if aspect is None:
            continue
        width = sizing.get("colorbar_width",
                           reference_height * cax.get_position(original=True).height / aspect)
        result.append((cax, width))
    return result


def _set_colorbar_widths(fig, colorbars):
    for cax, thickness in colorbars:
        slot = cax.get_position(original=True)
        if thickness > fig.get_figwidth() * slot.width:
            raise ValueError("figure.colorbar_width exceeds the allocated colorbar space")
        cax.set_box_aspect(fig.get_figheight() * slot.height / thickness)


def _fit_axes_width(fig, ax, sizing, ratio):
    """Keep the data rectangle exact, growing only the surrounding canvas.

    Use the original subplot allocation to reserve colorbar space and the
    style's physical margins. Measure decorations and expand margins if
    needed, without rescaling the data rectangle or the fonts.
    """
    target = sizing["axes_width"]
    reference_width, reference_height = map(float, fig.get_size_inches())
    margins = _physical_margins(fig, reference_width, reference_height, sizing)
    colorbars = _vertical_colorbars(ax, reference_height, sizing)
    subplot = fig.subplotpars
    fraction = ax.get_position(original=True).width / (subplot.right - subplot.left)
    if not math.isfinite(fraction) or fraction <= 0:
        raise ValueError("Automatic figure sizing requires a nonempty axes allocation")
    # Leave a small physical safety clearance for renderer rounding.
    pad = 2 / 72
    for _ in range(8):
        left, right, bottom, top = (margins[k] for k in ("left", "right", "bottom", "top"))
        width = left + right + target / fraction
        height = bottom + top + target * ratio
        if not math.isfinite(width) or not math.isfinite(height) or min(width, height) <= 0:
            raise ValueError("Cannot determine a finite positive figure size")
        fig.set_size_inches(width, height)
        fig.subplots_adjust(left=left / width, right=1 - right / width,
                            bottom=bottom / height, top=1 - top / height)
        _set_colorbar_widths(fig, colorbars)
        fig.canvas.draw()
        if not math.isclose(ax.bbox.width / fig.dpi, target, rel_tol=1e-7):
            raise ValueError("figure.axes_width could not be preserved by this layout")
        box = fig.get_tightbbox(fig.canvas.get_renderer())
        # Tight bbox is measured in inches (unlike Axes.get_tightbbox).
        overflow = {"left": pad - box.x0, "right": box.x1 + pad - width,
                    "bottom": pad - box.y0, "top": box.y1 + pad - height}
        if max(overflow.values()) <= 1e-6:
            return
        for key, amount in overflow.items():
            margins[key] += max(0, amount)
    raise ValueError("Cannot fit figure decorations without changing figure.axes_width")


def figure_export_options(fig, style):
    """Respect explicit cropping; default exact axes-width figures to full canvas."""
    options = dict(style.get("export", {}))
    _, sizing = figure_options(style)
    if sizing is not None and "axes_width" in sizing and "bbox_inches" not in options:
        # Cropping is an export operation, not a rescaling of the data axes.
        # Only supply a full-canvas fallback when no export bbox is configured.
        options["bbox_inches"] = fig.bbox_inches.frozen()
    return options


def autosize_figure(fig, ax, style):
    """Fit figure height to the allocated data axes at fixed figure width.

    Freeze subplot margins and vertical colorbar thickness in physical units.
    Only the data area grows with the requested aspect; view limits and font
    sizes are unchanged. The horizontal allocation includes colorbar space.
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
    if "axes_width" in sizing:
        _fit_axes_width(fig, ax, sizing, ratio)
        return
    width = sizing.get("base_width", float(fig.get_figwidth()))
    reference_height = float(fig.get_figheight())
    margins = _physical_margins(fig, width, reference_height, sizing)
    left, right, bottom, top = (margins[k] for k in ("left", "right", "bottom", "top"))
    if left + right >= width:
        raise ValueError("figure.margins_inches leave no horizontal plotting area")
    colorbars = _vertical_colorbars(ax, reference_height, sizing)
    fig.subplots_adjust(left=left / width, right=1 - right / width)
    slot = ax.get_position(original=True)
    if slot.width <= 0:
        raise ValueError("Automatic figure sizing requires a nonempty axes allocation")
    height = width * slot.width * ratio + bottom + top
    if not math.isfinite(height) or height <= 0:
        raise ValueError("Cannot determine a positive finite figure height from the axes allocation")
    height = min(sizing.get("max_height", math.inf), max(sizing.get("min_height", 0), height))
    if height <= bottom + top:
        raise ValueError("figure.max_height leaves no vertical plotting area after margins")
    fig.set_size_inches(width, height)
    fig.subplots_adjust(bottom=bottom / height, top=1 - top / height)
    _set_colorbar_widths(fig, colorbars)
