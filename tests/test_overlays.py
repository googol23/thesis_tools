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


@pytest.mark.parametrize("rotation", [0, 30, 90, -45, 180])
def test_text_overlay_rotates_about_visual_center(rotation):
    fig, ax = plt.subplots(figsize=(7, 3))
    try:
        ax.set_xlim(0, 300)
        ax.set_ylim(0, 3500)
        artist, = draw_overlays(ax, [{"type": "text", "x": 150, "y": 2400,
                                      "text": "Day 0\noperation",
                                      "rotation": rotation}])
        assert artist.get_position() == (150, 2400)
        assert artist.get_horizontalalignment() == "center"
        assert artist.get_verticalalignment() == "center"
        assert artist.get_rotation() == pytest.approx(rotation % 360)
        assert artist.get_rotation_mode() == "anchor"
        assert artist.get_transform() == ax.transData
        assert artist.get_clip_on()
        fig.canvas.draw()
        box = artist.get_window_extent(fig.canvas.get_renderer())
        np.testing.assert_allclose([(box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2],
                                   ax.transData.transform((150, 2400)), atol=0.1)
    finally:
        plt.close(fig)


def test_text_defaults_and_alignment_override():
    fig, ax = plt.subplots()
    try:
        default, custom = draw_overlays(ax, [
            {"type": "text", "text": "Default", "x": 0.3, "y": 0.4},
            {"type": "text", "text": "Custom", "x": 0.5, "y": 0.6,
             "rotation": 45, "style": {"ha": "left", "va": "bottom",
             "fontsize": 13, "fontweight": "bold", "color": "tab:red",
             "alpha": 0.7, "zorder": 7,
             "bbox": {"facecolor": "white", "edgecolor": "black", "boxstyle": "round,pad=0.2"}}},
        ])
        assert default.get_rotation() == 0
        assert default.get_color() == "black"
        assert custom.get_ha() == "left" and custom.get_va() == "bottom"
        assert custom.get_fontsize() == 13
        assert custom.get_fontweight() == "bold"
        assert custom.get_color() == "tab:red"
        assert custom.get_alpha() == 0.7 and custom.get_zorder() == 7
        assert custom.get_bbox_patch() is not None
        fig.canvas.draw()
    finally:
        plt.close(fig)


@pytest.mark.parametrize("fields", [
    {"text": None}, {"text": 1}, {"text": " "},
    {"x": None}, {"y": float("inf")}, {"x": True},
    {"rotation": "vertical"}, {"rotation": True}, {"rotation": float("nan")},
    {"style": {"linewidth": 2}}, {"style": {"transform": "bad"}},
    {"style": {"rotation": 45}}, {"style": {"ha": "wrong"}},
    {"style": {"ha": "left", "horizontalalignment": "right"}},
    {"style": {"bbox": "bad"}}, {"label": "Not a legend entry"},
])
def test_invalid_text_overlay(fields):
    spec = {"type": "text", "text": "Annotation", "x": 1, "y": 2, **fields}
    with pytest.raises(ValueError):
        validate_overlays([spec])


def test_text_overlay_preserves_limits_cycle_and_legend():
    fig, ax = plt.subplots()
    try:
        ax.plot([1, 3], [1, 3], label="Data")
        limits = (ax.get_xlim(), ax.get_ylim())
        data_lim = ax.dataLim.get_points().copy()
        artist, = draw_overlays(ax, [{"type": "text", "text": "Outside", "x": 1000, "y": -1000}])
        fig.canvas.draw()
        assert artist.get_clip_on()
        assert (ax.get_xlim(), ax.get_ylim()) == limits
        np.testing.assert_array_equal(ax.dataLim.get_points(), data_lim)
        assert ax.get_autoscalex_on() and ax.get_autoscaley_on()
        assert ax.get_legend_handles_labels()[1] == ["Data"]
        assert ax.plot([1, 2], [1, 2])[0].get_color() == plt.rcParams["axes.prop_cycle"].by_key()["color"][1]
    finally:
        plt.close(fig)


def test_text_overlay_log_axes():
    fig, ax = plt.subplots()
    try:
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(1, 100)
        ax.set_ylim(1, 1000)
        spec = {"type": "text", "text": "Log coordinates", "x": 10, "y": 100}
        artist, = draw_overlays(ax, [spec])
        assert artist.get_position() == (10, 100)
        assert artist.get_transform() == ax.transData
        fig.canvas.draw()
        assert (ax.get_xlim(), ax.get_ylim()) == ((1, 100), (1, 1000))
        assert not ax.get_autoscalex_on() and not ax.get_autoscaley_on()
        for change in ({"x": 0}, {"y": -1}):
            with pytest.raises(ValueError, match="positive"):
                draw_overlays(ax, [{**spec, **change}])
        assert len(ax.texts) == 1
    finally:
        plt.close(fig)


@pytest.mark.parametrize("multipanel", [False, True])
def test_text_overlay_render_and_provenance(tmp_path, monkeypatch, multipanel):
    from matplotlib.figure import Figure
    (tmp_path / "xy.csv").write_text("x,y\n1,2\n2,3\n")
    spec = {"type": "text", "text": "Full depletion", "x": 1.5, "y": 2.5,
            "rotation": 90, "style": {"fontsize": 11}}
    panel = {"type": "line", "datasets": [{"label": "Data", "source": {
        "format": "csv", "file": "xy.csv", "columns": {"x": "x", "y": "y"}}}]}
    figure = {"type": "multipanel", "layout": {"nrows": 2, "ncols": 1, "sharex": True},
              "panel_defaults": {"overlays": [spec]},
              "panels": [{"id": str(i), **panel} for i in range(2)]} if multipanel else {
                  **panel, "overlays": [spec]}
    figure["output"] = "text.png"
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        fig.canvas.draw()
        for ax in fig.axes:
            assert len(ax.texts) == 1
            assert ax.texts[0].get_text() == "Full depletion"
            assert ax.texts[0].get_rotation() == 90
            assert [t.get_text() for t in ax.get_legend().get_texts()] == ["Data"]
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, {"data": tmp_path, "output": tmp_path / "out", "style": {}})
    record = json.loads(output.with_name(output.name + ".json").read_text())
    config = record["figure"]["panel_defaults"] if multipanel else record["figure"]
    assert config["overlays"] == [spec]


def _text_spec(size=None):
    spec = {"type": "text", "text": "Reference", "x": 1.5, "y": 2.5}
    if size is not None:
        spec["style"] = {"fontsize": size}
    return spec


def test_text_overlay_absolute_default_and_override():
    import matplotlib
    style = {"overlay_styles": {"text": {"fontsize": 13}}}
    with matplotlib.rc_context({"font.size": 24}):
        fig, ax = plt.subplots()
        try:
            assert draw_overlays(ax, [_text_spec()])[0].get_fontsize() == 12
            artists = draw_overlays(ax, [_text_spec(), _text_spec(9)], style=style)
            assert [a.get_fontsize() for a in artists] == [13, 9]
            assert style == {"overlay_styles": {"text": {"fontsize": 13}}}
        finally:
            plt.close(fig)


@pytest.mark.parametrize("value", [0, -1, True, float("nan"), float("inf"), "large", None])
def test_bad_default_text_size(value):
    with pytest.raises(ValueError, match="fontsize"):
        validate_overlays([_text_spec()], style={"overlay_styles": {"text": {"fontsize": value}}})


@pytest.mark.parametrize("mode", ["line", "multipanel", "python"])
def test_text_overlay_yaml_default_precedence(tmp_path, monkeypatch, mode):
    from matplotlib.figure import Figure
    (tmp_path / "xy.csv").write_text("x,y\n1,2\n2,3\n")
    project = {"data": tmp_path, "output": tmp_path / "out",
               "style": {"rcParams": {"font.size": 22},
                         "overlay_styles": {"text": {"fontsize": 14}}}}
    ds = {"label": "Data", "source": {"file": "xy.csv",
          "format": "csv", "columns": {"x": "x", "y": "y"}}}
    figure = {"type": mode, "output": "text.png", "overlays": [_text_spec(), _text_spec(8)]}
    if mode == "line":
        figure["datasets"] = [ds]
        expected = [[14, 8]]
    elif mode == "multipanel":
        figure.update(layout={"nrows": 2, "ncols": 1},
                      panel_defaults={"type": "line", "datasets": [ds]},
                      panels=[{"id": "a"}, {"id": "b", "style": {
                          "overlay_styles": {"text": {"fontsize": 16}}}}])
        project["style"]["multipanel"] = {"overlay_styles": {"text": {"fontsize": 15}}}
        expected = [[15, 8], [16, 8]]
    else:
        scripts = tmp_path / "generators"
        scripts.mkdir()
        (scripts / "plot.py").write_text("def generate(fig, ax, *, inputs, parameters, style):\n    ax.plot([1, 2], [2, 3])\n")
        project.update(generators=scripts, trust_generators=True)
        project["style"]["generators"] = {"test": {"overlay_styles": {"text": {"fontsize": 17}}}}
        figure["generator"] = {"script": "plot.py", "style_profile": "test"}
        expected = [[17, 8]]
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        assert [[a.get_fontsize() for a in ax.texts] for ax in fig.axes] == expected
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    render(figure, project)
    figure["style"] = {"overlay_styles": {"text": {"fontsize": 11}}}
    expected = [[11, 8], [16, 8]] if mode == "multipanel" else [[11, 8]]
    render(figure, project, overwrite=True)


def test_text_overlay_direct_plot_apis():
    from thesis_tools.plot_api import draw_figure
    from thesis_tools.multipanel import draw_multipanel, FigureConfig, PanelConfig
    from thesis_tools.dataset_config import DatasetConfig
    style = {"overlay_styles": {"text": {"fontsize": 14}}}
    data = [(DatasetConfig.from_arrays("line"), {"x": [1, 2], "y": [2, 3]})]
    with draw_figure(data, style=style, overlays=[_text_spec()]) as (_, ax):
        assert ax.texts[0].get_fontsize() == 14
    panel = PanelConfig("a", overlays=[_text_spec()])
    with draw_multipanel(FigureConfig(1, 1), [(panel, data)], style=style) as (_, axes):
        assert axes["a"].texts[0].get_fontsize() == 14


def test_mixed_reference_and_text_overlays_inherit_global_size():
    fig, ax = plt.subplots()
    try:
        artists = draw_overlays(ax, [
            {"type": "vline", "x": 1, "style": {"color": "black"}},
            _text_spec(),
            {"type": "hline", "y": 2},
            _text_spec(9),
            _text_spec(),
        ], style={"image_annotations": {"dpi": 100},
                  "overlay_styles": {"text": {"fontsize": 14}}})
        assert [artists[i].get_fontsize() for i in (1, 3, 4)] == [14, 9, 14]
    finally:
        plt.close(fig)
