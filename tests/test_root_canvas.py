import numpy as np
import pytest
from thesis_tools.data import load_dataset
from thesis_tools.extraction_context import ExtractionContext
from thesis_tools.root_canvas import export_canvas


def test_canvas_cache_and_sparse_bins(tmp_path, monkeypatch):
    pytest.importorskip("uproot")
    from thesis_tools import root_canvas
    calls = []
    def load(path, canvas):
        calls.append((path, canvas))
        return {"h": {"edges": np.arange(5.) - .5,
                      "values": np.array([3., 0., 4., 0.])}}, {"root_version": "test"}
    monkeypatch.setattr(root_canvas, "load_canvas_histograms", load)
    ctx = ExtractionContext()
    source = {"file": "a.root", "canvas": "c", "object": "h"}
    ctx.begin_dataset(0, "all")
    all_bins = load_dataset(source, tmp_path, kind="scatter", context=ctx)
    ctx.begin_dataset(1, "sparse")
    sparse = load_dataset({**source, "drop_zero_bins": True}, tmp_path, kind="scatter", context=ctx)
    assert len(calls) == 1
    np.testing.assert_array_equal(all_bins["y"], [3, 0, 4, 0])
    np.testing.assert_array_equal(sparse["x"], [0, 2])
    np.testing.assert_array_equal(sparse["y"], [3, 4])
    assert ctx.snapshot()["datasets"][1]["values"]["root_bin_selection"]["selected_bins"] == 2
    with pytest.raises(ValueError, match="not found"):
        load_dataset({**source, "object": "missing"}, tmp_path, kind="scatter", context=ctx)


def test_real_canvas_roundtrip(tmp_path):
    ROOT = pytest.importorskip("ROOT")
    uproot = pytest.importorskip("uproot")
    ROOT.gROOT.SetBatch(True)
    path = tmp_path / "source.root"
    f = ROOT.TFile.Open(str(path), "RECREATE")
    c = ROOT.TCanvas("c_test", "", 300, 300)
    h = ROOT.TH1F("h", "", 4, -.5, 3.5)
    h.SetBinContent(1, 3)
    h.SetBinContent(3, 4)
    h.Draw("HIST")
    c.Write()
    h.SetBinContent(1, 99)
    h.Write()
    c.Close()
    f.Close()
    output = tmp_path / "export.root"
    info = export_canvas(path, "c_test", output)
    assert info["objects"] == ["h"]
    with uproot.open(output) as raw:
        np.testing.assert_array_equal(raw["h"].values(), [3, 0, 4, 0])
    with pytest.raises(FileExistsError):
        export_canvas(path, "c_test", output)
    data = load_dataset({"file": path.name, "canvas": "c_test", "object": "h",
                         "drop_zero_bins": True}, tmp_path, kind="scatter")
    np.testing.assert_array_equal(data["y"], [3, 4])
    standalone = load_dataset({"file": path.name, "object": "h"}, tmp_path, kind="scatter")
    assert standalone["y"][0] == 99


def test_standalone_zero_filter(tmp_path):
    uproot = pytest.importorskip("uproot")
    with uproot.recreate(tmp_path / "a.root") as f:
        f["h"] = (np.array([0., 2., 0.]), np.arange(4.))
        f["empty"] = (np.zeros(3), np.arange(4.))
    source = {"file": "a.root", "object": "h", "drop_zero_bins": True}
    data = load_dataset(source, tmp_path, kind="line")
    np.testing.assert_array_equal(data["x"], [1.5])
    with pytest.raises(ValueError, match="requires"):
        load_dataset(source, tmp_path, kind="histogram_1d")
    with pytest.raises(ValueError, match="No nonzero"):
        load_dataset({**source, "object": "empty"}, tmp_path, kind="scatter")
