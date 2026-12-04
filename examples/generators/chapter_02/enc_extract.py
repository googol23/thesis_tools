"""Numerical ENC dataset extractor; no plotting or cosmetics."""
import numpy as np
from enc_model import components, read_iv


def extract(path, *, parameters, context=None):
    p = parameters
    length, cable = p["sensor_length_mm"], p["cable_length_cm"]
    key = ("enc_iv", str(path.resolve()))
    ic150, icfinal = read_iv(path) if context is None else context.get_or_compute(key, lambda: read_iv(path))
    lo, hi = p.get("tau_min_ns", .1), p.get("tau_max_ns", 1e6)
    mark = p.get("mark_tau_ns", 90)
    if not 0 < lo <= mark <= hi or lo == hi:
        raise ValueError("Invalid peaking time range")
    tau = np.geomspace(lo, hi, p.get("tau_points", 300))
    fluence = float(p.get("fluence", 0))
    def model(t):
        return components(t, length, cable, ic150, icfinal, fluence,
                          p.get("enc1f_per_pf", 50))
    component = p["component"]
    if context is not None and component == "total":
        context.record_metadata("enc90", float(model(mark)[3]))
        context.record_metadata("mark_tau_ns", float(mark))
    if component == "reference":
        return {"x": [mark, mark], "y": p["reference_ylim"]}
    if component in ("marker", "guide"):
        value = float(model(mark)[3])
        return {"x": [mark], "y": [value]} if component == "marker" else {
            "x": [lo, mark], "y": [value, value]}
    index = {"current": 0, "voltage": 1, "flicker": 2, "total": 3}[component]
    return {"x": tau, "y": np.broadcast_to(model(tau)[index], tau.shape).copy()}
