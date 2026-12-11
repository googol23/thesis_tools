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


def test_constant_function_metadata():
    from thesis_tools.root_canvas import constant_function_metadata
    class Function:
        def GetFormula(self): return True
        def GetExpFormula(self): return "[p0]"
        def GetNpar(self): return 1
        def GetParName(self, i): return "p0"
        def GetXmin(self): return 12.
        def GetXmax(self): return 42.
        def GetParameter(self, i): return 779.8
    f = Function()
    assert constant_function_metadata(f) == {
        "formula": "[p0]", "supported": True, "xmin": 12., "xmax": 42.,
        "parameters": [779.8]}
    f.GetExpFormula = lambda: "[p0]*x"
    assert not constant_function_metadata(f)["supported"]


def test_canvas_constant_line(tmp_path, monkeypatch):
    pytest.importorskip("uproot")
    from thesis_tools import root_canvas
    metadata = {"formula": "[p0]", "supported": True, "xmin": 12.,
                "xmax": 42., "parameters": [779.8]}
    monkeypatch.setattr(root_canvas, "load_canvas_histograms", lambda *args: (
        {"f": {"x": np.array([12., 42.]), "y": np.array([779.8, 779.8])}},
        {"root_version": "test", "functions": {"f": metadata,
         "unsupported": {"supported": False, "formula": "x"}}}))
    source = {"file": "a.root", "canvas": "c", "object": "f"}
    ctx = ExtractionContext()
    ctx.begin_dataset(0, "reference")
    result = load_dataset(source, tmp_path, kind="line", context=ctx)
    np.testing.assert_array_equal(result["x"], [12., 42.])
    np.testing.assert_array_equal(result["y"], [779.8, 779.8])
    assert ctx.snapshot()["datasets"][0]["values"]["root_function"] == metadata
    with pytest.raises(ValueError, match="requires line"):
        load_dataset(source, tmp_path, kind="scatter", context=ctx)
    with pytest.raises(ValueError, match="Unsupported TF1"):
        load_dataset({**source, "object": "unsupported"}, tmp_path, kind="line", context=ctx)


def test_real_canvas_tf1(tmp_path):
    ROOT = pytest.importorskip("ROOT")
    pytest.importorskip("uproot")
    ROOT.gROOT.SetBatch(True)
    path = tmp_path / "function.root"
    f = ROOT.TFile.Open(str(path), "RECREATE")
    c = ROOT.TCanvas("c_function_test", "", 300, 300)
    first = ROOT.TF1("first", "[0]", 0., 40.)
    first.SetParameter(0, 779.8)
    first.Draw()
    second = ROOT.TF1("second", "[0]", 40., 100.)
    second.SetParameter(0, 1201.7)
    second.Draw("same")
    c.Write()
    c.Close()
    f.Close()
    ctx = ExtractionContext()
    for i, (name, domain, value) in enumerate([
            ("first", [0., 40.], 779.8), ("second", [40., 100.], 1201.7)]):
        ctx.begin_dataset(i, name)
        data = load_dataset({"file": path.name, "canvas": "c_function_test",
                             "object": name}, tmp_path, kind="line", context=ctx)
        np.testing.assert_array_equal(data["x"], domain)
        np.testing.assert_array_equal(data["y"], [value, value])


def test_iter_primitives_recursive():
    from thesis_tools.root_canvas import iter_primitives

    class Primitive:
        def InheritsFrom(self, name):
            return False

    class Pad:
        def __init__(self, *children):
            self.children = children

        def InheritsFrom(self, name):
            return name == "TPad"

        def GetListOfPrimitives(self):
            return self.children

    direct, frame, ht0, hb0 = [Primitive() for _ in range(4)]
    canvas = Pad(direct, Pad(frame, ht0), Pad(), Pad(Pad(hb0)))
    assert list(iter_primitives(canvas)) == [direct, frame, ht0, hb0]


def test_nested_canvas_th2_roundtrip(tmp_path):
    ROOT = pytest.importorskip("ROOT")
    uproot = pytest.importorskip("uproot")
    ROOT.gROOT.SetBatch(True)
    path = tmp_path / "nested.root"
    f = ROOT.TFile.Open(str(path), "RECREATE")
    c = ROOT.TCanvas("can2", "", 600, 400)
    c.Divide(3, 2)
    names = ["ht0", "ht1", "ht2", "hb0", "hb1", "hb2"]
    histograms = []
    for i, name in enumerate(names):
        pad = c.cd(i + 1)
        if i == 5:
            pad.Divide(1, 1)
            pad.cd(1)
        h = ROOT.TH2F(name, "", 120, -3., 3., 240, -6., 6.)
        h.SetDirectory(0)
        h.SetBinContent(2, 3, i + 1)
        h.SetBinContent(120, 240, 2 * (i + 1))
        h.SetBinContent(0, 3, 100.)  # excluded from regular bins
        h.Draw("COLZ")
        histograms.append(h)  # keep drawn objects alive until serialization
    f.cd()
    c.Write()
    c.Close()
    f.Close()

    output = tmp_path / "export.root"
    original = path.read_bytes()
    info = export_canvas(path, "can2", output)
    assert info["objects"] == names
    with uproot.open(output) as raw:
        for i, name in enumerate(names):
            values, xedges, yedges = raw[name].to_numpy(flow=False)
            expected = np.zeros((120, 240))
            expected[1, 2] = i + 1
            expected[-1, -1] = 2 * (i + 1)
            np.testing.assert_array_equal(values, expected)
            np.testing.assert_allclose(xedges, np.linspace(-3., 3., 121))
            np.testing.assert_allclose(yedges, np.linspace(-6., 6., 241))

    data = load_dataset({"file": path.name, "canvas": "can2", "object": "ht0"},
                        tmp_path, kind="histogram_2d")
    assert data["values"].shape == (120, 240)
    assert data["values"][1, 2] == 1
    assert data["values"].sum() == 3
    assert path.read_bytes() == original


def test_nested_canvas_duplicate_names(tmp_path):
    ROOT = pytest.importorskip("ROOT")
    ROOT.gROOT.SetBatch(True)
    path = tmp_path / "duplicates.root"
    f = ROOT.TFile.Open(str(path), "RECREATE")
    c = ROOT.TCanvas("c_duplicates", "", 400, 200)
    c.Divide(2, 1)
    histograms = []
    for i in range(2):
        c.cd(i + 1)
        h = ROOT.TH2F("duplicate", "", 2, 0., 2., 2, 0., 2.)
        h.SetDirectory(0)
        h.Draw("COLZ")
        histograms.append(h)
    f.cd()
    c.Write()
    c.Close()
    f.Close()

    output = tmp_path / "export.root"
    with pytest.raises(ValueError, match="Duplicate primitive name in canvas: duplicate"):
        export_canvas(path, "c_duplicates", output)
    assert not output.exists()
