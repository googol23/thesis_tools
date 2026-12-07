import json
import numpy as np
import pytest
from thesis_tools.data import load_dataset
from thesis_tools.extraction_context import ExtractionContext
from thesis_tools.plotting import render


@pytest.fixture
def table(tmp_path):
    (tmp_path / "vddm.csv").write_text(
        'side,module,hw_addr,vddm_mv,temperature_c\n'
        'N,"M,1",01,1198.0,21.1\n'
        'P,"M,1",02,1203.0,21.4\n'
        'N,M2,01,1199.5,20.9\n'
        'P,M2,02,1201.7,21.0\n')
    return tmp_path


def source(filters):
    return {"format": "csv", "file": "vddm.csv",
            "columns": {"x": "vddm_mv"}, "filters": filters}


def test_string_filter_and_metadata(table):
    context = ExtractionContext()
    context.begin_dataset(0, "n")
    result = load_dataset(source({"side": "N"}), table, context=context)
    np.testing.assert_allclose(result["x"], [1198., 1199.5])
    assert context.snapshot()["datasets"][0]["values"] == {
        "row_filters": {"side": "N"}, "total_rows": 4, "matched_rows": 2}


def test_multiple_filters(table):
    result = load_dataset(source({"module": ["M,1", "M2"], "hw_addr": 2, "side": "P"}), table)
    np.testing.assert_allclose(result["x"], [1203., 1201.7])


def test_single_row_and_exact_text(table):
    result = load_dataset(source({"module": "M,1", "hw_addr": "01"}), table)
    np.testing.assert_allclose(result["x"], [1198.])
    assert result["x"].shape == (1,)


@pytest.mark.parametrize("filters, message", [
    ({"missing": "N"}, "Unknown filter column"),
    ({"side": "X"}, "No rows matched"),
    ({"side": "n"}, "No rows matched"),
    ({"hw_addr": "1"}, "No rows matched"),
    ({"side": []}, "source.filters"),
    ({"side": True}, "source.filters"),
    ({"side": {"eq": "N"}}, "source.filters"),
    (["N"], "source.filters"),
    (None, "source.filters"),
])
def test_invalid_filters(table, filters, message):
    with pytest.raises(ValueError, match=message):
        load_dataset(source(filters), table)


@pytest.mark.parametrize("fmt, delimiter", [("tsv", "\t"), ("txt", " "), ("dat", " ")])
def test_other_tables(tmp_path, fmt, delimiter):
    (tmp_path / f"data.{fmt}").write_text(
        delimiter.join(["side", "value"]) + "\n" +
        delimiter.join(["N", "1.5"]) + "\n" +
        delimiter.join(["P", "2.5"]) + "\n")
    result = load_dataset({"file": f"data.{fmt}", "columns": {"x": "value"},
                           "filters": {"side": "P"}}, tmp_path)
    np.testing.assert_allclose(result["x"], [2.5])


def test_unsupported_format(tmp_path):
    with pytest.raises(ValueError, match="only for CSV"):
        load_dataset({"file": "data.npy", "filters": {"side": "N"}}, tmp_path)


def test_render_split(table):
    figure = {"type": "histogram_1d", "output": "vddm.png",
              "statistics": True, "shared_histogram_bins": True,
              "parameters": {"bins": 5, "histtype": "step"},
              "source_defaults": {"file": "vddm.csv", "columns": {"x": "vddm_mv"}},
              "datasets": [
                  {"id": "n", "label": "n-side", "source": {"filters": {"side": "N"}},
                   "style": {"color_role": "n_side"}},
                  {"id": "p", "label": "p-side", "source": {"filters": {"side": "P"}},
                   "style": {"color_role": "p_side"}}]}
    style = {"palette": {"semantic": {"n_side": "tab:blue", "p_side": "tab:red"}}}
    output = render(figure, {"data": table, "output": table / "out", "style": style})
    record = json.loads(output.with_name(output.name + ".json").read_text())
    n, p = [d["values"] for d in record["extraction_metadata"]["datasets"]]
    assert n["entries"] == p["entries"] == 2
    assert n["mean"] == pytest.approx(1198.75)
    assert p["mean"] == pytest.approx(1202.35)
    assert n["resolved_color"] == "tab:blue"
    assert p["resolved_color"] == "tab:red"
    assert n["matched_rows"] == p["matched_rows"] == 2
