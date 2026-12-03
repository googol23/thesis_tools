import json
from pathlib import Path
import numpy as np
import pytest
from thesis_tools.data import load_dataset
from thesis_tools.plotting import render
from thesis_tools.registry import classify

EXAMPLES = Path(__file__).resolve().parents[1] / "examples/extractors"


def test_iv_extract_and_scatter(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    project = {"data": tmp_path, "extractors": EXAMPLES, "output": tmp_path / "out",
               "style": {"plot_types": {"scatter": {"s": 25, "alpha": .7}}},
               "trust_extractors": True}
    datasets = []
    for i in range(4):
        name = f"iv{i}.txt"
        (tmp_path / name).write_text("V/D:I:T:RH:Ic:I2:I2c\n1 0 20 30 6e-8 0 -2e-8\n2 0 20 30 4e-7 0 -6e-7\n")
        source = {"format": "python", "script": "iv_leakage.py", "file": name}
        data = load_dataset(source, tmp_path, kind="scatter", project=project)
        np.testing.assert_array_equal(data["x"], [1, 2])
        np.testing.assert_allclose(data["y"], [4e-8, 5e-7], atol=0)
        datasets.append({"id": str(i), "label": name, "source": source})
    datasets[-1]["style"] = {"s": 40}
    figure = {"type": "scatter", "output": "iv.pdf", "datasets": datasets}
    assert classify(figure, project) == "configured"
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        assert len(fig.axes[0].collections) == 4
        assert [c.get_sizes()[0] for c in fig.axes[0].collections] == [25, 25, 25, 40]
        assert all(c.get_alpha() == .7 for c in fig.axes[0].collections)
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, project)
    record = json.loads(output.with_name("iv.pdf.json").read_text())
    assert sum(s.get("role") == "extractor" for s in record["sources"]) == 4


def test_extractor_trust(tmp_path):
    source = {"format": "python", "file": "iv.txt", "script": "iv_leakage.py"}
    with pytest.raises(ValueError, match="trust-python-extractors"):
        load_dataset(source, tmp_path, project={"extractors": EXAMPLES})


def test_invalid_extractor_path(tmp_path):
    project = {"data": tmp_path, "extractors": EXAMPLES, "output": tmp_path}
    figure = {"type": "scatter", "output": "iv.pdf", "datasets": [
        {"source": {"format": "python", "file": "iv.txt", "script": "../bad.py"}}]}
    assert classify(figure, project) == "invalid-config"


def test_iv_header(tmp_path):
    path = tmp_path / "bad.txt"
    path.write_text("wrong header\n1 2 3 4 5 6 7\n")
    with pytest.raises(ValueError, match="header"):
        load_dataset({"format": "python", "file": "bad.txt", "script": "iv_leakage.py"},
                     tmp_path, project={"extractors": EXAMPLES, "trust_extractors": True})
