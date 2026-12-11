import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.figure_sizing import autosize_figure, figure_options, figure_export_options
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
            results.append((fig.get_figheight(), ax.bbox.width / 6,
                            ax.bbox.height / fig.dpi, ax.bbox.y0 / fig.dpi,
                            fig.axes[1].bbox.width / fig.dpi))
    assert results[1][0] - results[0][0] == pytest.approx(results[0][2])
    assert results[1][1] == pytest.approx(results[0][1])
    assert results[1][3:] == pytest.approx(results[0][3:])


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
    {"margins_inches": {"bottom": -1}}, {"margins_inches": {"unknown": 1}},
    {"colorbar_width": 0},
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


def test_fixed_canvas_sensor_series(tmp_path):
    """Reproduce short, square and tall hitmaps with real text and log colorbars."""
    from PIL import Image
    style = {"rcParams": {"font.size": 12, "axes.labelsize": 12, "ytick.labelsize": 16},
             "figure": {"figsize": [6.4, 4], "autosize_from_data_aspect": True,
                        "base_width": 5, "colorbar_width": 0.15,
                        "margins_inches": {"left": 0.8, "right": 0.55,
                                           "bottom": 0.7, "top": 0.3}}}
    cfg = DatasetConfig.from_arrays("histogram_2d", style={"norm": "log", "cmap": "inferno"})
    data = {"xedges": [-3, 0, 3], "yedges": [-6, 0, 6], "values": [[0, 1], [2, 20]]}
    geometries = []
    sizes = []
    for i, span in enumerate((4.2, 6.2, 12.4)):
        axes = {"aspect": "equal", "xlim": [-3.1, 3.1], "ylim": [-span/2, span/2],
                "xlabel": "X [cm]", "ylabel": "Y [cm]"}
        with draw_figure([(cfg, data)], style=style, axes=axes) as (fig, ax):
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()
            box = fig.get_tightbbox(renderer)
            assert box.x0 >= 0 and box.y0 >= 0
            assert box.x1 <= fig.get_figwidth() and box.y1 <= fig.get_figheight()
            bar = fig.axes[1].bbox
            assert bar.y0 == pytest.approx(ax.bbox.y0)
            assert bar.height == pytest.approx(ax.bbox.height)
            geometries.append((ax.bbox.width / fig.dpi, ax.bbox.y0 / fig.dpi,
                               bar.width / fig.dpi, ax.bbox.height / fig.dpi,
                               fig.get_figheight()))
            file = tmp_path / f"sensor_{i}.png"
            fig.savefig(file, dpi=150, bbox_inches=None)
            with Image.open(file) as image:
                sizes.append(image.size)
    assert [w for w, _ in sizes] == [750] * 3
    assert sizes[0][1] < sizes[1][1] < sizes[2][1]
    for width, bottom, bar_width, data_height, figure_height in geometries:
        assert (width, bottom, bar_width) == pytest.approx(geometries[0][:3])
        assert figure_height - data_height == pytest.approx(1.0)


@pytest.mark.parametrize("with_colorbar", [False, True])
def test_exact_axes_width_sensor_series(tmp_path, with_colorbar):
    from PIL import Image
    style = {"rcParams": {"font.size": 12, "axes.labelsize": 12},
             "figure": {"figsize": [6.4, 4], "axes_width": 3.0},
             "export": {"dpi": 150}}
    if with_colorbar:
        cfg = DatasetConfig.from_arrays("histogram_2d", label="Hits",
                                         style={"norm": "log", "cmap": "inferno"})
        data = {"xedges": [-3, 0, 3], "yedges": [-6, 0, 6],
                "values": [[0, 1], [2, 20]]}
    else:
        cfg = DatasetConfig.from_arrays("line")
        data = {"x": [-3, 3], "y": [-6, 6]}
    sizes = []
    for i, span in enumerate((4.2, 6.2, 12.4)):
        axes = {"aspect": "equal", "xlim": [-3.1, 3.1], "ylim": [-span/2, span/2],
                "xlabel": "X [cm]", "ylabel": "Y [cm]"}
        with draw_figure([(cfg, data)], style=style, axes=axes) as (fig, ax):
            fig.canvas.draw()
            assert ax.bbox.width / fig.dpi == pytest.approx(3.0)
            assert ax.bbox.height / fig.dpi == pytest.approx(3.0 * span / 6.2)
            assert ax.get_xlim() == (-3.1, 3.1)
            assert ax.get_ylim() == (-span/2, span/2)
            box = fig.get_tightbbox(fig.canvas.get_renderer())
            assert box.x0 >= 0 and box.y0 >= 0
            assert box.x1 <= fig.get_figwidth() and box.y1 <= fig.get_figheight()
            path = tmp_path / f"exact_{i}.png"
            fig.savefig(path, **figure_export_options(fig, style))
            with Image.open(path) as image:
                sizes.append(image.size)
    assert len({width for width, _ in sizes}) == 1
    assert sizes[0][1] < sizes[1][1] < sizes[2][1]


def test_exact_axes_width_expands_for_decorations():
    cfg = DatasetConfig.from_arrays("line")
    style = {"figure": {"axes_width": 3, "margins_inches":
                         {"left": 0.05, "right": 0.05, "bottom": 0.05, "top": 0.05}},
             "rcParams": {"font.size": 18}}
    with draw_figure([(cfg, {"x": [0, 6], "y": [0, 4]})], style=style,
                     axes={"aspect": "equal", "xlabel": "X [cm]", "ylabel": "Y [cm]"}) as (fig, ax):
        assert ax.bbox.width / fig.dpi == pytest.approx(3)
        box = fig.get_tightbbox(fig.canvas.get_renderer())
        assert box.x0 >= 0 and box.y0 >= 0
        assert box.x1 <= fig.get_figwidth() and box.y1 <= fig.get_figheight()


@pytest.mark.parametrize("keys", [{"axes_width": 0}, {"axes_width": True},
    {"axes_width": 3, "base_width": 5}, {"axes_width": 3, "max_height": 5},
    {"axes_width": 3, "min_height": 2}])
def test_exact_axes_width_invalid(keys):
    with pytest.raises(ValueError, match="figure"):
        figure_options({"figure": keys})


def test_exact_axes_width_yaml_export(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    (tmp_path / "hitmap.txt").write_text("1.5 3 0\n1.5 9 2\n4.5 3 1\n4.5 9 4\n")
    savefig = Figure.savefig

    def inspect(fig, *args, **kwargs):
        assert fig.axes[0].bbox.width / fig.dpi == pytest.approx(3)
        assert kwargs["bbox_inches"] == "tight"
        return savefig(fig, *args, **kwargs)

    monkeypatch.setattr(Figure, "savefig", inspect)
    project = {"data": tmp_path, "output": tmp_path / "out",
               "style": {"figure": {"figsize": [6.4, 4]}, "export": {"bbox_inches": "tight"}}}
    figure = {"type": "histogram_2d", "output": "hitmap.png",
              "axes": {"aspect": "equal"},
              "style": {"figure": {"axes_width": 3}},
              "parameters": {"norm": "log", "cmap": "inferno"},
              "datasets": [{"source": {"file": "hitmap.txt", "format": "ascii"}}]}
    assert render(figure, project).is_file()


@pytest.mark.parametrize("span", [4.2, 6.2, 12.4])
def test_exact_axes_width_tight_export_preserves_geometry(tmp_path, span):
    from PIL import Image

    style = {"rcParams": {"font.size": 12, "axes.labelsize": 12},
             "figure": {"figsize": [6.4, 4], "axes_width": 3.0,
                        "margins_inches": {"left": 1.0, "right": 1.0,
                                           "bottom": 1.0, "top": 1.0}},
             "export": {"bbox_inches": "tight", "pad_inches": 0.02, "dpi": 450}}
    cfg = DatasetConfig.from_arrays("histogram_2d",
                                    style={"norm": "log", "cmap": "inferno"})
    data = {"xedges": [-3, 0, 3], "yedges": [-6, 0, 6],
            "values": [[0, 1], [2, 20]]}
    axes = {"aspect": "equal", "xlim": [-3.1, 3.1], "ylim": [-span/2, span/2],
            "xlabel": "X [cm]", "ylabel": "Y [cm]"}
    with draw_figure([(cfg, data)], style=style, axes=axes) as (fig, ax):
        bar = fig.axes[1]
        fig.canvas.draw()
        expected = (3.0, ax.bbox.height / fig.dpi, bar.bbox.width / fig.dpi,
                    ax.xaxis.label.get_fontsize())
        geometry = []

        def inspect(event):
            geometry.append((ax.bbox.width / fig.dpi, ax.bbox.height / fig.dpi,
                             bar.bbox.width / fig.dpi, ax.xaxis.label.get_fontsize()))

        fig.canvas.mpl_connect("draw_event", inspect)
        original_size = tuple(fig.get_size_inches())
        full = tmp_path / "full.png"
        cropped = tmp_path / "cropped.png"
        fallback = {"figure": style["figure"], "export": {"dpi": 450}}
        fig.savefig(full, **figure_export_options(fig, fallback))
        assert figure_export_options(fig, style) == style["export"]
        fig.savefig(cropped, **figure_export_options(fig, style))
        with Image.open(full) as full_image, Image.open(cropped) as cropped_image:
            assert cropped_image.width < full_image.width
            assert cropped_image.height < full_image.height
        assert geometry
        for measured in geometry:
            assert measured == pytest.approx(expected)
        assert tuple(fig.get_size_inches()) == pytest.approx(original_size)
        assert ax.get_xlim() == (-3.1, 3.1)
        assert ax.get_ylim() == (-span/2, span/2)


def test_exact_axes_width_respects_explicit_null_export():
    style = {"figure": {"axes_width": 3}, "export": {"bbox_inches": None}}
    fig, ax = plt.subplots()
    try:
        assert figure_export_options(fig, style) == {"bbox_inches": None}
        assert figure_export_options(fig, {"figure": style["figure"]})[
            "bbox_inches"].bounds == pytest.approx(fig.bbox_inches.bounds)
    finally:
        plt.close(fig)
