"""Area-normalized IV currents or final-to-reference current ratios."""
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
    quantity = parameters.get("quantity", "current_density")
    reference = parameters.get("reference_voltage")
    if reference is not None:
        if isinstance(reference, bool):
            raise ValueError("reference_voltage must be numeric")
        reference = float(reference)
    if quantity not in ("current_density", "current_ratio"):
        raise ValueError("quantity must be current_density or current_ratio")
    if quantity == "current_ratio" and (mode != "none" or measurement != "final"):
        raise ValueError("current_ratio requires final measurement without projection")
    projection = load_eol_projection() if mode == "eol" else None
    key = ("iv", str(path.resolve()), tolerance, measurement,
           voltage if measurement == "at_voltage" else None,
           projection["sha256"] if projection else None, quantity, reference)
    def collect():
        metadata = {}
        groups = collect_values(path, tolerance, metadata=metadata,
                                measurement=measurement, voltage=voltage, projection=projection,
                                quantity=quantity, reference_voltage=reference)
        if context is not None:
            context.record_shared(repr(key), metadata)
        return groups
    groups = collect() if context is None else context.get_or_compute(key, collect)
    values = groups[voltage]
    if context is not None:
        context.record_metadata("voltage", voltage)
        context.record_metadata("measurement", measurement)
        context.record_metadata("projection", mode)
        context.record_metadata("quantity", quantity)
        context.record_metadata("reference_voltage", reference)
        context.record_metadata("entries", len(values))
        context.record_metadata("collection", repr(key))
    if not values:
        raise ValueError(f"No valid IV measurements at {voltage:g} V")
    return {"x": np.asarray(values, dtype=float)}
