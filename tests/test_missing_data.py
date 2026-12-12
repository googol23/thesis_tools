"""Missing-value policy for rectangular named-column tables."""
import json
import numpy as np
import pytest

from thesis_tools.data import load_dataset
from thesis_tools.validation import validate_dataset
from thesis_tools.extraction_context import ExtractionContext
from thesis_tools.plotting import render


def test_independent_curve_ranges_and_metadata(tmp_path):
    (tmp_path / "iv.csv").write_text("Voltage,A,B\n10,0.1,0.3\n20,0.2,0.4\n30,,0.5\n40, NaN ,0.6\n")
    src = {"file": "iv.csv", "missing": "drop"}
    ctx = ExtractionContext()
    ctx.begin_dataset(0, "A")
    a = load_dataset({**src, "columns": {"x": "Voltage", "y": "A"}},
                     tmp_path, kind="line", context=ctx)
    ctx.begin_dataset(1, "B")
    b = load_dataset({**src, "columns": {"x": "Voltage", "y": "B"}},
                     tmp_path, kind="line", context=ctx)
    np.testing.assert_array_equal(a["x"], [10, 20])
    np.testing.assert_allclose(a["y"], [.1, .2])
    np.testing.assert_array_equal(b["x"], [10, 20, 30, 40])
    np.testing.assert_allclose(b["y"], [.3, .4, .5, .6])
    values = [d["values"] for d in ctx.snapshot()["datasets"]]
    assert values[0] == {"missing_policy": "drop", "total_rows": 4,
                         "matched_rows": 4, "dropped_missing_rows": 2, "retained_rows": 2}
    assert values[1]["dropped_missing_rows"] == 0


def test_filters_uncertainties_and_scale(tmp_path):
    (tmp_path / "data.csv").write_text(
        "side,x,y,err\nN,1,2,0.2\nN,2,N/A,0.3\nN,3,4,NA\nP,4,bad,0.2\nN,5,6,0.4\n")
    ctx = ExtractionContext()
    ctx.begin_dataset(0, "n")
    src = {"file": "data.csv", "missing": "drop", "filters": {"side": "N"},
           "columns": {"x": "x", "y": "y", "yerr": "err"}, "scale": {"y": 2}}
    result = load_dataset(src, tmp_path, kind="errorbar", context=ctx)
    np.testing.assert_array_equal(result["x"], [1, 5])
    np.testing.assert_array_equal(result["y"], [4, 12])
    np.testing.assert_allclose(result["yerr"], [.4, .8])
    meta = ctx.snapshot()["datasets"][0]["values"]
    assert meta["total_rows"] == 5 and meta["matched_rows"] == 4
    assert meta["dropped_missing_rows"] == 2 and meta["retained_rows"] == 2


@pytest.mark.parametrize("row, message", [
    ("2,bad", "Non-numeric"),
    ("2,inf", "Non-finite"),
    (",bad", "Non-numeric"),
    (",inf", "Non-finite"),
    ("2", "Malformed table row"),
    ("2,3,4", "Malformed table row"),
])
def test_drop_does_not_hide_corruption(tmp_path, row, message):
    (tmp_path / "data.csv").write_text("x,y\n1,2\n" + row + "\n")
    with pytest.raises(ValueError, match=message):
        load_dataset({"file": "data.csv", "missing": "drop",
                      "columns": {"x": "x", "y": "y"}}, tmp_path, kind="line")


def test_default_and_explicit_error(tmp_path):
    (tmp_path / "data.csv").write_text("x,y\n1,2\n2,\n")
    src = {"file": "data.csv", "columns": {"x": "x", "y": "y"}}
    with pytest.raises(ValueError, match="finite"):
        validate_dataset("line", load_dataset(src, tmp_path, kind="line"))
    with pytest.raises(ValueError, match="Missing data"):
        load_dataset({**src, "missing": "error"}, tmp_path, kind="line")


def test_empty_and_invalid_policy(tmp_path):
    (tmp_path / "data.csv").write_text("x,y\n1,\n2,NaN\n")
    src = {"file": "data.csv", "columns": {"x": "x", "y": "y"}}
    with pytest.raises(ValueError, match="No data rows remain"):
        load_dataset({**src, "missing": "drop"}, tmp_path)
    for policy in (None, True, "ignore", []):
        with pytest.raises(ValueError, match="source.missing"):
            load_dataset({**src, "missing": policy}, tmp_path)
    with pytest.raises(ValueError, match="only for CSV"):
        load_dataset({"file": "data.npy", "missing": "drop"}, tmp_path)


@pytest.mark.parametrize("suffix, delimiter", [("tsv", "\t"), ("txt", " "), ("dat", " ")])
def test_other_named_tables(tmp_path, suffix, delimiter):
    (tmp_path / f"data.{suffix}").write_text(
        "\n".join(delimiter.join(r) for r in [("x", "y"), ("1", "2"), ("2", "NA")]) + "\n")
    result = load_dataset({"file": f"data.{suffix}", "missing": "drop",
                           "columns": {"x": "x", "y": "y"}}, tmp_path)
    np.testing.assert_array_equal(result["x"], [1])
    np.testing.assert_array_equal(result["y"], [2])


def test_render_with_proximity_and_provenance(tmp_path):
    (tmp_path / "iv.csv").write_text("Voltage,A,B\n10,0.1,0.3\n20,0.2,0.4\n30,,0.5\n")
    figure = {"type": "line", "output": "iv.png",
              "source_defaults": {"file": "iv.csv", "missing": "drop"},
              "datasets": [{"id": name, "source": {"columns": {"x": "Voltage", "y": name}}}
                           for name in ("A", "B")]}
    style = {"palette": {"assignment": "proximity", "cycle": ["#0072B2", "#D55E00", "#000000"]}}
    output = render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": style})
    record = json.loads(output.with_name(output.name + ".json").read_text())
    values = [d["values"] for d in record["extraction_metadata"]["datasets"]]
    assert [v["retained_rows"] for v in values] == [2, 3]
    assert [v["dropped_missing_rows"] for v in values] == [1, 0]
