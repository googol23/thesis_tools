import numpy as np
import pytest
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from thesis_tools.axes import configure_axes
from thesis_tools.plotting import render


def test_channel_ticks():
    fig, ax = plt.subplots()
    try:
        configure_axes(ax, {"xlim": [0, 1024], "x_major_step": 128,
                            "ylim": [0, 300], "y_major_step": 100})
        np.testing.assert_array_equal([x for x in ax.get_xticks() if 0 <= x <= 1024],
                                      np.arange(0, 1025, 128))
        np.testing.assert_array_equal([y for y in ax.get_yticks() if 0 <= y <= 300],
                                      [0, 100, 200, 300])
        assert ax.get_xlim() == (0, 1024)
        assert ax.get_ylim() == (0, 300)
    finally:
        plt.close(fig)


@pytest.mark.parametrize("settings", [{"x_major_step": 0}, {"x_major_step": -1},
    {"x_major_step": True}, {"x_major_step": float("inf")},
    {"x_major_step": "128"}, {"x_major_step": 128, "xscale": "log"},
    {"x_major_step": 128, "xticks": [0, 128]}])
def test_invalid_tick_settings(settings):
    fig, ax = plt.subplots()
    try:
        with pytest.raises(ValueError, match="x_major_step"):
            configure_axes(ax, settings)
    finally:
        plt.close(fig)


def test_render_channel_ticks(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    from matplotlib.ticker import MultipleLocator
    (tmp_path / "channels.csv").write_text("channel,gain\n0,2400\n1023,2500\n")
    savefig = Figure.savefig
    def inspect(fig, *args, **kwargs):
        ax = fig.axes[0]
        assert isinstance(ax.xaxis.get_major_locator(), MultipleLocator)
        assert ax.get_xlim() == (0, 1024)
        np.testing.assert_array_equal([x for x in ax.get_xticks() if 0 <= x <= 1024],
                                      np.arange(0, 1025, 128))
        return savefig(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    project = {"data": tmp_path, "output": tmp_path / "out", "style": {}}
    figure = {"type": "scatter", "output": "channels.png",
              "axes": {"xlim": [0, 1024], "x_major_step": 128},
              "datasets": [{"source": {"file": "channels.csv",
                                       "columns": {"x": "channel", "y": "gain"}}}]}
    assert render(figure, project).is_file()
