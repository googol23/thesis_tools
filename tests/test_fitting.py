import json
import numpy as np
import pytest

from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.fitting import fit_histogram, validate_fit_config
from thesis_tools.plot_methods import resolve_histogram_label
from thesis_tools.plotting import render


def test_csv_gaussian_overlay(tmp_path):
    rng = np.random.default_rng(42)
    n = np.r_[rng.normal(1.2, .04, 10000), np.full(100, 2.)]
    p = rng.normal(1.4, .06, len(n))
    with (tmp_path / "lv.csv").open("w") as stream:
        stream.write("module,aft_current_1p2_n,aft_current_1p2_p\n")
        for a, b in zip(n, p):
            stream.write(f"MOD,{a},{b}\n")
    figure = {"type": "histogram_1d", "output": "lv.png",
              "statistics": True, "shared_histogram_bins": True,
              "parameters": {"bins": 100, "range": [1., 2.1], "histtype": "step"},
              "label_template": "{label}: {mean:.3f}, {sigma:.3f}",
              "source_defaults": {"format": "csv", "file": "lv.csv"},
              "datasets": [
                  {"label": "n", "source": {"columns": {"x": "aft_current_1p2_n"}},
                   "fit": {"model": "gaussian", "range": [1.05, 1.35]}},
                  {"label": "p", "source": {"columns": {"x": "aft_current_1p2_p"}},
                   "fit": {"model": "gaussian", "range": [1.2, 1.6]}}]}
    project = {"data": tmp_path, "output": tmp_path / "out", "style": {}}
    output = render(figure, project)
    manifest = json.loads(output.with_name(output.name + ".json").read_text())
    a, b = [d["values"] for d in manifest["extraction_metadata"]["datasets"]]
    assert a["mean"] == pytest.approx(1.2, abs=.005)
    assert a["sigma"] == pytest.approx(.04, abs=.005)
    assert b["mean"] == pytest.approx(1.4, abs=.005)
    assert b["sigma"] == pytest.approx(.06, abs=.005)
    assert a["raw_mean"] == pytest.approx(n.mean())
    assert a["raw_sigma"] == pytest.approx(n.std(ddof=1))
    assert a["entries"] == len(n)
    assert a["fit_entries"] < a["entries"]
    assert a["fit_mean"] == a["mean"]
    assert a["resolved_label"] == f"n: {a['mean']:.3f}, {a['sigma']:.3f}"
    assert a["fit_success"] is True


def test_fit_failure_explicit_fallback():
    data = {"x": np.array([1., 1., 1.])}
    figure = {"type": "histogram_1d", "statistics": True,
              "label_template": "{label}: {fit_mean:.3f}"}
    ds = {"id": "n", "source": {}, "fit": {"model": "gaussian"}}
    cfg = DatasetConfig.from_mapping(ds, figure, {})
    with pytest.raises(ValueError, match="occupied bins"):
        resolve_histogram_label(cfg, data, {})
    ds["fit"]["on_failure"] = "raw"
    cfg = DatasetConfig.from_mapping(ds, figure, {})
    with pytest.warns(UserWarning, match="raw statistics"):
        resolved, stats = resolve_histogram_label(cfg, data, {})
    assert "raw; fit failed" in resolved.label
    assert stats["fit_success"] is False
    assert "fit_mean" not in stats
    assert resolved.fit is None


@pytest.mark.parametrize("config", [
    {"model": "unknown"}, {"model": "gaussian", "range": [2, 1]},
    {"model": "gaussian", "on_failure": "ignore"}, {"model": "gaussian", "typo": 1},
])
def test_bad_fit_config(config):
    with pytest.raises(ValueError):
        validate_fit_config(config)


def test_fit_inheritance_and_disable():
    figure = {"type": "histogram_1d", "fit": {"model": "gaussian"}}
    assert DatasetConfig.from_mapping({"source": {}}, figure, {}).fit["model"] == "gaussian"
    assert DatasetConfig.from_mapping({"source": {}, "fit": None}, figure, {}).fit is None
    with pytest.raises(ValueError, match="histogram_1d"):
        DatasetConfig.from_mapping({"source": {}, "type": "line"}, figure, {})


def test_prebinned_and_weighted_rejected():
    for data in ({"edges": np.array([0., 1.]), "values": np.array([2.])},
                 {"x": np.array([1., 2.]), "weights": np.array([1., 1.])}):
        with pytest.raises(ValueError, match="raw unweighted"):
            fit_histogram(data, {"model": "gaussian"}, {})


def gaussian_curve(x, result, *, density=False):
    """Continuous expected count in a sliding bin of the actual bin width."""
    width = result["fit_bin_width"]
    if width is None:
        raise ValueError("Fit curve drawing requires uniform histogram bins")
    y = gaussian_counts((x - width / 2, x + width / 2),
                        result["fit_amplitude"], result["fit_mean"], result["fit_sigma"])
    if density:
        y = y / (result["fit_histogram_entries"] * width)
    return y


CURVES = {"gaussian": gaussian_curve}


def evaluate_fit_curve(result, config, options):
    """Evaluate the successful model only over its selected bin interval."""
    x = np.linspace(result["fit_bin_min"], result["fit_bin_max"], config["points"])
    y = CURVES[result["fit_model"]](x, result, density=options.get("density", False))
    return x, y
