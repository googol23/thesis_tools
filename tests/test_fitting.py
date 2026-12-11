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


def test_weighted_rejected():
    with pytest.raises(ValueError, match="event weights"):
        fit_histogram({"x": np.array([1., 2.]), "weights": np.array([1., 1.])},
                      {"model": "gaussian"}, {})


def binned_gaussian():
    from thesis_tools.fitting import gaussian_counts
    edges = np.linspace(2200., 2650., 46)
    counts = gaussian_counts((edges[:-1], edges[1:]), 512., 2420., 45.)
    return {"edges": edges, "values": counts}


def test_prebinned_fit_preserves_counts():
    data = binned_gaussian()
    original = data["values"].copy()
    result = fit_histogram(data, {"model": "gaussian", "range": [2200, 2650]}, {})
    assert result["fit_input"] == "prebinned"
    assert result["fit_mean"] == pytest.approx(2420.)
    assert result["fit_sigma"] == pytest.approx(45.)
    assert result["fit_entries"] == pytest.approx(original.sum())
    np.testing.assert_array_equal(data["values"], original)


def test_prebinned_fit_and_curve_without_moments():
    from thesis_tools.plot_api import draw_figure
    from matplotlib.colors import to_rgba
    cfg = DatasetConfig.from_arrays("histogram_1d", label="gain", statistics=True,
                                     fit={"model": "gaussian", "draw": True},
                                     style={"color": "red"})
    data = binned_gaussian()
    resolved, stats = resolve_histogram_label(cfg, data, {})
    assert "entries" not in stats and "raw_mean" not in stats
    assert stats["mean"] == pytest.approx(2420.)
    assert stats["bin_content_sum"] == pytest.approx(data["values"].sum())
    with draw_figure([(cfg, data)]) as (_, ax):
        assert len(ax.lines) == 1
        assert to_rgba(ax.lines[0].get_color()) == to_rgba("red")
        assert ax.patches[0].get_label() == f"gain: μ={stats['mean']:.3g}, σ={stats['sigma']:.3g}"


def test_prebinned_root_moments_remain_distinct():
    data = {**binned_gaussian(), "root_mean": 2400., "root_sigma": 50., "root_entries": 512.}
    cfg = DatasetConfig.from_arrays("histogram_1d", statistics=True, fit={"model": "gaussian"})
    _, stats = resolve_histogram_label(cfg, data, {})
    assert stats["raw_mean"] == 2400.
    assert stats["raw_sigma"] == 50.
    assert stats["entries"] == 512.
    assert stats["mean"] == pytest.approx(2420.)


def test_prebinned_negative_counts_and_rebinning_rejected():
    data = binned_gaussian()
    with pytest.raises(ValueError, match="rebinned"):
        fit_histogram(data, {"model": "gaussian"}, {"bins": 20})
    data["values"][0] = -1
    with pytest.raises(ValueError, match="nonnegative"):
        fit_histogram(data, {"model": "gaussian"}, {})


def test_prebinned_missing_moments_fallback_rejected():
    cfg = DatasetConfig.from_arrays("histogram_1d", fit={"model": "gaussian", "on_failure": "raw"})
    with pytest.raises(ValueError, match="fallback unavailable"):
        resolve_histogram_label(cfg, {"edges": np.array([0., 1.]), "values": np.array([2.])}, {})


def test_ascii_prebinned_render(tmp_path):
    data = binned_gaussian()
    np.savetxt(tmp_path / "gain.txt", np.column_stack(((data["edges"][:-1] + data["edges"][1:]) / 2, data["values"])))
    figure = {"type": "histogram_1d", "output": "gain.png", "statistics": True,
              "fit": {"model": "gaussian", "draw": True},
              "datasets": [{"label": "gain", "source": {"file": "gain.txt", "format": "ascii"}}]}
    output = render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": {}})
    record = json.loads(output.with_name(output.name + ".json").read_text())
    stats = record["extraction_metadata"]["datasets"][0]["values"]
    assert stats["fit_input"] == "prebinned"
    assert stats["fit_mean"] == pytest.approx(2420.)


def test_prebinned_explicit_decimal_label():
    from thesis_tools.plot_api import draw_figure
    cfg = DatasetConfig.from_arrays("histogram_1d", label="gain", statistics=True,
                                     label_template="{label}: ({fit_mean:.0f} ± {fit_sigma:.0f}) e/LSB",
                                     fit={"model": "gaussian", "draw": True})
    with draw_figure([(cfg, binned_gaussian())]) as (_, ax):
        assert ax.patches[0].get_label() == "gain: (2420 ± 45) e/LSB"


def test_independent_raw_and_fit_legend_labels(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    rng = np.random.default_rng(42)
    x = np.r_[rng.normal(32., 2., 10000), np.full(100, 65.)]
    np.savetxt(tmp_path / "temperature.csv", x, header="temperature_c", comments="")
    figure = {"type": "histogram_1d", "output": "temperature.png",
              "statistics": True, "parameters": {"bins": 100, "range": [0, 100], "histtype": "step"},
              "label_template": "{label}: Mean={raw_mean:.1f}, RMS={raw_rms:.1f} °C",
              "fit": {"model": "gaussian", "range": [20, 45], "draw": True,
                      "legend": {"show": True, "label": "Gaussian: μ={fit_mean:.1f}, σ={fit_sigma:.1f} °C"}},
              "datasets": [{"label": "Temperature", "source": {"format": "csv",
                           "file": "temperature.csv", "columns": {"x": "temperature_c"}}}]}
    original = Figure.savefig
    labels = []
    def inspect(fig, *args, **kwargs):
        labels.extend(text.get_text() for text in fig.axes[0].get_legend().get_texts())
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": {}})
    record = json.loads(output.with_name(output.name + ".json").read_text())
    stats = record["extraction_metadata"]["datasets"][0]["values"]
    assert stats["raw_mean"] == pytest.approx(x.mean())
    assert stats["raw_rms"] == pytest.approx(x.std(ddof=0))
    assert stats["raw_sigma"] == pytest.approx(x.std(ddof=1))
    assert stats["fit_mean"] == pytest.approx(32., abs=.1)
    assert stats["fit_sigma"] == pytest.approx(2., abs=.1)
    assert labels == [f"Temperature: Mean={x.mean():.1f}, RMS={x.std():.1f} °C",
                      f"Gaussian: μ={stats['fit_mean']:.1f}, σ={stats['fit_sigma']:.1f} °C"]
    assert stats["fit_legend_label"] == labels[1]


def test_raw_rms_without_fit():
    cfg = DatasetConfig.from_arrays("histogram_1d", statistics=True,
                                     label_template="{raw_mean:.1f}, {raw_rms:.1f}")
    resolved, stats = resolve_histogram_label(cfg, {"x": np.array([1., 3.])}, {})
    assert resolved.label == "2.0, 1.0"
    assert stats["raw_sigma"] == pytest.approx(np.sqrt(2))


def test_root_rms_and_fit_legend():
    data = {**binned_gaussian(), "root_mean": 2400., "root_sigma": 50., "root_entries": 512.}
    cfg = DatasetConfig.from_arrays("histogram_1d", label="gain", statistics=True,
                                     label_template="{raw_mean:.0f} ± {raw_rms:.0f}",
                                     fit={"model": "gaussian", "draw": True, "legend": {
                                         "show": True, "label": "Fit: {fit_mean:.0f} ± {fit_sigma:.0f}"}})
    resolved, stats = resolve_histogram_label(cfg, data, {})
    assert stats["raw_rms"] == 50.
    assert resolved.label == "2400 ± 50"
    assert resolved.fit_draw_options["legend_label"] == "Fit: 2420 ± 45"


@pytest.mark.parametrize("label", ["{unknown}", "{fit_mean.real}", "{fit_mean!r}", "{fit_mean:{id}}"])
def test_invalid_fit_legend_fields(label):
    with pytest.raises(ValueError, match="fit.legend.label"):
        validate_fit_config({"model": "gaussian", "legend": {"label": label}})


def test_missing_raw_fit_legend_fields():
    cfg = DatasetConfig.from_arrays("histogram_1d", id="gain", fit={"model": "gaussian",
        "draw": True, "legend": {"show": True, "label": "{raw_rms:.2f}"}})
    with pytest.raises(ValueError, match="missing fit legend metadata"):
        resolve_histogram_label(cfg, binned_gaussian(), {})


def test_default_fit_legend_unchanged():
    cfg = DatasetConfig.from_arrays("histogram_1d", label="gain", fit={"model": "gaussian",
        "draw": True, "legend": {"show": True}})
    resolved, stats = resolve_histogram_label(cfg, binned_gaussian(), {})
    assert resolved.fit_draw_options["legend_label"] == "gain fit"
