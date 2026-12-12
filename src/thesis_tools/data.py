"""Dataset adapters. Fields are semantic names (x, y, weights, xerr, yerr, values)."""
from pathlib import Path
import json
import math
import re
import csv
import numpy as np
from .extractors import extract_dataset
from .histograms import load_ascii_histogram, load_root_histogram

TABULAR_FORMATS = frozenset({"csv", "tsv", "txt", "dat"})


def _filtered_table(path, delimiter, fields, filters, context, *, missing=None, record_filters=True):
    """Filter rows, then parse only the selected numerical columns.

    An explicit missing policy uses this strict, rectangular table parser.
    Missing values are recognized separately from malformed numbers.
    """
    if not isinstance(fields, dict) or not fields or any(not isinstance(v, str) for v in fields.values()):
        raise ValueError("Tabular columns must map plot fields to column names")
    if not isinstance(filters, dict):
        raise ValueError("source.filters must be a mapping")
    for column, expected in filters.items():
        values = expected if isinstance(expected, list) else [expected]
        if not isinstance(column, str) or not values or any(
            type(v) not in (str, int, float) or
            (isinstance(v, float) and not math.isfinite(v)) for v in values
        ):
            raise ValueError("source.filters requires column names and nonempty lists or scalar strings/numbers")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if delimiter is None:
            rows = (line.split() for line in stream if line.strip() and not line.lstrip().startswith("#"))
        elif isinstance(delimiter, str) and len(delimiter) == 1:
            rows = (row for row in csv.reader(stream, delimiter=delimiter, strict=True) if row and any(cell.strip() for cell in row))
        else:
            raise ValueError("Filtered tables require a single-character or whitespace delimiter")
        try:
            header = [cell.strip() for cell in next(rows)]
        except StopIteration:
            raise ValueError("Filtered table has no header") from None
        if len(set(header)) != len(header):
            raise ValueError("Filtered table has duplicate column names")
        for column in filters:
            if column not in header:
                raise ValueError(f"Unknown filter column: {column}")
        for column in fields.values():
            if column not in header:
                raise ValueError(f"Unknown data column: {column}")
        conditions = [(header.index(column), expected if isinstance(expected, list) else [expected])
                      for column, expected in filters.items()]
        indices = {key: header.index(column) for key, column in fields.items()}
        selected = {key: [] for key in fields}
        total = matched = dropped = 0

        def matches(cell, expected):
            if isinstance(expected, str):
                return cell == expected
            try:
                # Preserve exact integer comparisons, including large identifiers.
                from decimal import Decimal, InvalidOperation
                return Decimal(cell).is_finite() and Decimal(cell) == Decimal(str(expected))
            except InvalidOperation:
                return False

        for row in rows:
            total += 1
            if len(row) != len(header):
                raise ValueError(f"Malformed table row {total}: expected {len(header)} columns")
            if not all(any(matches(row[index].strip(), value) for value in accepted)
                       for index, accepted in conditions):
                continue
            matched += 1
            values = {}
            absent = []
            for key, index in indices.items():
                cell = row[index].strip()
                if missing is not None and cell.casefold() in ("", "nan", "na", "n/a"):
                    absent.append(header[index])
                    continue
                try:
                    value = float(cell)
                except ValueError:
                    raise ValueError(f"Non-numeric data in selected row {total}, column {header[index]}") from None
                if missing is not None and not math.isfinite(value):
                    raise ValueError(f"Non-finite data in selected row {total}, column {header[index]}")
                values[key] = value
            if absent:
                if missing == "error":
                    raise ValueError(f"Missing data in selected row {total}, column {absent[0]}")
                dropped += 1
                continue
            for key, value in values.items():
                selected[key].append(value)
    if not matched:
        raise ValueError("No rows matched source.filters" if record_filters else "Tabular source has no data rows")
    if matched == dropped:
        raise ValueError("No data rows remain after dropping missing measurements")
    if context is not None:
        if record_filters:
            context.record_metadata("row_filters", filters)
        context.record_metadata("total_rows", total)
        context.record_metadata("matched_rows", matched)
        if missing is not None:
            context.record_metadata("missing_policy", missing)
            context.record_metadata("dropped_missing_rows", dropped)
            context.record_metadata("retained_rows", matched - dropped)
    return {key: np.asarray(values, dtype=float) for key, values in selected.items()}


def load_ascii_xy(path, source, kind):
    """Select zero-based numeric columns, including negative indices from the end."""
    fields = source.get("columns", {})
    allowed = {"x", "y", "xerr", "yerr"} if kind == "errorbar" else {"x", "y"}
    if (not isinstance(fields, dict) or not {"x", "y"} <= fields.keys()
            or set(fields) - allowed or any(type(i) is not int for i in fields.values())):
        raise ValueError("ASCII XY columns must map x and y (and optional errorbar errors) to integer indices")
    skiprows = source.get("skiprows", 0)
    if type(skiprows) is not int or skiprows < 0:
        raise ValueError("ASCII skiprows must be a nonnegative integer")
    delimiter = source.get("delimiter")
    if delimiter is not None and (not isinstance(delimiter, str) or len(delimiter) != 1):
        raise ValueError("ASCII delimiter must be null (whitespace) or a single character")
    table = np.loadtxt(path, delimiter=delimiter, skiprows=skiprows,
                       usecols=tuple(fields.values()), ndmin=2)
    if not table.size or not np.isfinite(table).all():
        raise ValueError("ASCII XY requires nonempty finite selected columns")
    return {name: table[:, i] for i, name in enumerate(fields)}


def load_dataset(source, root, *, kind=None, project=None, context=None):
    """Load a dataset and apply explicit XY unit conversions after extraction."""
    raw_scale = source.get("scale", {})
    if not isinstance(raw_scale, dict) or set(raw_scale) - {"x", "y"}:
        raise ValueError("source.scale must map x and/or y to finite nonzero factors")
    scale = {}
    for axis, factor in raw_scale.items():
        # PyYAML may parse compact scientific notation (e.g. -1e6) as text.
        if isinstance(factor, str) and re.fullmatch(
                r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",
                factor.strip()):
            factor = float(factor)
        try:
            valid = type(factor) in (int, float) and math.isfinite(factor) and factor != 0
        except OverflowError:
            valid = False
        if not valid:
            raise ValueError("source.scale factors must be finite nonzero numbers")
        scale[axis] = float(factor)
    if scale and kind not in ("line", "scatter", "errorbar"):
        raise ValueError("source.scale currently supports line, scatter and errorbar datasets")
    data = _load_dataset(source, root, kind=kind, project=project, context=context)
    if not scale:
        return data
    from .validation import validate_dataset
    data = validate_dataset(kind, data)
    result = dict(data)
    for axis, factor in scale.items():
        for key in (axis, axis + "err"):
            if key in data:
                with np.errstate(over="ignore", invalid="ignore"):
                    if key == axis:
                        result[key] = data[key].astype(float) * factor
                    else:
                        errors = data[key].astype(float)
                        # Asymmetric lower/upper errors exchange sides on reflection.
                        if factor < 0 and errors.ndim == 2:
                            errors = errors[::-1]
                        result[key] = errors * abs(factor)
    result = validate_dataset(kind, result)
    if context is not None:
        context.record_metadata("source_scale", scale)
    return result


def _load_dataset(source, root, *, kind=None, project=None, context=None):
    path = Path(root) / source["file"]
    fmt = source.get("format", path.suffix.lower().lstrip("."))
    fields = source.get("columns", {})
    if "filters" in source and fmt not in TABULAR_FORMATS:
        raise ValueError("source.filters is supported only for CSV/TSV/TXT/DAT tables")
    missing = None
    if "missing" in source:
        missing = source["missing"]
        if missing not in ("error", "drop"):
            raise ValueError("source.missing must be error or drop")
        if fmt not in TABULAR_FORMATS:
            raise ValueError("source.missing is supported only for CSV/TSV/TXT/DAT tables")
    if fmt != "root" and ("canvas" in source or "drop_zero_bins" in source):
        raise ValueError("source.canvas and drop_zero_bins require ROOT format")
    if fmt == "python":
        return extract_dataset(path, source, project, context=context)
    if fmt == "ascii":
        if kind in ("line", "scatter", "errorbar"):
            return load_ascii_xy(path, source, kind)
        return load_ascii_histogram(path, source, kind)
    if fmt in ("csv", "tsv", "txt", "dat"):
        delimiter = source.get("delimiter", {"csv": ",", "tsv": "\t"}.get(fmt))
        if "filters" in source or missing is not None:
            return _filtered_table(path, delimiter, fields, source.get("filters", {}), context,
                                   missing=missing, record_filters="filters" in source)
        raw = np.genfromtxt(path, delimiter=delimiter, names=True, encoding="utf-8")
        return {key: np.atleast_1d(raw[name]) for key, name in fields.items()}
    if fmt == "json":
        raw = json.loads(path.read_text())
        return {key: np.asarray(raw[name]) for key, name in fields.items()}
    if fmt == "npy":
        return {"x": np.load(path, allow_pickle=False)}
    if fmt == "npz":
        with np.load(path, allow_pickle=False) as raw:
            return {key: raw[name] for key, name in fields.items()}
    if fmt in ("h5", "hdf5"):
        import h5py
        with h5py.File(path, "r") as raw:
            return {key: np.asarray(raw[name]) for key, name in (fields or {"x": source["path"]}).items()}
    if fmt == "root":
        import uproot
        object_path = source.get("object", source.get("path"))
        if not isinstance(object_path, str) or not object_path:
            raise ValueError("ROOT source requires a histogram object path")
        drop = source.get("drop_zero_bins", False)
        if not isinstance(drop, bool):
            raise ValueError("ROOT source.drop_zero_bins must be boolean")
        if drop and kind not in ("scatter", "line"):
            raise ValueError("drop_zero_bins requires ROOT TH1 scatter or line data")
        if "canvas" in source:
            from .root_canvas import load_canvas_histograms
            canvas = source["canvas"]
            if not isinstance(canvas, str) or not canvas.strip():
                raise ValueError("ROOT source.canvas must be a nonempty string")
            key = ("root_canvas_export", str(path.resolve()), canvas)
            factory = lambda: load_canvas_histograms(path, canvas)
            objects, info = context.get_or_compute(key, factory) if context is not None else factory()
            function = info.get("functions", {}).get(object_path)
            if function is not None:
                if not function["supported"]:
                    raise ValueError(f"Unsupported TF1 {object_path!r}: only formula-backed constants are supported")
                if kind != "line" or drop:
                    raise ValueError("ROOT canvas TF1 requires line data without drop_zero_bins")
                if context is not None:
                    context.record_metadata("root_function", function)
            if object_path not in objects:
                raise ValueError(f"Object {object_path!r} not found in ROOT canvas {canvas!r}")
            data = objects[object_path]
            if context is not None:
                context.record_metadata("root_canvas_export", {
                    "canvas": canvas, "object": object_path, "mode": "temporary",
                    "root_version": info["root_version"], "uproot_version": uproot.__version__})
        else:
            with uproot.open(path) as raw:
                data = load_root_histogram(raw[object_path])
        if kind in ("scatter", "line") and "edges" in data:
            from .validation import validate_dataset
            data = validate_dataset("histogram_1d", data)
            edges = data["edges"].astype(float)
            x, y = edges[:-1] + np.diff(edges) / 2, data["values"]
            if drop:
                mask = y != 0
                if not mask.any():
                    raise ValueError("No nonzero ROOT histogram bins remain")
                if context is not None:
                    context.record_metadata("root_bin_selection", {
                        "drop_zero_bins": True, "total_bins": len(y),
                        "selected_bins": int(mask.sum())})
                x, y = x[mask], y[mask]
            return {"x": x, "y": y}
        if drop:
            raise ValueError("drop_zero_bins requires a ROOT TH1 histogram")
        return data
    raise ValueError(f"Unsupported data format: {fmt}")
