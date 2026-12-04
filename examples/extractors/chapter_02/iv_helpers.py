"""Selection and area normalization for STS IV measurements."""
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path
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


def latest_sensor_ids(metadata=None):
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
        associations = []
        for ladder in list_ladder_names(conn):
            try:
                modules = get_latest_modules_for_ladder(ladder, conn=conn)
            except ValueError as exc:
                if str(exc) != f"No modules found for ladder {ladder}.":
                    raise
                continue
            for module in modules:
                sensor = get_module_sensor(module, conn=conn)
                associations.append({"ladder": str(ladder), "module": str(module),
                                     "sensor": None if sensor is None else str(sensor)})
                if sensor is None:
                    warnings.warn(f"Skipping {module}: no associated sensor")
                elif not re.fullmatch(r"\d{5}", str(sensor)):
                    warnings.warn(f"Skipping {module}: invalid IV sensor ID {sensor!r}")
                else:
                    sensors.add(str(sensor))
        if not sensors:
            raise ValueError("No valid sensors for latest STS module revisions")
        if metadata is not None:
            metadata["module_sensor_associations"] = associations
            metadata["selected_sensor_ids"] = sorted(sensors)
        return sorted(sensors)
    finally:
        conn.close()


def load_eol_projection():
    """Load the single shared, explicit IV projection configuration."""
    import yaml

    path = Path(__file__).with_name("iv_physics.yaml")
    payload = path.read_bytes()
    config = yaml.safe_load(payload)
    names = {"fluence_neq_cm2", "damage_constant_a_per_cm",
             "sensor_thickness_mm", "reference_temperature_c", "target_temperature_c"}
    if not isinstance(config, dict) or set(config) != {"eol_projection"}:
        raise ValueError("iv_physics.yaml requires eol_projection")
    values = config["eol_projection"]
    if not isinstance(values, dict) or set(values) != names:
        raise ValueError("Invalid eol_projection fields in iv_physics.yaml")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not np.isfinite(v) for v in values.values()):
        raise ValueError("EOL projection constants must be finite numbers")
    values = {k: float(v) for k, v in values.items()}
    if (values["fluence_neq_cm2"] < 0 or values["damage_constant_a_per_cm"] < 0
            or values["sensor_thickness_mm"] <= 0
            or min(values["reference_temperature_c"], values["target_temperature_c"]) <= -273.15):
        raise ValueError("Invalid EOL projection constants")
    return {"path": str(path.resolve()), "sha256": sha256(payload).hexdigest(),
            "constants": values}


def project_current_density(current, area_mm2, measured_temperature_c, constants):
    """Project measured current plus radiation-induced current to target T."""
    from enc_model import temperature_scale

    if not np.isfinite(measured_temperature_c) or measured_temperature_c <= -273.15:
        raise ValueError("Invalid measured temperature")
    target = constants["target_temperature_c"]
    corrected = current * temperature_scale(measured_temperature_c, target)
    # mm² * mm -> cm³; damage constant and fluence use centimetre units.
    volume_cm3 = area_mm2 * constants["sensor_thickness_mm"] / 1000.
    radiation = (constants["damage_constant_a_per_cm"] * constants["fluence_neq_cm2"]
                 * volume_cm3 * temperature_scale(constants["reference_temperature_c"], target))
    result = 1e9 * (corrected + radiation) / area_mm2
    if not np.isfinite(result):
        raise ValueError("Nonfinite projected current density")
    return float(result)


def read_iv_file(path):
    """Read the exact selected file bytes and return table and fingerprint."""
    payload = path.read_bytes()
    table = np.loadtxt(BytesIO(payload), skiprows=1, ndmin=2)
    if not len(table) or table.shape[1] < 5:
        raise ValueError("Expected at least five columns")
    return table, sha256(payload).hexdigest()


def collect_values(root, tolerance=1e-9, *, metadata=None, measurement='final', voltage=None, projection=None,
                   quantity='current_density', reference_voltage=None):
    if not np.isfinite(tolerance) or not 0 <= tolerance < 25:
        raise ValueError("Voltage tolerance must be finite and in [0, 25) V")
    if measurement == "final":
        targets = TARGET_VOLTAGES
    elif measurement == "at_voltage":
        if voltage is None or not np.isfinite(voltage) or voltage < 0:
            raise ValueError("at_voltage requires a finite nonnegative voltage")
        targets = (float(voltage),)
    else:
        raise ValueError("measurement must be final or at_voltage")
    if quantity not in ("current_density", "current_ratio"):
        raise ValueError("quantity must be current_density or current_ratio")
    if quantity == "current_ratio":
        if projection is not None or measurement != "final":
            raise ValueError("current_ratio requires final measurement without projection")
        if reference_voltage is None or not np.isfinite(reference_voltage) or reference_voltage < 0:
            raise ValueError("current_ratio requires a finite nonnegative reference_voltage")
    elif reference_voltage is not None:
        raise ValueError("reference_voltage requires current_ratio")
    groups = {v: [] for v in targets}
    rejected, consumed = [], []
    for sensor in latest_sensor_ids(metadata):
        folder = root / sensor
        if not folder.is_dir():
            rejected.append({"sensor": sensor, "reason": "IV directory does not exist"})
            warnings.warn(f"Skipping {sensor}: IV directory does not exist")
            continue
        path = latest_file(folder)
        if path is None:
            rejected.append({"sensor": sensor, "reason": "no matching IV file"})
            warnings.warn(f"Skipping {folder.name}: no matching IV file")
            continue
        try:
            table, digest = read_iv_file(path)
            if measurement == "at_voltage":
                matches = np.flatnonzero(np.isclose(table[:, 0], targets[0], rtol=0, atol=tolerance))
                if not len(matches):
                    raise ValueError(f"No measurement at {targets[0]:g} V")
                row = int(matches[-1])
            else:
                row = len(table) - 1
            measured_voltage, current = table[row, [0, 4]]
            if not np.isfinite([measured_voltage, current]).all():
                raise ValueError("Nonfinite selected voltage/current")
            target = next((v for v in targets
                           if np.isclose(measured_voltage, v, rtol=0, atol=tolerance)), None)
            if target is None:
                raise ValueError(f"Unsupported final voltage {measured_voltage:g}")
            record = {"sensor": sensor, "path": str(path.resolve()),
                      "sha256": digest, "voltage": target,
                      "measured_voltage": float(measured_voltage), "row_index": row}
            if quantity == "current_ratio":
                matches = np.flatnonzero(np.isclose(table[:, 0], reference_voltage,
                                                    rtol=0, atol=tolerance))
                if not len(matches):
                    raise ValueError(f"No reference measurement at {reference_voltage:g} V")
                reference_row = int(matches[-1])
                denominator = float(table[reference_row, 4])
                if not np.isfinite(denominator) or denominator == 0:
                    raise ValueError("Zero or nonfinite reference current")
                value = float(current) / denominator
                if not np.isfinite(value):
                    raise ValueError("Nonfinite current ratio")
                record.update(reference_voltage=float(reference_voltage),
                              reference_measured_voltage=float(table[reference_row, 0]),
                              reference_row_index=reference_row)
            else:
                length = SENSOR_SIZE_Y[int(folder.name[-1])]
                area = 62 * length
                if projection is None:
                    value = 1e9 * current / area
                else:
                    temperature = float(table[row, 2])
                    value = project_current_density(current, area, temperature, projection["constants"])
                    record["measured_temperature_c"] = temperature
            groups[target].append(value)
            consumed.append(record)
        except (OSError, ValueError, KeyError) as exc:
            rejected.append({"sensor": sensor, "path": str(path), "reason": str(exc)})
            warnings.warn(f"Skipping {path}: {exc}")
    if metadata is not None:
        metadata.update({"consumed_files": consumed, "rejected_measurements": rejected,
                         "entries_by_voltage": {f"{v:g}": len(x) for v, x in groups.items()},
                         "measurement": measurement, "projection": projection,
                         "quantity": quantity, "reference_voltage": reference_voltage})
    return groups
