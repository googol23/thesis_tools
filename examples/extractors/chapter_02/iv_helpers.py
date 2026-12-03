"""Selection and area normalization for STS IV measurements."""
import re
import warnings
from datetime import datetime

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


def latest_sensor_ids():
    """Resolve sensors belonging to the latest revision of assembled modules."""
    from sts_db_api.db_api import (
        get_conn,
        get_latest_modules_for_ladder,
        get_module_sensor,
        list_ladder_names,
    )

    conn = get_conn()
    try:
        sensors = set()
        for ladder in list_ladder_names(conn):
            try:
                modules = get_latest_modules_for_ladder(ladder, conn=conn)
            except ValueError as exc:
                if str(exc) != f"No modules found for ladder {ladder}.":
                    raise
                continue
            for module in modules:
                sensor = get_module_sensor(module, conn=conn)
                if sensor is None:
                    warnings.warn(f"Skipping {module}: no associated sensor")
                elif not re.fullmatch(r"\d{5}", str(sensor)):
                    warnings.warn(f"Skipping {module}: invalid IV sensor ID {sensor!r}")
                else:
                    sensors.add(str(sensor))
        if not sensors:
            raise ValueError("No valid sensors for latest STS module revisions")
        return sorted(sensors)
    finally:
        conn.close()


def collect_values(root, tolerance=1e-9):
    if not np.isfinite(tolerance) or not 0 <= tolerance < 25:
        raise ValueError("Voltage tolerance must be finite and in [0, 25) V")
    groups = {v: [] for v in TARGET_VOLTAGES}
    for sensor in latest_sensor_ids():
        folder = root / sensor
        if not folder.is_dir():
            warnings.warn(f"Skipping {sensor}: IV directory does not exist")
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
