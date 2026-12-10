import json
import numpy as np
import pytest
from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.multipanel import FigureConfig, PanelConfig, grid_positions, draw_multipanel
from thesis_tools.plotting import render
from thesis_tools.registry import classify


def test_five_panel_stack():
    cfg = DatasetConfig.from_arrays("scatter", label="data")
    panels = [(PanelConfig(str(i), axes={"ylabel": "Y"}), [(cfg, {"x": [1, 2], "y": [i, i+1]})])
              for i in range(5)]
    with draw_multipanel(FigureConfig(5, 1, sharex=True, sharey=True), panels) as (fig, axes):
        assert len(fig.axes) == 5
        assert axes["0"].get_shared_x_axes().joined(axes["0"], axes["4"])
        assert axes["0"].get_ylim() == axes["4"].get_ylim()
        assert not axes["0"].get_xticklabels()
        assert axes["4"].get_xticklabels()


def test_explicit_cells_and_legend():
    config = FigureConfig(2, 2, legend={"mode": "shared", "position": [1, 1]})
    panels = [PanelConfig("wide", colspan=2), PanelConfig("small")]
    assert grid_positions(config, panels) == {"wide": (0, 0), "small": (1, 0)}
    cfg = DatasetConfig.from_arrays("line", label="same")
    with draw_multipanel(config, [(p, [(cfg, {"x": [1, 2], "y": [1, 2]})]) for p in panels]) as (fig, axes):
        assert len(fig.axes) == 3
        assert all(ax.get_legend() is None for ax in axes.values())
        assert len(fig.axes[-1].get_legend().get_texts()) == 1


@pytest.mark.parametrize("panels", [
    [PanelConfig("a", position=(0, 0)), PanelConfig("b", position=(0, 0))],
    [PanelConfig("a", rowspan=3)],
    [PanelConfig("a"), PanelConfig("a")],
])
def test_bad_layout(panels):
    with pytest.raises(ValueError):
        grid_positions(FigureConfig(2, 2), panels)


def test_shared_conflicting_limits():
    cfg = DatasetConfig.from_arrays("line")
    panels = [(PanelConfig(str(i), axes={"xlim": [0, i+1]}), [(cfg, {"x": [0, 1], "y": [0, 1]})])
              for i in range(2)]
    with pytest.raises(ValueError, match="Conflicting shared"):
        with draw_multipanel(FigureConfig(2, 1, sharex=True), panels):
            pass


def test_yaml_render_and_provenance(tmp_path):
    (tmp_path / "data.csv").write_text("x,y,group\n1,2,A\n2,3,B\n")
    figure = {"type": "multipanel", "output": "stack.png", "layout": {"nrows": 2, "ncols": 1},
              "source_defaults": {"format": "csv", "file": "data.csv", "columns": {"x": "x", "y": "y"}},
              "panels": [{"id": group, "type": "scatter", "title": group,
                          "datasets": [{"id": "same", "source": {"filters": {"group": group}}}]}
                         for group in ("A", "B")]}
    project = {"data": tmp_path, "output": tmp_path / "out", "style": {}}
    assert classify(figure, project) == "configured"
    output = render(figure, project)
    record = json.loads(output.with_name(output.name + ".json").read_text())
    assert [s["panel_id"] for s in record["sources"]] == ["A", "B"]
    assert [s["values"]["panel_id"] for s in record["extraction_metadata"]["datasets"]] == ["A", "B"]
    assert [s["source"]["filters"]["group"] for s in record["sources"]] == ["A", "B"]


def test_approved_schema_defaults_and_shared_labels(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    from thesis_tools.multipanel import panel_definitions
    (tmp_path / "data.csv").write_text("x,y,group\n1,2,A\n2,3,B\n")
    style = {"figure": {"figsize": [6, 4]}, "multipanel": {
        "figure": {"figsize": [5, 9]}, "layout": {"hspace": 0.2},
        "panel_title": {"fontsize": 13}, "panel_label": {"fontweight": "bold"},
        "legend": {"frameon": False}}}
    figure = {"type": "multipanel", "output": "stack.png",
              "layout": {"nrows": 2, "ncols": 1, "sharex": True},
              "shared_labels": {"xlabel": "Shared X", "ylabel": "Shared Y"},
              "legend": {"mode": "individual"},
              "source_defaults": {"format": "csv", "file": "data.csv",
                                  "columns": {"x": "x", "y": "y"}},
              "panel_defaults": {"type": "scatter", "axes": {"ylim": [0, 5]},
                                 "parameters": {"s": 30},
                                 "source_defaults": {"filters": {}}},
              "panels": [{"id": group, "title": group, "label": group.lower(),
                          "datasets": [{"label": group, "source": {"filters": {"group": group}}}]}
                         for group in ("A", "B")]}
    project = {"data": tmp_path, "output": tmp_path / "out", "style": style}
    assert classify(figure, project) == "configured"
    config, cosmetics, definitions = panel_definitions(figure, style)
    assert config.hspace == 0.2
    assert cosmetics["figure"]["figsize"] == [5, 9]
    assert definitions[0][1]["type"] == "scatter"
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        assert tuple(fig.get_size_inches()) == (5, 9)
        assert [ax.get_title() for ax in fig.axes] == ["A", "B"]
        assert fig.axes[0].title.get_fontsize() == 13
        assert fig.axes[0].texts[0].get_fontweight() == "bold"
        assert fig.axes[0].collections[0].get_sizes()[0] == 30
        assert all(ax.get_legend() is not None for ax in fig.axes)
        assert {t.get_text() for t in fig.texts} == {"Shared X", "Shared Y"}
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, project)
    assert output.is_file()


def test_panel_defaults_reject_unknown_keys():
    from thesis_tools.multipanel import panel_definitions
    with pytest.raises(ValueError, match="Unknown panel_defaults"):
        panel_definitions({"layout": {"nrows": 1, "ncols": 1},
                           "panel_defaults": {"typo": 1}}, {})


def test_shared_label_validation():
    with pytest.raises(ValueError, match="shared_labels"):
        grid_positions(FigureConfig(1, 1, shared_labels={"wrong": "X"}), [PanelConfig("a")])
