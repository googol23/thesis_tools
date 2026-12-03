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
