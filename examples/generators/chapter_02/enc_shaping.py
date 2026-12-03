"""Single-module four-stage ENC figure. Cosmetics are supplied by YAML."""
import numpy as np
from enc_model import components, read_iv, FLUENCES


def generate(fig, ax, *, inputs, parameters, style):
    p = parameters
    length, cable = p["sensor_length_mm"], p["cable_length_cm"]
    ic150, icfinal = read_iv(inputs["iv"])
    tau = np.geomspace(p["tau_min_ns"], p["tau_max_ns"], p["tau_points"])
    mark = p["mark_tau_ns"]
    coefficient = p.get("enc1f_per_pf", 50)
    def model(t, phi):
        return components(t, length, cable, ic150, icfinal, phi, coefficient)
    _, voltage, flicker, _ = model(tau, 0.)
    ax.plot(tau, voltage, label="Voltage ENC", **style["voltage"])
    ax.hlines(flicker, tau[0], tau[-1], label="1/f ENC", **style["flicker"])
    ax.axvline(mark, label=f"Peaking time = {mark:g} ns", **style["reference"])
    for phi, color in zip(FLUENCES, style["stage_colors"], strict=True):
        current, _, _, total = model(tau, phi)
        _, _, _, value = model(mark, phi)
        source = "Ic(150 V), no irradiation" if phi == 0 else ("Ic(150 V)" if phi == 1e13 else "Ic(final V)")
        label = "0" if phi == 0 else f"{phi:.0e}"
        ax.plot(tau, total, label=f"Φ={label} neq/cm², {source}: ENC({mark:g} ns)={value:.0f} e", **dict(style["total"], color=color))
        ax.plot(tau, current, label=f"Current ENC/channel, Φ={label}", **dict(style["current"], color=color))
        ax.scatter([mark], [value], **dict(style["marker"], color=color))
        ax.hlines(value, tau[0], mark, **dict(style["guide"], color=color))
