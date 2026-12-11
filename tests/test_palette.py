import json
import numpy as np
import pytest
from matplotlib.colors import to_rgba
from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.palette import assign_colors, resolve_palette, palette_rcparams
from thesis_tools.plotting import render
from thesis_tools.plot_api import prepare_datasets, draw_figure
from thesis_tools.proximity import delta_e, color_distances, proximity_weights

STYLE = {"palette": {"semantic": {"n_side": "tab:blue", "p_side": "tab:red"},
                     "cycle": ["#009E73", "#E69F00", "#CC79A7"]}}


def configs(datasets, style=STYLE):
    figure = {"type": "line"}
    return assign_colors([DatasetConfig.from_mapping({"source": {}, **ds}, figure, style)
                          for ds in datasets], resolve_palette(style))


def test_roles_and_cycle():
    result = configs([{"color_role": "p_side"}, {}, {"color_role": "n_side"},
                      {"style": {"color": "black"}}, {}, {}, {}])
    assert [c.options["color"] for c in result] == [
        "tab:red", "#009E73", "tab:blue", "black", "#E69F00", "#CC79A7", "#009E73"]
    assert [c.color_source for c in result] == [
        "semantic", "cycle", "semantic", "explicit", "cycle", "cycle", "cycle"]
    assert configs([{}])[0].options["color"] == "#009E73"


def test_overrides_and_hollow_scatter():
    style = {**STYLE, "plot_types": {"line": {"color": "black"}}}
    result = configs([{"color_role": "n_side"}, {"color_role": "p_side", "style": {"color": "orange"}},
                      {}, {"type": "scatter", "color_role": "p_side", "style": {"facecolors": "none"}},
                      {"type": "scatter", "style": {"facecolors": "none", "edgecolors": "purple"}}], style)
    assert [c.options["color"] for c in result[:3]] == ["tab:blue", "orange", "black"]
    assert result[3].options == {"facecolors": "none", "edgecolors": "tab:red"}
    assert result[4].options["edgecolors"] == "purple"


def test_colormaps_and_legacy():
    result = configs([{"type": "histogram_2d", "style": {"cmap": "viridis"}}, {}])
    assert result[0].options == {"cmap": "viridis"}
    assert result[1].options["color"] == "#009E73"
    assert configs([{}], {})[0].options == {}
    assert palette_rcparams(STYLE, resolve_palette(STYLE))["axes.prop_cycle"].by_key()["color"] == STYLE["palette"]["cycle"]


@pytest.mark.parametrize("spec", [
    {"semantic": {"n": "not-a-color"}}, {"cycle": ["C0"]},
    {"cycle": "red"}, {"cycle": ["none"]}, {"typo": []},
])
def test_bad_palette(spec):
    with pytest.raises(ValueError):
        resolve_palette({"palette": spec})


def test_unknown_role():
    with pytest.raises(ValueError, match="unknown color_role"):
        configs([{"color_role": "unknown"}])


def test_render_mixed_and_fit(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    rng = np.random.default_rng(42)
    np.save(tmp_path / "samples.npy", rng.normal(size=4000))
    (tmp_path / "xy.csv").write_text("x,y\n0,1\n1,2\n")
    figure = {"type": "histogram_1d", "output": "palette.png",
              "datasets": [
                  {"id": "p", "label": "p",
                   "source": {"file": "samples.npy"}, "style": {"color_role": "p_side", "histtype": "step", "bins": 40},
                   "fit": {"model": "gaussian", "draw": True}},
                  {"id": "line", "type": "line", "source": {"file": "xy.csv", "columns": {"x": "x", "y": "y"}}},
                  {"id": "n", "type": "scatter", "style": {"color_role": "n_side"},
                   "source": {"file": "xy.csv", "columns": {"x": "x", "y": "y"}}},
                  {"id": "extra", "type": "scatter",
                   "source": {"file": "xy.csv", "columns": {"x": "x", "y": "y"}}}]}
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        ax = fig.axes[0]
        assert to_rgba(ax.lines[0].get_color()) == to_rgba("tab:red")
        assert to_rgba(ax.lines[1].get_color()) == to_rgba("#009E73")
        np.testing.assert_allclose(ax.collections[0].get_facecolors()[0], to_rgba("tab:blue"))
        np.testing.assert_allclose(ax.collections[1].get_facecolors()[0], to_rgba("#E69F00"))
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": STYLE})
    record = json.loads(output.with_name(output.name + ".json").read_text())
    values = [d["values"] for d in record["extraction_metadata"]["datasets"]]
    assert [d["resolved_color"] for d in values] == ["tab:red", "#009E73", "tab:blue", "#E69F00"]


def test_nested_color_role_and_explicit_override():
    dataset = {"style": {"color_role": "n_side", "linewidth": 2}}
    result = configs([dataset, {}, {"style": {"color_role": "p_side", "color": "black"}},
                      {"color_role": "p_side"}, {}])
    assert [c.options["color"] for c in result] == [
        "tab:blue", "#009E73", "black", "tab:red", "#E69F00"]
    assert result[0].options["linewidth"] == 2
    assert all("color_role" not in c.artist_options() for c in result)
    assert dataset["style"]["color_role"] == "n_side"


def test_nested_role_precedence_and_null():
    result = configs([{"color_role": "p_side", "style": {"color_role": "n_side"}},
                      {"color_role": "p_side", "style": {"color_role": None}}])
    assert [c.options["color"] for c in result] == ["tab:blue", "#009E73"]


def test_nested_hollow_scatter_and_invalid_role():
    result = configs([{"type": "scatter", "style": {"color_role": "p_side", "facecolors": "none"}}])
    assert result[0].options == {"facecolors": "none", "edgecolors": "tab:red"}
    with pytest.raises(ValueError, match="unknown color_role"):
        configs([{"style": {"color_role": "unknown"}}])
    with pytest.raises(ValueError, match="single-color dataset"):
        configs([{"type": "heatmap", "style": {"color_role": "n_side"}}])


PROX = {"palette": {"assignment": "proximity",
                    "semantic": {"fixed": "black"},
                    "cycle": ["#D55E00", "#E69F00", "#0072B2", "#000000", "#CC79A7"]}}


def curve_pairs(levels):
    return [(DatasetConfig.from_arrays("line", id=str(i), label=str(i),
                                       style={"marker": "o", "markerfacecolor": "none"}),
             {"x": np.arange(11), "y": np.full(11, y, dtype=float)})
            for i, y in enumerate(levels)]


@pytest.mark.parametrize("a,b,expected", [
    ([50, 2.6772, -79.7751], [50, 0, -82.7485], 2.0425),
    ([50, 3.1571, -77.2803], [50, 0, -82.7485], 2.8615),
    ([50, 0, 0], [50, -1, 2], 2.3669),
    ([50, 2.49, -0.001], [50, -2.49, 0.0009], 7.1792),
])
def test_delta_e_reference(a, b, expected):
    assert float(delta_e(a, b)) == pytest.approx(expected, abs=1e-4)
    assert float(delta_e(b, a)) == pytest.approx(expected, abs=1e-4)


def test_proximity_improves_neighbor_contrast():
    pairs = curve_pairs([0, .01, 1, 1.01])
    axes = {"ylim": [-.1, 1.1]}
    sequential = {"palette": {**PROX["palette"], "assignment": "cycle"}}
    base = prepare_datasets(pairs, sequential, axes=axes)
    result = prepare_datasets(pairs, PROX, axes=axes)
    again = prepare_datasets(pairs, PROX, axes=axes)
    weights = proximity_weights([d for _, d in pairs], axes)

    def score(p):
        d = color_distances([to_rgba(c.options["color"]) for c, _ in p])
        return np.sum(weights*d)

    assert score(result) > score(base)
    assert [c.options for c, _ in result] == [c.options for c, _ in again]
    assert len({c.options["color"] for c, _ in result}) == len(pairs)
    assert all(c.color_source == "proximity" for c, _ in result)
    assert [c.id for c, _ in result] == [c.id for c, _ in pairs]
    for (before, raw), (after, validated) in zip(pairs, result):
        assert "color" not in before.options
        assert after.options["markerfacecolor"] == "none"
        np.testing.assert_array_equal(raw["y"], validated["y"])


def test_proximity_common_domain_and_log_axes():
    a = {"x": [1, 10, 100], "y": [1, 1, 1]}
    b = {"x": [10, 100, 1000], "y": [1.01, 1.01, 1.01]}
    c = {"x": [1000, 10000], "y": [1, 1]}
    d = {"x": [1, 10, 100], "y": [10, 10, 10]}
    w = proximity_weights([a, b, c, d], {"xscale": "log", "yscale": "log",
                                         "xlim": [1, 1000], "ylim": [.1, 100]})
    assert w[0, 1] > w[0, 3] > 0
    assert w[0, 2] == 0
    assert w[1, 2] == 0
    np.testing.assert_allclose(w, w.T)


def test_proximity_fixed_colors_and_balanced_reuse():
    pairs = curve_pairs(np.linspace(0, .1, 12))
    cfg = DatasetConfig.from_arrays("line", color_role="fixed")
    pairs.append((cfg, {"x": [0, 10], "y": [.02, .02]}))
    cfg = DatasetConfig.from_arrays("line", style={"color": "magenta"})
    pairs.append((cfg, {"x": [0, 10], "y": [.04, .04]}))
    result = prepare_datasets(pairs, PROX)
    from collections import Counter
    counts = Counter(c.options["color"] for c, _ in result[:-2])
    assert len(counts) == 5 and max(counts.values())-min(counts.values()) <= 1
    assert result[-2][0].options["color"] == "black"
    assert result[-2][0].color_source == "semantic"
    assert result[-1][0].options["color"] == "magenta"
    assert result[-1][0].color_source == "explicit"


def test_proximity_nonoverlap_fallback_and_other_plot_types():
    a, b = curve_pairs([0, 1])
    b[1]["x"] += 100
    scatter = (DatasetConfig.from_arrays("scatter"), {"x": [0, 1], "y": [0, 1]})
    result = prepare_datasets([a, b, scatter], PROX)
    assert [c.color_source for c, _ in result] == ["cycle"]*3
    assert [c.options["color"] for c, _ in result] == PROX["palette"]["cycle"][:3]


def test_proximity_direct_api_draws_resolved_colors():
    pairs = curve_pairs([0, .01, 1, 1.01])
    axes = {"ylim": [-.1, 1.1]}
    expected = prepare_datasets(pairs, PROX, axes=axes)
    with draw_figure(pairs, style=PROX, axes=axes) as (fig, ax):
        assert [line.get_color() for line in ax.lines] == [c.options["color"] for c, _ in expected]
        assert [line.get_markerfacecolor() for line in ax.lines] == ["none"]*4


@pytest.mark.parametrize("spec", [{"assignment": "random"}, {"assignment": "proximity"}])
def test_invalid_assignment(spec):
    with pytest.raises(ValueError, match="palette.assignment"):
        resolve_palette({"palette": spec})


def test_proximity_render_provenance(tmp_path):
    pairs = curve_pairs([0, .01, 1, 1.01])
    datasets = []
    for cfg, data in pairs:
        file = f"curve_{cfg.id}.csv"
        np.savetxt(tmp_path / file, np.column_stack((data["x"], data["y"])),
                   delimiter=",", header="x,y", comments="")
        datasets.append({"id": cfg.id, "source": {"file": file, "format": "csv",
                                                 "columns": {"x": "x", "y": "y"}}})
    figure = {"type": "line", "output": "curves.png", "datasets": datasets,
              "axes": {"ylim": [-.1, 1.1]}}
    out = render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": PROX})
    record = json.loads(out.with_name(out.name + ".json").read_text())
    values = [d["values"] for d in record["extraction_metadata"]["datasets"]]
    assert all(v["color_source"] == "proximity" for v in values)
    expected = prepare_datasets(pairs, PROX, axes=figure["axes"])
    assert [v["resolved_color"] for v in values] == [c.options["color"] for c, _ in expected]
