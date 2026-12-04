"""Area-normalized IV currents at final or explicitly selected voltage."""
import numpy as np
from iv_helpers import collect_values, TARGET_VOLTAGES, load_eol_projection


def extract(path, *, parameters, context=None):
    voltage = float(parameters["voltage"])
    measurement = parameters.get("measurement", "final")
    if measurement not in ("final", "at_voltage"):
        raise ValueError("measurement must be final or at_voltage")
    if not np.isfinite(voltage) or voltage < 0 or (measurement == "final" and voltage not in TARGET_VOLTAGES):
        raise ValueError(f"Unsupported target voltage {voltage:g}")
    tolerance = float(parameters.get("tolerance", 1e-9))
    mode = parameters.get("projection", "none")
    if mode not in ("none", "eol"):
        raise ValueError("projection must be none or eol")
    projection = load_eol_projection() if mode == "eol" else None
    key = ("iv", str(path.resolve()), tolerance, measurement,
           voltage if measurement == "at_voltage" else None,
           projection["sha256"] if projection else None)
    def collect():
        metadata = {}
        groups = collect_values(path, tolerance, metadata=metadata,
                                measurement=measurement, voltage=voltage, projection=projection)
        if context is not None:
            context.record_shared(repr(key), metadata)
        return groups
    groups = collect() if context is None else context.get_or_compute(key, collect)
    values = groups[voltage]
    if context is not None:
        context.record_metadata("voltage", voltage)
        context.record_metadata("measurement", measurement)
        context.record_metadata("projection", mode)
        context.record_metadata("entries", len(values))
        context.record_metadata("collection", repr(key))
    if not values:
        raise ValueError(f"No valid IV measurements at {voltage:g} V")
    return {"x": np.asarray(values, dtype=float)}
