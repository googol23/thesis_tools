"""Dataset adapters. Fields are semantic names (x, y, weights, xerr, yerr, values)."""
from pathlib import Path
import json
import numpy as np

def load_dataset(source, root):
    path = Path(root) / source["file"]
    fmt = source.get("format", path.suffix.lower().lstrip("."))
    fields = source.get("columns", {})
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
            tree = raw[source["path"]]
            return {key: tree[name].array(library="np") for key, name in fields.items()}
    raise ValueError(f"Unsupported data format: {fmt}")
