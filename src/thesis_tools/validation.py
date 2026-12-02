"""Scientific array and plot configuration validation."""
import numpy as np

def validate_dataset(kind, data):
    if not isinstance(data, dict):
        raise ValueError("Dataset must be a mapping")
    required = ({"edges", "values"} if "edges" in data else {"x"}) if kind == "histogram_1d" else (
        {"values"} if kind == "heatmap" else {"x", "y"})
    missing = required - data.keys()
    if missing:
        raise ValueError("Missing dataset fields: " + ", ".join(sorted(missing)))
    arrays = {}
    for key, value in data.items():
        a = np.asarray(value)
        if a.size == 0 or a.dtype.kind not in "iuf" or not np.isfinite(a).all():
            raise ValueError(f"{key}: expected nonempty finite real numeric data")
        arrays[key] = a
    if kind == "heatmap":
        if arrays["values"].ndim != 2:
            raise ValueError("Heatmap values must be two-dimensional")
        return arrays
    if kind == "histogram_1d" and "edges" in arrays:
        edges, values = arrays["edges"], arrays["values"]
        if edges.ndim != 1 or values.ndim != 1 or len(edges) != len(values) + 1 or not np.all(np.diff(edges.astype(float)) > 0):
            raise ValueError("Histogram requires increasing edges and one value per bin")
        if "weights" in arrays:
            raise ValueError("Pre-binned histograms cannot use event weights")
        return arrays
    x = arrays["x"]
    if x.ndim != 1:
        raise ValueError("x must be one-dimensional")
    for key in ("y", "weights"):
        if key in arrays and arrays[key].shape != x.shape:
            raise ValueError(f"{key} must have the same shape as x")
    for key in ("xerr", "yerr"):
        if key in arrays:
            a = arrays[key]
            if a.shape not in ((), x.shape, (2, len(x))) or np.any(a < 0):
                raise ValueError(f"{key}: invalid shape or negative uncertainty")
    return arrays
