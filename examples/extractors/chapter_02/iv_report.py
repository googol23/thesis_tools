"""Read-only STS IV availability audit; one row per selected sensor."""
import argparse
import csv
import json
import re
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
from iv_helpers import latest_sensor_ids, latest_file, read_iv_file, TARGET_VOLTAGES, SENSOR_SIZE_Y


def build_report(root, tolerance=1e-9):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError(f"IV root is not a directory: {root}")
    if not np.isfinite(tolerance) or not 0 <= tolerance < 25:
        raise ValueError("Voltage tolerance must be finite and in [0, 25) V")
    metadata = {}
    with warnings.catch_warnings(record=True) as db_warnings:
        warnings.simplefilter("always")
        sensors = latest_sensor_ids(metadata)
    associations = metadata["module_sensor_associations"]
    by_sensor = {}
    for item in associations:
        by_sensor.setdefault(item["sensor"], []).append(item)
    rows = []
    for sensor in sensors:
        row = dict(sensor=sensor,
                   modules=";".join(sorted({a["module"] for a in by_sensor[sensor]})),
                   ladders=";".join(sorted({a["ladder"] for a in by_sensor[sensor]})),
                   file=None, sha256=None, measurement_rows=None, final_voltage_v=None,
                   max_voltage_v=None, final_current_a=None, final_temperature_c=None,
                   current_150v_a=None, temperature_150v_c=None, has_150v=False,
                   eligible_150v=False, eligible_eol=False,
                   eligible_projected_eol=False, eol_voltage_v=None,
                   status=None, reason=None)
        rows.append(row)
        geometry_ok = int(sensor[-1]) in SENSOR_SIZE_Y
        folder = root / sensor
        if not folder.is_dir():
            row.update(status="missing_directory", reason="IV directory does not exist")
            continue
        path = latest_file(folder)
        if path is None:
            row.update(status="missing_file", reason="no matching IV file")
            continue
        row["file"] = str(path.resolve())
        try:
            table, digest = read_iv_file(path)
        except (OSError, ValueError) as exc:
            row.update(status="invalid_file", reason=str(exc))
            continue
        row.update(sha256=digest, measurement_rows=len(table))
        def finite(value):
            return float(value) if np.isfinite(value) else None
        row.update(final_voltage_v=finite(table[-1, 0]),
                   final_current_a=finite(table[-1, 4]),
                   final_temperature_c=finite(table[-1, 2]))
        finite_voltages = table[np.isfinite(table[:, 0]), 0]
        if len(finite_voltages):
            row["max_voltage_v"] = float(np.max(finite_voltages))
        matches = np.flatnonzero(np.isclose(table[:, 0], 150., rtol=0, atol=tolerance))
        if len(matches):
            i = matches[-1]
            row.update(has_150v=True, current_150v_a=finite(table[i, 4]),
                       temperature_150v_c=finite(table[i, 2]))
            row["eligible_150v"] = geometry_ok and row["current_150v_a"] is not None
        v, current = row["final_voltage_v"], row["final_current_a"]
        target = next((v0 for v0 in TARGET_VOLTAGES
                       if v is not None and np.isclose(v, v0, rtol=0, atol=tolerance)), None)
        row["eol_voltage_v"] = target
        if v is None or current is None:
            row.update(status="invalid_final_row", reason="Nonfinite final voltage/current")
        elif target is None:
            row.update(status="unsupported_final_voltage", reason=f"Unsupported final voltage {v:g}")
        elif not geometry_ok:
            row.update(status="invalid_geometry", reason="Unknown sensor size code")
        else:
            row.update(status="valid_eol", eligible_eol=True)
            t = row["final_temperature_c"]
            row["eligible_projected_eol"] = t is not None and t > -273.15
    status = Counter(r["status"] for r in rows)
    summary = {
        "module_associations": len(associations),
        "unique_selected_sensors": len(sensors),
        "invalid_or_missing_sensor_associations": sum(
            a["sensor"] is None or not re.fullmatch(r"\d{5}", a["sensor"]) for a in associations),
        "matching_files": sum(r["file"] is not None for r in rows),
        "readable_files": sum(r["sha256"] is not None for r in rows),
        "with_150v_row": sum(r["has_150v"] for r in rows),
        "eligible_150v": sum(r["eligible_150v"] for r in rows),
        "eligible_eol": sum(r["eligible_eol"] for r in rows),
        "eligible_projected_eol": sum(r["eligible_projected_eol"] for r in rows),
        "status_counts": dict(sorted(status.items())),
        "eol_counts_by_voltage": {f"{v:g}": sum(r["eligible_eol"] and r["eol_voltage_v"] == v for r in rows) for v in TARGET_VOLTAGES},
        "projected_eol_counts_by_voltage": {f"{v:g}": sum(r["eligible_projected_eol"] and r["eol_voltage_v"] == v for r in rows) for v in TARGET_VOLTAGES},
        "unsupported_final_voltages": dict(sorted(Counter(
            f"{r['final_voltage_v']:g}" for r in rows if r["status"] == "unsupported_final_voltage").items())),
        "unsupported_final_voltage_details": [
            {"sensor_uid": r["sensor"], "module_names": r["modules"].split(";"),
             "ladder_names": r["ladders"].split(";"),
             "final_voltage_v": r["final_voltage_v"],
             "has_150v": r["has_150v"], "file": r["file"]}
            for r in rows if r["status"] == "unsupported_final_voltage"
        ],
    }
    return {"schema_version": 1, "iv_root": str(root), "tolerance_v": tolerance,
            "summary": summary, "module_sensor_associations": associations,
            "database_warnings": [str(w.message) for w in db_warnings], "sensors": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iv-root", type=Path, required=True)
    parser.add_argument("--tolerance", type=float, default=1e-9)
    parser.add_argument("--output-dir", type=Path, default=Path("iv_report"))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        report = build_report(args.iv_root, args.tolerance)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        json_path = args.output_dir / "iv_report.json"
        csv_path = args.output_dir / "iv_sensors.csv"
        if not args.overwrite and (json_path.exists() or csv_path.exists()):
            raise FileExistsError("Report already exists; use --overwrite")
        mode = "w" if args.overwrite else "x"
        with json_path.open(mode, encoding="utf-8") as out:
            json.dump(report, out, indent=2, allow_nan=False)
            out.write("\n")
        with csv_path.open(mode, newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=list(report["sensors"][0]))
            writer.writeheader()
            writer.writerows(report["sensors"])
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    summary = report["summary"]
    details = summary["unsupported_final_voltage_details"]
    print(json.dumps({k: v for k, v in summary.items()
                      if k != "unsupported_final_voltage_details"}, indent=2))
    print(f"\nUnsupported final voltages ({len(details)} sensors):")
    if details:
        print(f"{'Sensor UID':<12} {'Final [V]':>12}  {'150 V row':<9}  Module name(s)")
        for item in details:
            modules = ", ".join(item["module_names"])
            has_150 = "yes" if item["has_150v"] else "no"
            print(f"{item['sensor_uid']:<12} {item['final_voltage_v']:>12g}  {has_150:<9}  {modules}")
    else:
        print("None")
    print(f"JSON: {json_path}")
    print(f"CSV:  {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
