"""Numerical fits of raw and pre-binned 1D histogram counts; independent of rendering."""
import warnings

import numpy as np
from scipy.optimize import curve_fit, OptimizeWarning
from scipy.special import ndtr


class FitError(ValueError):
    """Data or numerical failure, distinct from invalid configuration."""


def gaussian_counts(intervals, amplitude, mean, sigma):
    """Expected count in each bin from an integrated Gaussian."""
    lo, hi = intervals
    return amplitude * (ndtr((hi - mean) / sigma) - ndtr((lo - mean) / sigma))


def fit_gaussian(lo, hi, counts):
    centers = (lo + hi) / 2
    total = float(counts.sum())
    mean = float(np.average(centers, weights=counts))
    sigma = float(np.sqrt(np.average((centers - mean)**2, weights=counts)))
    if not np.isfinite(sigma) or sigma <= 0:
        raise FitError("Gaussian initial width is zero or nonfinite")
    # Optimize in centered, scaled units for currents with small magnitudes.
    scale = sigma
    intervals = np.array([(lo - mean) / scale, (hi - mean) / scale])
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", OptimizeWarning)
            params, covariance = curve_fit(
                gaussian_counts, intervals, counts.astype(float),
                p0=(total, 0., 1.), bounds=([0., -np.inf, 1e-8], [np.inf]*3),
                maxfev=20000)
    except (RuntimeError, ValueError, OptimizeWarning, FloatingPointError) as exc:
        raise FitError(f"Gaussian optimization failed: {exc}") from exc
    amplitude, offset, width = params
    result = np.array([amplitude, mean + scale * offset, scale * width])
    if not np.isfinite(result).all() or result[0] <= 0 or result[2] <= 0 or not np.isfinite(covariance).all():
        raise FitError("Gaussian fit has invalid parameters or covariance")
    return dict(fit_amplitude=float(result[0]), fit_mean=float(result[1]),
                fit_sigma=float(result[2]))


MODELS = {"gaussian": fit_gaussian}


def validate_fit_config(config):
    if not isinstance(config, dict) or set(config) - {"model", "range", "on_failure", "draw", "points", "style", "legend"}:
        raise ValueError("fit requires a mapping with supported model and drawing options")
    model = config.get("model")
    if not isinstance(model, str) or model not in MODELS:
        raise ValueError(f"Unsupported fit model: {model}")
    failure = config.get("on_failure", "error")
    if failure not in ("error", "raw"):
        raise ValueError("fit.on_failure must be error or raw")
    limits = config.get("range")
    if limits is not None:
        if (not isinstance(limits, (list, tuple)) or len(limits) != 2 or
                any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in limits) or
                not np.isfinite(limits).all() or limits[0] >= limits[1]):
            raise ValueError("fit.range must contain two increasing finite numbers")
        limits = [float(v) for v in limits]
    draw = config.get("draw", False)
    points = config.get("points", 400)
    style = config.get("style", {})
    legend = config.get("legend", {})
    if not isinstance(draw, bool):
        raise ValueError("fit.draw must be boolean")
    if isinstance(points, bool) or not isinstance(points, int) or not 2 <= points <= 100000:
        raise ValueError("fit.points must be an integer between 2 and 100000")
    if not isinstance(style, dict) or set(style) - {"color", "linestyle", "linewidth", "alpha", "zorder"}:
        raise ValueError("fit.style supports color, linestyle, linewidth, alpha and zorder")
    if not isinstance(legend, dict) or set(legend) - {"show", "label"}:
        raise ValueError("fit.legend requires a mapping with show and optional label")
    show = legend.get("show", False)
    label = legend.get("label", "{label} fit")
    if not isinstance(show, bool) or not isinstance(label, str):
        raise ValueError("fit.legend.show must be boolean and label must be a string")
    from string import Formatter
    fields = {"label", "id", "fit_mean", "fit_sigma", "fit_amplitude",
              "fit_entries", "fit_bins", "fit_success", "fit_model",
              "fit_input", "fit_method", "fit_bin_min", "fit_bin_max",
              "fit_bin_width", "fit_histogram_entries", "raw_mean",
              "raw_sigma", "raw_rms", "entries", "bin_content_sum"}
    for _, name, spec, conversion in Formatter().parse(label):
        if name is not None and (name not in fields or conversion or "{" in spec or "}" in spec):
            raise ValueError(f"Unsupported fit.legend.label field or format: {name!r}")
    return {"model": model, "range": limits, "on_failure": failure,
            "draw": draw, "points": points, "style": dict(style),
            "legend": {"show": show, "label": label}}


def fit_histogram(data, config, options):
    config = validate_fit_config(config)
    if "weights" in data or options.get("cumulative", False):
        raise ValueError("Fits require noncumulative 1D histograms without event weights")
    prebinned = "edges" in data
    if prebinned:
        if any(key in options for key in ("bins", "range", "density")):
            raise ValueError("Pre-binned histogram cannot be rebinned or normalized implicitly")
        counts = np.asarray(data["values"], dtype=float)
        edges = np.asarray(data["edges"], dtype=float)
        if (counts.ndim != 1 or edges.ndim != 1 or len(edges) != len(counts) + 1
                or not np.isfinite(counts).all() or not np.isfinite(edges).all()
                or np.any(np.diff(edges) <= 0) or np.any(counts < 0)):
            raise ValueError("Pre-binned fits require finite nonnegative counts and increasing bin edges")
    else:
        counts, edges = np.histogram(data["x"], bins=options.get("bins", 10),
                                     range=options.get("range"))
    widths = np.diff(edges)
    uniform = bool(np.allclose(widths, widths[0], rtol=1e-7, atol=0))
    if config["draw"]:
        if not uniform:
            raise ValueError("Fit curve drawing requires uniform histogram bins")
        if options.get("stacked", False) or options.get("bottom") is not None:
            raise ValueError("Fit curves do not support stacked histograms or bottom offsets")
    centers = (edges[:-1] + edges[1:]) / 2
    selected = np.ones(len(counts), dtype=bool)
    if config["range"] is not None:
        lo, hi = config["range"]
        selected = (centers >= lo) & (centers <= hi)
    y = counts[selected]
    if len(y) < 4 or np.count_nonzero(y) < 3:
        raise FitError("Gaussian fit requires at least four bins and three occupied bins")
    lo, hi = edges[:-1][selected], edges[1:][selected]
    result = MODELS[config["model"]](lo, hi, y)
    return {**result, "fit_success": True, "fit_model": config["model"],
            "fit_method": "integrated_bin_count_least_squares",
            "fit_input": "prebinned" if prebinned else "raw",
            "fit_entries": float(y.sum()) if prebinned else int(y.sum()), "fit_bins": len(y),
            "fit_bin_min": float(lo[0]), "fit_bin_max": float(hi[-1]),
            "fit_bin_width": float(widths[0]) if uniform else None,
            "fit_histogram_entries": float(counts.sum()) if prebinned else int(counts.sum())}


def gaussian_curve(x, result, *, density=False):
    """Continuous expected count in a sliding bin of the actual bin width."""
    width = result["fit_bin_width"]
    if width is None:
        raise ValueError("Fit curve drawing requires uniform histogram bins")
    y = gaussian_counts((x - width / 2, x + width / 2),
                        result["fit_amplitude"], result["fit_mean"], result["fit_sigma"])
    if density:
        y = y / (result["fit_histogram_entries"] * width)
    return y


CURVES = {"gaussian": gaussian_curve}


def evaluate_fit_curve(result, config, options):
    """Evaluate the successful model only over its selected bin interval."""
    x = np.linspace(result["fit_bin_min"], result["fit_bin_max"], config["points"])
    y = CURVES[result["fit_model"]](x, result, density=options.get("density", False))
    return x, y
