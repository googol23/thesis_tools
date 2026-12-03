"""Compare two STS modules at fixed fluence using the final-row IV baseline."""
import numpy as np
from enc_model import components, read_final_iv


def generate(fig, ax, *, inputs, parameters, style):
    p = parameters
    tau = np.geomspace(p.get("tau_min_ns", 20), p.get("tau_max_ns", 1e4),
                      p.get("tau_points", 300))
    mark = p.get("mark_tau_ns", 90)
    fluence = p.get("fluence", 1e13)
    coefficient = p.get("enc1f_per_pf", 50)
    modules = p["modules"]
    if len(modules) != 2 or not tau[0] <= mark <= tau[-1]:
        raise ValueError("Provide two modules and a reference time within the plot range")

    ax.set(xscale="log", yscale="log", xlabel="Peaking time [ns]", ylabel="ENC [e]")
    ax.axvline(mark, color="0.45", linestyle=":", label=f"Peaking time = {mark:g} ns")
    for module, color in zip(modules, ["C8", "C5"], strict=True):
        length, cable = module["sensor_length_mm"], module["cable_length_cm"]
        ic = read_final_iv(inputs[module["iv"]])
        def model(t):
            return components(t, length, cable, ic, ic, fluence, coefficient,
                              baseline_mode="final")
        current, voltage, flicker, total = model(tau)
        _, _, _, value = model(mark)
        name = module["name"]
        label = f"{name}: 62 × {length:g} mm, microcable={cable:g} cm"
        ax.plot(tau, total, color=color,
                label=f"Total ENC — {label}; ENC({mark:g} ns)={value:.0f} e")
        ax.plot(tau, voltage, color=color, linestyle=":", label="Voltage ENC")
        ax.plot(tau, current, color=color, linestyle="-.", label="Total leakage-current ENC")
        ax.hlines(flicker, tau[0], tau[-1], color=color, linestyle="--", label="1/f ENC")
        ax.scatter([mark], [value], color=color, zorder=8)
        ax.hlines(value, tau[0], mark, color=color, linestyle=":")
    ax.legend(**dict({"title": "STS module noise contributions", "loc": "best"},
                     **style.get("legend", {})))
