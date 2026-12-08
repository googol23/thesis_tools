import json
import numpy as np
import pytest
from thesis_tools.data import load_dataset
from thesis_tools.extraction_context import ExtractionContext
from thesis_tools.plotting import render


def test_ascii_scale(tmp_path):
    (tmp_path / "iv.txt").write_text("100 2e-6 3e-7\n200 4e-6 5e-7\n")
    source = {"format": "ascii", "file": "iv.txt",
              "columns": {"x": 0, "y": 1, "yerr": 2},
              "scale": {"x": .001, "y": 1e6}}
    ctx = ExtractionContext()
    ctx.begin_dataset(0, "iv")
    data = load_dataset(source, tmp_path, kind="errorbar", context=ctx)
    np.testing.assert_allclose(data["x"], [.1, .2])
    np.testing.assert_allclose(data["y"], [2., 4.])
    np.testing.assert_allclose(data["yerr"], [.3, .5])
    assert ctx.snapshot()["datasets"][0]["values"]["source_scale"] == source["scale"]


def test_python_scale_no_mutation(tmp_path, monkeypatch):
    from thesis_tools import data as adapter
    raw = {"x": np.array([1., 2.]), "y": np.array([2e-6, 3e-6]),
           "yerr": np.array([[1e-7, 2e-7], [3e-7, 4e-7]])}
    monkeypatch.setattr(adapter, "extract_dataset", lambda *args, **kwargs: raw)
    source = {"format": "python", "file": "iv.txt", "scale": {"y": 1e6}}
    result = load_dataset(source, tmp_path, kind="errorbar")
    np.testing.assert_allclose(result["y"], [2, 3])
    np.testing.assert_allclose(result["yerr"], [[.1, .2], [.3, .4]])
    np.testing.assert_array_equal(raw["y"], [2e-6, 3e-6])


@pytest.mark.parametrize("scale", [None, [], {"z": 2}, {"y": True},
                                    {"y": 0}, {"y": "-0e6"}, {"y": float("inf")}, {"y": "nan"},
                                    {"y": "1e999"}, {"y": "1e6*2"}, {"y": float("nan")}])
def test_bad_scale(tmp_path, scale):
    with pytest.raises(ValueError, match="source.scale"):
        load_dataset({"file": "missing.txt", "scale": scale}, tmp_path, kind="line")


def test_histogram_scale_rejected(tmp_path):
    with pytest.raises(ValueError, match="currently supports"):
        load_dataset({"file": "missing.txt", "scale": {"x": 2}}, tmp_path, kind="histogram_1d")


def test_render_scale_defaults_and_override(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    (tmp_path / "iv.txt").write_text("100 2e-6\n200 4e-6\n")
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        np.testing.assert_allclose(fig.axes[0].lines[0].get_ydata(), [2, 4])
        np.testing.assert_allclose(fig.axes[0].lines[1].get_ydata(), [2e-6, 4e-6])
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    figure = {"type": "line", "output": "iv.png",
              "source_defaults": {"format": "ascii", "file": "iv.txt",
                                  "columns": {"x": 0, "y": 1}, "scale": {"y": 1e6}},
              "datasets": [{"source": {}}, {"source": {"scale": {"y": 1}}}]}
    output = render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": {}})
    record = json.loads(output.with_name(output.name + ".json").read_text())
    assert record["extraction_metadata"]["datasets"][0]["values"]["source_scale"] == {"y": 1e6}


@pytest.mark.parametrize("factor", ["1e6", "1E+6", "-1e6", "-1.0e+6", -1e6, 1e6])
def test_signed_scientific_scale(tmp_path, factor):
    (tmp_path / "iv.txt").write_text("100 2e-6 3e-7\n200 4e-6 5e-7\n")
    source = {"format": "ascii", "file": "iv.txt",
              "columns": {"x": 0, "y": 1, "yerr": 2},
              "scale": {"y": factor}}
    ctx = ExtractionContext()
    ctx.begin_dataset(0, "iv")
    result = load_dataset(source, tmp_path, kind="errorbar", context=ctx)
    np.testing.assert_allclose(result["y"], np.array([2e-6, 4e-6]) * float(factor))
    np.testing.assert_allclose(result["yerr"], [.3, .5])
    assert ctx.snapshot()["datasets"][0]["values"]["source_scale"] == {"y": float(factor)}


def test_negative_asymmetric_errors(tmp_path, monkeypatch):
    from thesis_tools import data as adapter
    raw = {"x": np.array([1., 2.]), "y": np.array([2e-6, 3e-6]),
           "yerr": np.array([[1e-7, 2e-7], [3e-7, 4e-7]])}
    monkeypatch.setattr(adapter, "extract_dataset", lambda *args, **kwargs: raw)
    result = load_dataset({"format": "python", "file": "iv.txt",
                           "scale": {"y": "-1e6"}}, tmp_path, kind="errorbar")
    np.testing.assert_allclose(result["y"], [-2, -3])
    np.testing.assert_allclose(result["yerr"], [[.3, .4], [.1, .2]])
    np.testing.assert_array_equal(raw["yerr"], [[1e-7, 2e-7], [3e-7, 4e-7]])


def test_yaml_scientific_notation(tmp_path):
    import yaml
    (tmp_path / "iv.txt").write_text("100 2e-6\n")
    source = yaml.safe_load("format: ascii\nfile: iv.txt\ncolumns: {x: 0, y: 1}\nscale: {y: -1e6}\n")
    result = load_dataset(source, tmp_path, kind="line")
    np.testing.assert_allclose(result["y"], [-2])
