import json
from pathlib import Path
import numpy as np
import pytest
import yaml
from thesis_tools.data import load_dataset
from thesis_tools.plotting import render
from thesis_tools.registry import classify

EXAMPLES = Path(__file__).resolve().parents[1] / "examples/extractors"


def make_iv(root, sensor, day, voltage, current):
    folder = root / sensor
    folder.mkdir(exist_ok=True)
    (folder / f"{sensor}_QCM_IV_Bulk_{day}_12-00-00.txt").write_text(
        f"V X T X I\n150 0 20 0 9e-6\n{voltage} 0 20 0 {current}\n")


def test_eol_overlay(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    root = tmp_path / "iv"
    root.mkdir()
    for i, voltage in enumerate((200, 250, 350, 500)):
        make_iv(root, f"1000{i}", "240101", voltage, 62e-9)
    make_iv(root, "10000", "240102", 200, 124e-9)
    project = {"data": tmp_path, "extractors": EXAMPLES, "output": tmp_path / "out",
               "style": {}, "trust_extractors": True}
    figure = next(iter(yaml.safe_load((EXAMPLES / "iv_eol_figure.yaml").read_text())["figures"].values()))
    figure["source_defaults"]["file"] = "iv"
    assert classify(figure, project) == "configured"
    source = dict(figure["source_defaults"], parameters={"voltage": 200})
    np.testing.assert_allclose(load_dataset(source, tmp_path, project=project)["x"], [2/22])
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        ax = fig.axes[0]
        labels = [t.get_text() for t in ax.get_legend().get_texts()]
        assert len(labels) == 4 and all("N=1" in label for label in labels)
        assert len(ax.patches) == 4
        for patch in ax.patches[1:]:
            np.testing.assert_allclose(patch.get_xy()[:, 0], ax.patches[0].get_xy()[:, 0])
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, project)
    record = json.loads(output.with_name(output.name+".json").read_text())
    directories = [s for s in record["sources"] if s.get("input_kind") == "directory"]
    assert len(directories) == 4 and all(len(s["files"]) == 5 for s in directories)


def test_empty_voltage(tmp_path):
    source = {"format": "python", "file": ".", "input_kind": "directory",
              "script": "chapter_02/iv_histogram_eol.py", "parameters": {"voltage": 500}}
    with pytest.raises(ValueError, match="No valid IV"):
        load_dataset(source, tmp_path, project={"extractors": EXAMPLES, "trust_extractors": True})
