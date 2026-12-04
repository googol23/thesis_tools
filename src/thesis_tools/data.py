"""Dataset adapters. Fields are semantic names (x, y, weights, xerr, yerr, values)."""
from pathlib import Path
import json
import numpy as np
from .extractors import extract_dataset
from .histograms import load_ascii_histogram, load_root_histogram

def load_dataset(source, root, *, kind=None, project=None, context=None):
    path = Path(root) / source["file"]
    fmt = source.get("format", path.suffix.lower().lstrip("."))
    fields = source.get("columns", {})
    if fmt == "python":
        return extract_dataset(path, source, project, context=context)
    if fmt == "ascii":
        return load_ascii_histogram(path, source, kind)
    if fmt in ("csv", "tsv", "txt", "dat"):
        delimiter = source.get("delimiter", {"csv": ",", "tsv": "\t"}.get(fmt))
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
