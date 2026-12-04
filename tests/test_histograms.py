import numpy as np
import pytest
from thesis_tools.data import load_dataset
from thesis_tools.plotting import render
from thesis_tools.validation import validate_dataset
from thesis_tools.histograms import centers_to_edges, draw_histogram_2d


@pytest.mark.parametrize("kind, rows, expected", [
    ("histogram_1d", "1 5\n0 2\n2 9\n", [2, 5, 9]),
    ("histogram_2d", "1 2 7\n0 0 1\n1 0 3\n0 2 5\n", [[1, 5], [3, 7]]),
])
def test_ascii_histogram(tmp_path, kind, rows, expected):
    (tmp_path / "bins.txt").write_text(rows)
    source = {"format": "ascii", "file": "bins.txt"}
    data = validate_dataset(kind, load_dataset(source, tmp_path, kind=kind))
    np.testing.assert_array_equal(data["values"], expected)
    project = {"data": tmp_path, "output": tmp_path / "generated", "style": {}}
    figure = {"type": kind, "output": "plot.pdf", "datasets": [
        {"source": source, "label": "Counts", "axes": {"xlabel": "X", "ylabel": "Y"}}
    ]}
    assert render(figure, project).is_file()


def test_nonuniform_centers():
    with pytest.raises(ValueError, match="explicit edges"):
        centers_to_edges([1, 2, 4])
    np.testing.assert_array_equal(centers_to_edges([1, 3], [0, 2, 4]), [0, 2, 4])


def test_incomplete_grid(tmp_path):
    (tmp_path / "bins.txt").write_text("0 0 1\n1 0 2\n1 1 3\n")
    with pytest.raises(ValueError, match="complete grid"):
        load_dataset({"format": "ascii", "file": "bins.txt"}, tmp_path, kind="histogram_2d")


def test_root_objects(tmp_path):
    uproot = pytest.importorskip("uproot")
    xedges = np.array([0., 1., 4.])
    yedges = np.array([0., 2., 3., 6.])
    values = np.arange(6, dtype=float).reshape(2, 3)
    with uproot.recreate(tmp_path / "hist.root") as f:
        f["QA/h1"] = (np.array([2., 7.]), xedges)
        f["QA/h2"] = (values, xedges, yedges)
        f.mktree("tree", {"x": "float64"})
    for key, kind in [("QA/h1", "histogram_1d"), ("QA/h2", "histogram_2d")]:
        source = {"file": "hist.root", "object": key}
        data = validate_dataset(kind, load_dataset(source, tmp_path, kind=kind))
        np.testing.assert_array_equal(data["values"], values if key.endswith("h2") else [2, 7])
        np.testing.assert_array_equal(data.get("edges", data.get("xedges")), xedges)
        if key.endswith("h2"):
            np.testing.assert_array_equal(data["yedges"], yedges)
        project = {"data": tmp_path, "output": tmp_path / "generated", "style": {}}
        assert render({"type": kind, "output": kind + ".pdf", "datasets": [{"source": source}]}, project).is_file()
    with pytest.raises(ValueError, match="Expected ROOT TH1 or TH2"):
        load_dataset({"file": "hist.root", "object": "tree"}, tmp_path)
    with pytest.raises(ValueError, match="dimensionality"):
        validate_dataset("histogram_1d", load_dataset({"file": "hist.root", "object": "QA/h2"}, tmp_path))


def test_mesh_orientation():
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots()
    try:
        values = np.arange(6).reshape(2, 3)
        mesh = draw_histogram_2d(ax, {"xedges": [0, 1, 2], "yedges": [0, 1, 2, 3], "values": values}, {})
        np.testing.assert_array_equal(np.asarray(mesh.get_array()).reshape(3, 2), values.T)
    finally:
        plt.close(fig)


def test_root_statistics_legend(tmp_path, monkeypatch):
    uproot = pytest.importorskip("uproot")
    from matplotlib.figure import Figure
    from uproot.writing.identify import to_TH1x, to_TAxis
    # Deliberately use moments that differ from the bin-center estimate.
    with uproot.recreate(tmp_path / "stats.root") as f:
        f["h"] = to_TH1x("h", "", np.array([0., 2., 2., 0.]),
                         4., 4., 4., 5., 8.5, None,
                         to_TAxis("xaxis", "", 2, 0., 2.))
    source = {"format": "root", "file": "stats.root", "object": "h"}
    data = validate_dataset("histogram_1d", load_dataset(source, tmp_path))
    assert data["root_mean"] == pytest.approx(1.25)
    assert data["root_sigma"] == pytest.approx(0.75)
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        assert fig.axes[0].get_legend().get_texts()[0].get_text() == "ADC: μ=1.25, σ=0.75"
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    project = {"data": tmp_path, "output": tmp_path / "out", "style": {}}
    figure = {"type": "histogram_1d", "output": "stats.pdf", "statistics": True,
              "datasets": [{"label": "ADC", "source": source}]}
    assert render(figure, project).is_file()


def test_custom_histogram_labels(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    import json
    np.save(tmp_path / "samples.npy", np.array([1., 3., 5.]))
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        labels = [t.get_text() for t in fig.axes[0].get_legend().get_texts()]
        assert labels == ["n-side: μ = 3.0 e, σ = 2.00 e", "p-side\\n3 entries"]
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    project = {"data": tmp_path, "output": tmp_path / "out", "style": {}}
    source = {"file": "samples.npy"}
    figure = {"type": "histogram_1d", "output": "custom.pdf", "statistics": True,
              "label_template": "{label}: μ = {mean:.1f} e, σ = {sigma:.2f} e",
              "datasets": [{"label": "n-side", "source": source},
                           {"label": "p-side", "source": source,
                            "label_template": "{label}\\n{entries:.0f} entries"}]}
    output = render(figure, project)
    record = json.loads(output.with_name(output.name + ".json").read_text())
    assert record["extraction_metadata"]["datasets"][0]["values"]["mean"] == 3.
    assert record["extraction_metadata"]["datasets"][0]["values"]["resolved_label"] == "n-side: μ = 3.0 e, σ = 2.00 e"


def test_custom_root_statistics_template():
    from thesis_tools.dataset_config import DatasetConfig
    from thesis_tools.plot_methods import resolve_histogram_label
    figure = {"type": "histogram_1d", "statistics": True,
              "label_template": "{label}: μ={mean:.0f} e, σ={sigma:.1f} e"}
    config = DatasetConfig.from_mapping({"source": {"file": "a.root"}, "label": "ADC"}, figure, {})
    data = {"edges": np.array([0., 1.]), "values": np.array([2.]),
            "root_mean": 4201.4, "root_sigma": 320.25, "root_entries": 2.}
    resolved, stats = resolve_histogram_label(config, data, {})
    assert resolved.label == "ADC: μ=4201 e, σ=320.2 e"
    assert resolved.artist_options()["label"] == resolved.label
    assert stats["entries"] == 2.


@pytest.mark.parametrize("kind", ["scatter", "line"])
def test_root_th1_xy(tmp_path, kind, monkeypatch):
    uproot = pytest.importorskip("uproot")
    from matplotlib.figure import Figure
    edges = np.array([-0.5, 0.5, 1.5, 3.5])
    values = np.array([2400., 0., 2500.])
    with uproot.recreate(tmp_path / "gain.root") as f:
        f["gain"] = (values, edges)
    source = {"format": "root", "file": "gain.root", "object": "gain"}
    data = validate_dataset(kind, load_dataset(source, tmp_path, kind=kind))
    np.testing.assert_array_equal(data["x"], [0., 1., 2.5])
    np.testing.assert_array_equal(data["y"], values)
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        ax = fig.axes[0]
        if kind == "scatter":
            artist = ax.collections[0]
            np.testing.assert_array_equal(artist.get_offsets(), np.column_stack((data["x"], values)))
            assert len(artist.get_facecolors()) == 0
        else:
            np.testing.assert_array_equal(ax.lines[0].get_xdata(), data["x"])
            np.testing.assert_array_equal(ax.lines[0].get_ydata(), values)
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    project = {"data": tmp_path, "output": tmp_path / "out", "style": {}}
    style = {"marker": "s", "facecolors": "none", "edgecolors": "tab:red",
             "linewidths": 1., "s": 18} if kind == "scatter" else {}
    figure = {"type": kind, "output": "gain.png",
              "datasets": [{"source": source, "label": "Gain", "style": style}]}
    assert render(figure, project).is_file()
