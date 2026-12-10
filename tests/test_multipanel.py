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
