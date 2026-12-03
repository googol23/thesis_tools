"""Extract voltage and averaged corrected currents from a seven-column IV file."""
import numpy as np


def extract(path, *, parameters):
    with path.open(encoding="utf-8-sig") as stream:
        if stream.readline().strip() != "V/D:I:T:RH:Ic:I2:I2c":
            raise ValueError(f"{path}: unexpected IV header")
        data = np.loadtxt(stream, ndmin=2)
    if data.shape[1] != 7 or not len(data) or not np.isfinite(data).all():
        raise ValueError(f"{path}: expected nonempty finite seven-column IV data")
    return {"x": data[:, 0], "y": 0.5 * (data[:, 4] + np.abs(data[:, 6]))}
