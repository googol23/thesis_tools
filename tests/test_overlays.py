import json
import numpy as np
import pytest
from matplotlib import pyplot as plt
from thesis_tools.overlays import draw_overlays, validate_overlays
from thesis_tools.plotting import render

OVERLAYS = [
    {"type": "line", "slope": 1, "intercept": 0, "label": "Equality"},
    {"type": "vline", "x": 100},
    {"type": "hline", "y": -100},
    {"type": "segment", "start": [2, 1], "end": [2, 3]},
]


def test_artists_limits_and_cycle():
    fig, ax = plt.subplots()
    try:
        ax.plot([1, 3], [1, 3], label="Data")
        before = (ax.get_xlim(), ax.get_ylim())
        data_lim = ax.dataLim.get_points().copy()
        artists = draw_overlays(ax, OVERLAYS)
        fig.canvas.draw()
        assert (ax.get_xlim(), ax.get_ylim()) == before
        np.testing.assert_array_equal(ax.dataLim.get_points(), data_lim)
        assert ax.get_autoscalex_on() and ax.get_autoscaley_on()
        assert artists[1].get_xdata() == [100, 100]
        assert artists[2].get_ydata() == [-100, -100]
        assert artists[3].get_xdata() == [2, 2]
        assert ax.get_legend_handles_labels()[1] == ["Data", "Equality"]
        assert ax.plot([1, 2], [1, 2])[0].get_color() == plt.rcParams["axes.prop_cycle"].by_key()["color"][1]
    finally:
        plt.close(fig)


@pytest.mark.parametrize("spec", [
    {}, [{"type": "unknown"}], [{"type": "line", "slope": float("inf")}],
    [{"type": "vline"}], [{"type": "hline", "y": True}],
    [{"type": "segment", "start": [1, 2], "end": [1, 2]}],
    [{"type": "line", "slope": 1, "style": {"transform": "bad"}}],
])
def test_bad_specs(spec):
    with pytest.raises(ValueError):
        validate_overlays(spec)


def test_log_axes():
    fig, ax = plt.subplots()
    try:
        ax.set_xscale("log")
        with pytest.raises(ValueError, match="linear axes"):
            draw_overlays(ax, [OVERLAYS[0]])
        assert len(draw_overlays(ax, [OVERLAYS[1]])) == 1
    finally:
        plt.close(fig)


def test_render_identity(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    (tmp_path / "xy.csv").write_text("x,y\n1,2\n2,3\n")
    figure = {"type": "scatter", "output": "plot.png",
              "axes": {"aspect": "equal", "xlim": [0, 4], "ylim": [0, 5]},
              "datasets": [{"label": "Data", "source": {"file": "xy.csv",
                            "columns": {"x": "x", "y": "y"}}}],
              "overlays": OVERLAYS}
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        ax = fig.axes[0]
        fig.canvas.draw()
        assert ax.get_xlim() == (0, 4)
        assert ax.get_ylim() == (0, 5)
        p = ax.transData.transform([[0, 0], [1, 1]])
        assert p[1, 0] - p[0, 0] == pytest.approx(p[1, 1] - p[0, 1])
        assert len(ax.lines) == 4
        assert [t.get_text() for t in ax.get_legend().get_texts()] == ["Data", "Equality"]
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": {}})
    record = json.loads(output.with_name(output.name + ".json").read_text())
    assert record["figure"]["overlays"] == OVERLAYS


@pytest.mark.parametrize("start,end", [([128, 500], [256, 1500]),
                                       ([256, 1500], [128, 500]),
                                       ([128, 1500], [256, 500])])
def test_box_geometry_style_and_limits(start, end):
    fig, ax = plt.subplots()
    try:
        ax.plot([1, 3], [1, 3], label="Data")
        limits = (ax.get_xlim(), ax.get_ylim())
        data_lim = ax.dataLim.get_points().copy()
        box = {"type": "box", "start": start, "end": end, "label": "Region",
               "style": {"color": "tab:red", "linestyle": ":", "linewidth": 2,
                         "alpha": .7, "zorder": 6}}
        artists = draw_overlays(ax, [box])
        assert len(artists) == 1
        artist = artists[0]
        x0, y0 = start
        x1, y1 = end
        np.testing.assert_array_equal(artist.get_xdata(), [x0, x1, x1, x0, x0])
        np.testing.assert_array_equal(artist.get_ydata(), [y0, y0, y1, y1, y0])
        assert artist.get_transform() == ax.transData
        assert artist.get_color() == "tab:red"
        assert artist.get_linestyle() == ":"
        assert artist.get_linewidth() == 2
        assert artist.get_alpha() == .7
        assert artist.get_zorder() == 6
        assert artist.get_clip_on()
        fig.canvas.draw()
        assert (ax.get_xlim(), ax.get_ylim()) == limits
        np.testing.assert_array_equal(ax.dataLim.get_points(), data_lim)
        assert ax.get_autoscalex_on() and ax.get_autoscaley_on()
        assert ax.get_legend_handles_labels()[1] == ["Data", "Region"]
        assert ax.plot([1, 2], [1, 2])[0].get_color() == plt.rcParams["axes.prop_cycle"].by_key()["color"][1]
    finally:
        plt.close(fig)


@pytest.mark.parametrize("start,end", [([1, 2], [1, 3]), ([1, 2], [3, 2]),
                                       ([1, 2], [1, 2]), ([1, 2], [3, float("nan")]),
                                       ([True, 2], [3, 4]), ([1], [3, 4])])
def test_invalid_box(start, end):
    with pytest.raises(ValueError):
        validate_overlays([{"type": "box", "start": start, "end": end}])


def test_box_log_and_explicit_limits():
    fig, ax = plt.subplots()
    try:
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(1, 100)
        ax.set_ylim(1, 1000)
        box = {"type": "box", "start": [2, 3], "end": [20, 300]}
        artist, = draw_overlays(ax, [box])
        assert artist.get_transform() == ax.transData
        fig.canvas.draw()
        assert ax.get_xlim() == (1, 100)
        assert ax.get_ylim() == (1, 1000)
        assert not ax.get_autoscalex_on() and not ax.get_autoscaley_on()
        assert ax.get_legend_handles_labels()[1] == []
        for start in ([0, 3], [2, -1]):
            with pytest.raises(ValueError, match="positive"):
                draw_overlays(ax, [{**box, "start": start}])
    finally:
        plt.close(fig)


def test_box_render_provenance(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    (tmp_path / "xy.csv").write_text("x,y\n1,2\n2,3\n")
    box = {"type": "box", "start": [0.5, 1.5], "end": [2.5, 3.5],
           "label": "Selected region"}
    figure = {"type": "scatter", "output": "box.png",
              "datasets": [{"label": "Data", "source": {"file": "xy.csv",
                            "columns": {"x": "x", "y": "y"}}}],
              "overlays": [box]}
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        ax = fig.axes[0]
        assert len(ax.lines) == 1
        assert [t.get_text() for t in ax.get_legend().get_texts()] == ["Data", "Selected region"]
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": {}})
    record = json.loads(output.with_name(output.name + ".json").read_text())
    assert record["figure"]["overlays"] == [box]
