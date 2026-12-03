"""Selection and area normalization for STS IV measurements."""
import re
from datetime import datetime
import warnings
import numpy as np

SENSOR_SIZE_Y = {0: 22, 1: 22, 2: 42, 3: 62, 4: 124}
TARGET_VOLTAGES = (200., 250., 350., 500.)
FILENAME_RE = re.compile(r"(\d{5})_QCM_IV_Bulk_(\d{6})_(\d{2}-\d{2}-\d{2})\.txt")


def latest_file(folder):
    candidates = []
    for path in folder.glob("*.txt"):
        match = FILENAME_RE.fullmatch(path.name)
        if not path.is_file() or not match or match[1] != folder.name:
            continue
        try:
            stamp = datetime.strptime(match[2] + "_" + match[3], "%y%m%d_%H-%M-%S")
        except ValueError:
            continue
        candidates.append((stamp, path))
    return max(candidates)[1] if candidates else None


def collect_values(root, tolerance=1e-9):
    if not np.isfinite(tolerance) or not 0 <= tolerance < 25:
        raise ValueError("Voltage tolerance must be finite and in [0, 25) V")
    groups = {v: [] for v in TARGET_VOLTAGES}
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or not re.fullmatch(r"\d{5}", folder.name):
            continue
        path = latest_file(folder)
        if path is None:
            warnings.warn(f"Skipping {folder.name}: no matching IV file")
            continue
        try:
            table = np.loadtxt(path, skiprows=1, ndmin=2)
            if not len(table) or table.shape[1] < 5:
                raise ValueError("Expected at least five columns")
            voltage, current = table[-1, [0, 4]]
            if not np.isfinite([voltage, current]).all():
                raise ValueError("Nonfinite final voltage/current")
            target = next((v for v in TARGET_VOLTAGES
                           if np.isclose(voltage, v, rtol=0, atol=tolerance)), None)
            if target is None:
                raise ValueError(f"Unsupported final voltage {voltage:g}")
            length = SENSOR_SIZE_Y[int(folder.name[-1])]
            groups[target].append(1e9 * current / (62 * length))
        except (OSError, ValueError, KeyError) as exc:
            warnings.warn(f"Skipping {path}: {exc}")
    return groups
