"""Shared axis configuration and zero-anchored linear tick intervals."""
import math
from matplotlib.ticker import MultipleLocator


def configure_axes(ax, settings):
    options = dict(settings)
    steps = {axis: options.pop(f"{axis}_major_step", None) for axis in ("x", "y")}
    for axis, step in steps.items():
        if step is None:
            continue
        if isinstance(step, bool) or not isinstance(step, (int, float)) or not math.isfinite(step) or step <= 0:
            raise ValueError(f"{axis}_major_step must be a positive finite number")
        if f"{axis}ticks" in options:
            raise ValueError(f"{axis}_major_step conflicts with explicit {axis}ticks")
        scale = options.get(f"{axis}scale", getattr(ax, f"get_{axis}scale")())
        if scale != "linear":
            raise ValueError(f"{axis}_major_step requires a linear axis")
    # Equal data-unit scaling should preserve view limits by default.
    if "aspect" in options and options["aspect"] == "equal":
        options.setdefault("adjustable", "box")
    ax.set(**options)
    for axis, step in steps.items():
        if step is not None:
            getattr(ax, f"{axis}axis").set_major_locator(MultipleLocator(step))
