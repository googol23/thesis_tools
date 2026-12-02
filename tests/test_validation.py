import numpy as np
import pytest
from thesis_tools.validation import validate_dataset
from thesis_tools.references import check_references
from thesis_tools.provenance import fingerprint
from thesis_tools.reports import write_inventory_csv
import io

@pytest.mark.parametrize("kind,data", [
    ("scatter", {"x": [1, 2], "y": [1]}),
    ("histogram_1d", {"edges": [0, 2, 1], "values": [1, 2]}),
    ("line", {"x": [1], "y": [np.nan]}),
    ("errorbar", {"x": [1], "y": [2], "yerr": [-1]}),
    ("heatmap", {"values": [1, 2]}),
])
def test_bad_arrays(kind, data):
    with pytest.raises(ValueError):
        validate_dataset(kind, data)

def test_binned():
    result = validate_dataset("histogram_1d", {"edges": [0, 1, 3], "values": [2, 4]})
    assert result["values"].tolist() == [2, 4]

def test_references(tmp_path):
    (tmp_path / "main.tex").write_text(r"\label{a} \label{a} \label{b} \cref{a,c}")
    assert check_references(tmp_path) == {"unused_labels": ["b"], "undefined_references": ["c"], "duplicate_labels": ["a"]}

def test_fingerprint(tmp_path):
    path = tmp_path / "data"
    path.write_bytes(b"abc")
    assert fingerprint(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

def test_csv():
    stream = io.StringIO()
    write_inventory_csv({"images": [{"image": "a.png", "usage": "used", "references": []}]}, stream)
    assert "a.png,used" in stream.getvalue()
