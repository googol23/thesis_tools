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


def _label_gaps_points(fig, axes):
    """Distances between shared labels and the outer panel decorations."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = [ax.get_tightbbox(renderer) for ax in axes.values()]
    labels = {text.get_text(): text.get_window_extent(renderer) for text in fig.texts}
    return ((min(box.y0 for box in boxes) - labels["Bias voltage [V]"].y1) * 72 / fig.dpi,
            (min(box.x0 for box in boxes) - labels["ENC [e]"].x1) * 72 / fig.dpi)


@pytest.mark.parametrize("height", [12, 24])
@pytest.mark.parametrize("bbox_inches", [None, "tight"])
def test_tall_stack_shared_labels_are_physically_close(tmp_path, height, bbox_inches):
    from matplotlib.layout_engine import ConstrainedLayoutEngine
    from matplotlib.ticker import MultipleLocator
    from PIL import Image
    config = FigureConfig(10, 1, sharex=True, sharey=True, hspace=0.10,
                          shared_labels={"xlabel": "Bias voltage [V]", "ylabel": "ENC [e]"})
    cfg = DatasetConfig.from_arrays("errorbar", label="n-side")
    panels = [
        (PanelConfig(str(i), axes={"xlim": [0, 300], "ylim": [0, 3500],
                                   "x_major_step": 50, "y_major_step": 500},
                     legend={"title": "M3DL1T4001124A2", "loc": "upper right"},
                     overlays=[{"type": "vline", "x": 60, "label": "Full depletion"},
                               {"type": "vline", "x": 150, "label": "Day 0 operation"}]),
         [(cfg, {"x": [20, 60, 150, 250], "y": [2500, 1000, 900, 1000], "yerr": [50]*4})])
        for i in range(10)
    ]
    style = {"figure": {"figsize": [8, height]}, "rcParams": {"font.size": 10}}
    with draw_multipanel(config, panels, style=style) as (fig, axes):
        assert isinstance(fig.get_layout_engine(), ConstrainedLayoutEngine)
        # Compare actual rendered artist extents, not a fragile pixel hash.
        # Fixed normalized figure margins caused a gap > 100 pt at 24 inches.
        for gap in _label_gaps_points(fig, axes):
            assert -1 <= gap <= 18
        assert all(not axes[str(i)].get_xticklabels() for i in range(9))
        assert axes["9"].get_xticklabels()
        for ax in axes.values():
            assert ax.get_xlim() == (0, 300)
            assert ax.get_ylim() == (0, 3500)
            assert isinstance(ax.xaxis.get_major_locator(), MultipleLocator)
            assert ax.get_legend() is not None
        assert all(axes[str(i)].bbox.y0 > axes[str(i+1)].bbox.y1 for i in range(9))
        output = tmp_path / "stack.png"
        fig.savefig(output, dpi=100, bbox_inches=bbox_inches)
        with Image.open(output) as image:
            assert image.width > 0 and image.height > 0
            if bbox_inches is None:
                assert image.size == (800, height * 100)


@pytest.mark.parametrize("key,engine", [
    ("layout", "constrained"), ("layout", "tight"), ("layout", "none"),
    ("layout_engine", "constrained"), ("layout_engine", "tight"), ("layout_engine", "none"),
])
def test_explicit_multipanel_layout_engines(key, engine):
    from matplotlib.layout_engine import ConstrainedLayoutEngine, TightLayoutEngine
    cfg = DatasetConfig.from_arrays("line")
    panels = [(PanelConfig("a"), [(cfg, {"x": [1, 2], "y": [1, 2]})])]
    with draw_multipanel(FigureConfig(1, 1), panels,
                         style={"figure": {key: engine}}) as (fig, axes):
        if engine == "none":
            assert fig.get_layout_engine() is None
        else:
            assert isinstance(fig.get_layout_engine(),
                              ConstrainedLayoutEngine if engine == "constrained" else TightLayoutEngine)
        fig.canvas.draw()


@pytest.mark.parametrize("options", [
    {"layout_engine": "unknown"}, {"layout": "none", "layout_engine": "tight"},
    {"layout": "tight", "constrained_layout": True},
])
def test_bad_layout_engine(options):
    cfg = DatasetConfig.from_arrays("line")
    panels = [(PanelConfig("a"), [(cfg, {"x": [1, 2], "y": [1, 2]})])]
    with pytest.raises(ValueError, match="layout"):
        with draw_multipanel(FigureConfig(1, 1), panels, style={"figure": options}):
            pass


def test_legacy_layout_option_is_preserved():
    from matplotlib.layout_engine import TightLayoutEngine
    cfg = DatasetConfig.from_arrays("line")
    panels = [(PanelConfig("a"), [(cfg, {"x": [1, 2], "y": [1, 2]})])]
    with draw_multipanel(FigureConfig(1, 1), panels,
                         style={"figure": {"tight_layout": True}}) as (fig, axes):
        assert isinstance(fig.get_layout_engine(), TightLayoutEngine)


def test_grid_spacing_ratios_and_outer_shared_ticks():
    cfg = DatasetConfig.from_arrays("line")
    panels = [(PanelConfig(str(i)), [(cfg, {"x": [1, 2], "y": [1, 2]})])
              for i in range(4)]
    def measure(gap):
        config = FigureConfig(2, 2, sharex="col", sharey="row", width_ratios=[2, 1],
                              height_ratios=[1, 2], hspace=gap, wspace=gap,
                              shared_labels={"xlabel": "Bias voltage [V]", "ylabel": "ENC [e]"})
        with draw_multipanel(config, panels, style={"figure": {"figsize": [9, 8]}}) as (fig, axes):
            fig.canvas.draw()
            assert not axes["0"].get_xticklabels() and not axes["1"].get_xticklabels()
            assert axes["2"].get_xticklabels() and axes["3"].get_xticklabels()
            assert not axes["1"].get_yticklabels() and not axes["3"].get_yticklabels()
            assert axes["0"].get_yticklabels() and axes["2"].get_yticklabels()
            assert axes["0"].bbox.width / axes["1"].bbox.width == pytest.approx(2)
            assert axes["2"].bbox.height / axes["0"].bbox.height == pytest.approx(2)
            for distance in _label_gaps_points(fig, axes):
                assert -1 <= distance <= 18
            return (axes["1"].bbox.x0 - axes["0"].bbox.x1,
                    axes["0"].bbox.y0 - axes["2"].bbox.y1)
    small, large = measure(0.02), measure(0.25)
    assert large[0] > small[0]
    assert large[1] > small[1]


def test_sparse_grid_preserves_outer_ticks_and_legend_slot():
    config = FigureConfig(2, 3, sharex=True, sharey=True, width_ratios=[1, 1, 1],
                          legend={"mode": "shared", "position": [1, 2]},
                          shared_labels={"xlabel": "Bias voltage [V]", "ylabel": "ENC [e]"})
    cfg = DatasetConfig.from_arrays("line", label="data")
    panels = [(PanelConfig("wide", position=(0, 0), colspan=2), [(cfg, {"x": [1, 2], "y": [1, 2]})]),
              (PanelConfig("right", position=(0, 2)), [(cfg, {"x": [1, 2], "y": [1, 2]})]),
              (PanelConfig("bottom", position=(1, 0)), [(cfg, {"x": [1, 2], "y": [1, 2]})])]
    with draw_multipanel(config, panels, style={"figure": {"figsize": [9, 6]}}) as (fig, axes):
        fig.canvas.draw()
        assert not axes["wide"].get_xticklabels()
        assert axes["right"].get_xticklabels()  # only a legend below it
        assert axes["bottom"].get_xticklabels()
        assert len(fig.axes) == 4 and fig.axes[-1].get_legend() is not None
        assert all(distance >= -1 for distance in _label_gaps_points(fig, axes))
