"""Numerical fits of raw 1D histogram counts; independent of rendering."""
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
    if not isinstance(config, dict) or set(config) - {"model", "range", "on_failure"}:
        raise ValueError("fit requires a mapping with model, optional range and on_failure")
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
    return {"model": model, "range": limits, "on_failure": failure}


def fit_histogram(data, config, options):
    config = validate_fit_config(config)
    if "edges" in data or "weights" in data or options.get("cumulative", False):
        raise ValueError("Fits require raw unweighted noncumulative 1D histograms")
    counts, edges = np.histogram(data["x"], bins=options.get("bins", 10),
                                 range=options.get("range"))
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
            "fit_entries": int(y.sum()), "fit_bins": len(y),
            "fit_bin_min": float(lo[0]), "fit_bin_max": float(hi[-1])}
