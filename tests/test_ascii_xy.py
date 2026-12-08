import numpy as np
import pytest
from thesis_tools.data import load_dataset
from thesis_tools.validation import validate_dataset
from thesis_tools.plotting import render


@pytest.mark.parametrize("kind", ["line", "scatter", "errorbar"])
@pytest.mark.parametrize("delimiter", [None, ":"])
@pytest.mark.parametrize("last", [4, -1])
def test_ascii_xy(tmp_path, kind, delimiter, last):
    sep = delimiter or " "
    path = tmp_path / "iv.txt"
    path.write_text("V/D:I:T:RH:Ic\n" + sep.join(["150", "unused", "20", "40", "1e-6"])
                    + "\n" + sep.join(["200", "unused", "21", "42", "2e-6"]) + "\n")
    source = {"format": "ascii", "file": path.name, "skiprows": 1,
              "delimiter": delimiter, "columns": {"x": 0, "y": last}}
    data = validate_dataset(kind, load_dataset(source, tmp_path, kind=kind))
    np.testing.assert_array_equal(data["x"], [150, 200])
    np.testing.assert_array_equal(data["y"], [1e-6, 2e-6])


def test_single_row_errors(tmp_path):
    (tmp_path / "one.txt").write_text("1 2 .3\n")
    source = {"format": "ascii", "file": "one.txt",
              "columns": {"x": 0, "y": 1, "yerr": 2}}
    data = validate_dataset("errorbar", load_dataset(source, tmp_path, kind="errorbar"))
    np.testing.assert_array_equal(data["yerr"], [.3])


@pytest.mark.parametrize("columns", [{}, {"x": True, "y": 1}, {"x": "0", "y": 1},
                                     {"x": 0, "y": 1, "bad": 2}])
def test_invalid_columns(tmp_path, columns):
    with pytest.raises(ValueError, match="ASCII XY columns"):
        load_dataset({"format": "ascii", "file": "unused.txt", "columns": columns},
                     tmp_path, kind="line")


def test_render_ascii_xy(tmp_path):
    (tmp_path / "iv.txt").write_text("header\n150 1e-6\n200 2e-6\n")
    source = {"format": "ascii", "file": "iv.txt", "skiprows": 1,
              "columns": {"x": 0, "y": -1}}
    figure = {"type": "line", "output": "iv.png", "datasets": [{"source": source}]}
    assert render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": {}}).is_file()
