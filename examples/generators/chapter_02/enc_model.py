"""Scientific ENC model extracted from the supplied STS script."""
import numpy as np

Q_E = 1.602176634e-19
K_B = 1.380649e-23
T = 263.15
FLUENCES = (0., 1e13, 5e13, 1e14)


def temperature_scale(source, target):
    a, b = source + 273.15, target + 273.15
    if min(a, b) <= 0:
        raise ValueError("Temperature must be above absolute zero")
    return (b/a)**2 * np.exp(-1.21/(2*8.617333262e-5)*(1/b-1/a))


def _read_iv_table(path, tolerance):
    data = np.loadtxt(path, skiprows=1, ndmin=2)
    if data.shape[1] < 5 or not np.isfinite(data).all():
        raise ValueError("Invalid IV table")
    if not np.any(np.isclose(data[-1, 0], [200, 250, 350, 500], atol=tolerance, rtol=0)):
        raise ValueError("Invalid final IV voltage")
    return data


def read_final_iv(path, tolerance=1e-9):
    """Final-row current corrected to -10 C (no 150 V row required)."""
    final = _read_iv_table(path, tolerance)[-1]
    return final[4] * temperature_scale(final[2], -10)


def read_iv(path, tolerance=1e-9):
    data = _read_iv_table(path, tolerance)
    rows = np.flatnonzero(np.isclose(data[:, 0], 150, atol=tolerance, rtol=0))
    if not len(rows):
        raise ValueError("Missing 150 V measurement")
    a, b = data[rows[-1]], data[-1]
    return a[4]*temperature_scale(a[2], -10), b[4]*temperature_scale(b[2], -10)


def components(tau_ns, length_mm, cable_cm, ic150, icfinal, fluence, enc1f_per_pf=50, *, baseline_mode='stage'):
    tau = np.asarray(tau_ns, dtype=float)*1e-9
    if np.any(tau <= 0):
        raise ValueError("Peaking time must be positive")
    c_pf = length_mm/10*1.02 + cable_cm*.38
    if baseline_mode not in ("stage", "final"):
        raise ValueError("Unknown leakage baseline mode")
    baseline = ic150 if baseline_mode == "stage" and fluence in (0., 1e13) else icfinal
    volume = length_mm/10 * 6.2 * .032
    leakage = (baseline + 4e-17*fluence*volume*temperature_scale(20, -10))/1024
    i2 = 4*K_B*T/1.5e6 + 4*K_B*T/20e6 + 2*Q_E*(leakage+9e-9+9e-9)
    e2 = 4*K_B*T*(10.5*length_mm/10 + .6*cable_cm + 127 + .5/0.044)
    current = np.sqrt(.64*i2*tau)/Q_E
    voltage = np.sqrt(.85*e2*(c_pf*1e-12)**2/tau)/Q_E
    flicker = enc1f_per_pf*c_pf
    total = np.sqrt(current**2+voltage**2+flicker**2)
    return current, voltage, flicker, total
