import json
import numpy as np
import pytest
from matplotlib.colors import to_rgba
from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.palette import assign_colors, resolve_palette, palette_rcparams
from thesis_tools.plotting import render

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
