"""Dataset adapters. Fields are semantic names (x, y, weights, xerr, yerr, values)."""
from pathlib import Path
import json
import math
import csv
import numpy as np
from .extractors import extract_dataset
from .histograms import load_ascii_histogram, load_root_histogram

TABULAR_FORMATS = frozenset({"csv", "tsv", "txt", "dat"})


def _filtered_table(path, delimiter, fields, filters, context):
    """Filter original text cells before converting selected plot fields."""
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
        total = matched = 0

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
            for key, index in indices.items():
                try:
                    selected[key].append(float(row[index]))
                except ValueError:
                    raise ValueError(f"Non-numeric data in selected row {total}, column {header[index]}") from None
    if not matched:
        raise ValueError("No rows matched source.filters")
    if context is not None:
        context.record_metadata("row_filters", filters)
        context.record_metadata("total_rows", total)
        context.record_metadata("matched_rows", matched)
    return {key: np.asarray(values, dtype=float) for key, values in selected.items()}


def load_dataset(source, root, *, kind=None, project=None, context=None):
    path = Path(root) / source["file"]
    fmt = source.get("format", path.suffix.lower().lstrip("."))
    fields = source.get("columns", {})
    if "filters" in source and fmt not in TABULAR_FORMATS:
        raise ValueError("source.filters is supported only for CSV/TSV/TXT/DAT tables")
    if fmt == "python":
        return extract_dataset(path, source, project, context=context)
    if fmt == "ascii":
        return load_ascii_histogram(path, source, kind)
    if fmt in ("csv", "tsv", "txt", "dat"):
        delimiter = source.get("delimiter", {"csv": ",", "tsv": "\t"}.get(fmt))
        if "filters" in source:
            return _filtered_table(path, delimiter, fields, source["filters"], context)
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
        with uproot.open(path) as raw:
            object_path = source.get("object", source.get("path"))
            if not isinstance(object_path, str) or not object_path:
                raise ValueError("ROOT source requires a histogram object path")
            data = load_root_histogram(raw[object_path])
            if kind in ("scatter", "line") and "edges" in data:
                # A TH1 may store measurements per channel rather than counts.
                # Validate the original bins before converting to XY points.
                from .validation import validate_dataset
                data = validate_dataset("histogram_1d", data)
                edges = data["edges"].astype(float)
                return {"x": edges[:-1] + np.diff(edges) / 2,
                        "y": data["values"]}
            return data
    raise ValueError(f"Unsupported data format: {fmt}")
