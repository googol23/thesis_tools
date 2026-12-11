import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.figure_sizing import autosize_figure, figure_options
from thesis_tools.plot_api import draw_figure
from thesis_tools.plotting import render


STYLE = {"figure": {"figsize": [4, 3], "autosize_from_data_aspect": True}}


@pytest.mark.parametrize("aspect", ["equal", 2])
def test_sensor_geometry_and_colorbar(aspect):
    results = []
    factor = 1 if aspect == "equal" else aspect
    cfg = DatasetConfig.from_arrays("histogram_2d", label="Hits",
                                    style={"norm": "log", "cmap": "inferno"})
    for yspan in (6, 12):
        data = {"xedges": [0, 3, 6], "yedges": [0, yspan / 2, yspan],
                "values": [[0, 1], [2, 4]]}
        with draw_figure([(cfg, data)], style=STYLE, axes={"aspect": aspect}) as (fig, ax):
            fig.canvas.draw()
            assert len(fig.axes) == 2
            assert ax.bbox.height / yspan == pytest.approx(factor * ax.bbox.width / 6)
            assert ax.get_position().bounds == pytest.approx(ax.get_position(original=True).bounds)
            assert ax.get_xlim() == (0, 6)
            assert ax.get_ylim() == (0, yspan)
            assert fig.get_figwidth() == 4
            results.append((fig.get_figheight(), ax.bbox.width / 6))
    assert results[1][0] == pytest.approx(2 * results[0][0])
    assert results[1][1] == pytest.approx(results[0][1])


def test_explicit_reversed_limits():
    cfg = DatasetConfig.from_arrays("line")
    data = {"x": [0, 10], "y": [0, 20]}
    axes = {"aspect": "equal", "xlim": [6, 0], "ylim": [-1, 2]}
    with draw_figure([(cfg, data)], style=STYLE, axes=axes) as (fig, ax):
        fig.canvas.draw()
        assert ax.get_xlim() == (6, 0)
        assert ax.get_ylim() == (-1, 2)
        assert ax.bbox.height / ax.bbox.width == pytest.approx(0.5)
        assert ax.get_position().bounds == pytest.approx(ax.get_position(original=True).bounds)


@pytest.mark.parametrize("height,limit", [(1, {"max_height": 1}), (12, {"min_height": 12})])
def test_height_bounds(height, limit):
    fig, ax = plt.subplots(figsize=(4, 3))
    try:
        ax.set(xlim=(0, 6), ylim=(0, 12), aspect="equal", adjustable="box")
        style = {"figure": {"autosize_from_data_aspect": True, "base_width": 5, **limit}}
        autosize_figure(fig, ax, style)
        fig.canvas.draw()
        assert tuple(fig.get_size_inches()) == pytest.approx((5, height))
        assert ax.bbox.height / 12 == pytest.approx(ax.bbox.width / 6)
    finally:
        plt.close(fig)


@pytest.mark.parametrize("keys", [
    {"base_width": 0}, {"min_height": 3, "max_height": 1},
    {"autosize_from_data_aspect": "true"}, {"max_height": float("inf")},
    {"base_width": True}, {"min_height": -1},
])
def test_invalid_sizing_options(keys):
    with pytest.raises(ValueError, match="figure"):
        figure_options({"figure": {"autosize_from_data_aspect": True, **keys}})


@pytest.mark.parametrize("settings,layout,message", [
    ({}, None, "fixed axes.aspect"),
    ({"aspect": "equal", "xscale": "log"}, None, "linear"),
    ({"aspect": "equal", "adjustable": "datalim"}, None, "fixed axes.aspect"),
    ({"aspect": "equal"}, "constrained", "fixed subplot layout"),
])
def test_incompatible_axes_or_layout(settings, layout, message):
    fig, ax = plt.subplots(layout=layout)
    try:
        ax.set(**settings)
        with pytest.raises(ValueError, match=message):
            autosize_figure(fig, ax, STYLE)
    finally:
        plt.close(fig)


def test_disabled_and_unsupported_modes():
    style = {"figure": {"figsize": [4, 3], "autosize_from_data_aspect": False,
                        "base_width": 8}}
    assert figure_options(style) == ({"figsize": [4, 3]}, None)
    cfg = DatasetConfig.from_arrays("line")
    with draw_figure([(cfg, {"x": [0, 1], "y": [0, 2]})], style=style) as (fig, ax):
        assert tuple(fig.get_size_inches()) == (4, 3)
    with pytest.raises(ValueError, match="single-panel"):
        figure_options(STYLE, allow_autosize=False)


def test_yaml_render_autosize(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    (tmp_path / "hitmap.txt").write_text("1.5 3 0\n1.5 9 2\n4.5 3 1\n4.5 9 4\n")
    savefig = Figure.savefig

    def inspect(fig, *args, **kwargs):
        fig.canvas.draw()
        ax = fig.axes[0]
        assert ax.get_xlim() == (0, 6)
        assert ax.get_ylim() == (0, 12)
        assert fig.get_figwidth() == 4
        assert ax.bbox.height / 12 == pytest.approx(ax.bbox.width / 6)
        assert ax.get_position().bounds == pytest.approx(ax.get_position(original=True).bounds)
        assert len(fig.axes) == 2
        return savefig(fig, *args, **kwargs)

    monkeypatch.setattr(Figure, "savefig", inspect)
    project = {"data": tmp_path, "output": tmp_path / "out",
               "style": {"figure": {"figsize": [4, 3]}}}
    figure = {"type": "histogram_2d", "output": "hitmap.png",
              "axes": {"aspect": "equal"},
              "style": {"figure": {"autosize_from_data_aspect": True}},
              "parameters": {"norm": "log", "cmap": "inferno"},
              "datasets": [{"source": {"file": "hitmap.txt", "format": "ascii"}}]}
    assert render(figure, project).is_file()
