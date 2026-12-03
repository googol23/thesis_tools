"""One voltage distribution of area-normalized final-row IV currents."""
import numpy as np
from iv_helpers import collect_values, TARGET_VOLTAGES


def extract(path, *, parameters):
    voltage = float(parameters["voltage"])
    if voltage not in TARGET_VOLTAGES:
        raise ValueError(f"Unsupported target voltage {voltage:g}")
    values = collect_values(path, float(parameters.get("tolerance", 1e-9)))[voltage]
    if not values:
        raise ValueError(f"No valid IV measurements at {voltage:g} V")
    return {"x": np.asarray(values, dtype=float)}
