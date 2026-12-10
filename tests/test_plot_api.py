import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.plot_api import draw_figure, prepare_datasets


STYLE = {"rcParams": {"font.size": 17},
         "figure": {"figsize": [5, 3]},
         "plot_types": {"line": {"linewidth": 2}},
         "palette": {"semantic": {"n": "red"}, "cycle": ["green", "blue"]}}


def test_direct_composition_style_and_isolation(tmp_path):
    original = matplotlib.rcParams["font.size"]
    a = DatasetConfig.from_arrays("line", id="a", label="A", global_style=STYLE, color_role="n")
    b = DatasetConfig.from_arrays("line", id="b", label="B", global_style=STYLE)
    data = {"x": [1, 2], "y": [2, 4]}
    with draw_figure([(a, data), (b, data)], style=STYLE, axes={"xlabel": "X"}) as (fig, ax):
        assert matplotlib.rcParams["font.size"] == 17
        assert list(fig.get_size_inches()) == [5, 3]
        assert [line.get_color() for line in ax.lines] == ["red", "green"]
        assert ax.lines[0].get_linewidth() == 2
        assert ax.get_xlabel() == "X"
        assert ax.get_legend() is not None
        fig.savefig(tmp_path / "figure.png")
        number = fig.number
    assert not plt.fignum_exists(number)
    assert matplotlib.rcParams["font.size"] == original
    assert a.options == {"linewidth": 2, "label": "A"}


@pytest.mark.parametrize("kind,data,options", [
    ("line", {"x": [1, 2], "y": [2, 3]}, {}),
    ("scatter", {"x": [1, 2], "y": [2, 3]}, {"s": 10}),
    ("errorbar", {"x": [1, 2], "y": [2, 3], "yerr": [.1, .2]}, {"fmt": "o"}),
    ("histogram_1d", {"x": [1, 2, 3]}, {"bins": 3}),
    ("histogram_1d", {"edges": [0, 1, 2], "values": [2, 3]}, {"histtype": "step"}),
    ("histogram_2d", {"x": [1, 2], "y": [2, 3]}, {"bins": 2}),
    ("histogram_2d", {"xedges": [0, 1, 2], "yedges": [0, 1], "values": [[2], [3]]}, {}),
    ("heatmap", {"values": [[1, 2], [3, 4]]}, {}),
])
def test_each_plot_type(kind, data, options):
    cfg = DatasetConfig.from_arrays(kind, parameters=options)
    with draw_figure([(cfg, data)]) as (fig, ax):
        assert ax.has_data()
        assert len(fig.axes) == (2 if kind in ("histogram_2d", "heatmap") else 1)


def test_shared_bins_and_labels():
    a = DatasetConfig.from_arrays("histogram_1d", id="a", statistics=True, parameters={"bins": 3})
    b = DatasetConfig.from_arrays("histogram_1d", id="b", statistics=True, parameters={"bins": 3})
    pairs = [(a, {"x": [1, 2, 3]}), (b, {"x": [4, 5, 6]})]
    loaded = prepare_datasets(pairs, {}, shared_histogram_bins=True)
    np.testing.assert_array_equal(loaded[0][0].options["bins"], loaded[1][0].options["bins"])
    assert a.options["bins"] == 3
    with draw_figure(pairs, shared_histogram_bins=True) as (_, ax):
        assert "N=3" in ax.get_legend_handles_labels()[1][0]


def test_mapping_and_array_config_equivalence():
    a = DatasetConfig.from_arrays("line", id="a", label="A", global_style=STYLE,
                                  parameters={"linewidth": 3}, style={"marker": "o"}, color_role="n")
    b = DatasetConfig.from_mapping({"id": "a", "label": "A", "source": {},
                                    "style": {"marker": "o", "color_role": "n"}},
                                   {"type": "line", "parameters": {"linewidth": 3}}, STYLE)
    assert a == b


def test_invalid_arrays():
    cfg = DatasetConfig.from_arrays("line")
    with pytest.raises(ValueError, match="same shape"):
        with draw_figure([(cfg, {"x": [1, 2], "y": [1]})]):
            pass
