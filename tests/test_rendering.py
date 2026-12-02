from pathlib import Path
import numpy as np
import pytest
from thesis_tools.config import load_project
from thesis_tools.plotting import render

ROOT = Path(__file__).resolve().parents[1]

@pytest.fixture
def project(tmp_path):
    cfg = load_project(ROOT / "configs/project.yaml")
    cfg["output"] = tmp_path
    return cfg

def test_example_figures(project):
    for figure in project["figures"].values():
        result = render(figure, project)
        assert result.is_file()
        assert result.stat().st_size > 100

def test_no_overwrite(project):
    figure = project["figures"]["example_histogram"]
    path = render(figure, project)
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        render(figure, project)
    assert path.read_bytes() == original

def test_dry_run(project):
    path = render(project["figures"]["example_histogram"], project, dry_run=True)
    assert not path.exists()

def test_output_escape(project):
    figure = dict(project["figures"]["example_histogram"], output="../outside.pdf")
    with pytest.raises(ValueError):
        render(figure, project)

@pytest.mark.parametrize("kind,columns,parameters", [
    ("histogram_1d", {"x": "energy"}, {"bins": 5}),
    ("histogram_2d", {"x": "energy", "y": "observed"}, {"bins": 5}),
    ("scatter", {"x": "energy", "y": "observed"}, {}),
    ("line", {"x": "energy", "y": "observed"}, {}),
    ("errorbar", {"x": "energy", "y": "observed"}, {}),
])
def test_plot_types(project, kind, columns, parameters):
    figure = {"type": kind, "output": kind + ".png", "parameters": parameters,
              "datasets": [{"source": {"file": "samples.csv", "columns": columns}}]}
    assert render(figure, project).stat().st_size > 100

def test_heatmap(project, tmp_path):
    np.savez(tmp_path / "heatmap.npz", matrix=np.arange(12).reshape(3, 4))
    project["data"] = tmp_path
    figure = {"type": "heatmap", "output": "heatmap.png",
              "datasets": [{"source": {"file": "heatmap.npz", "columns": {"values": "matrix"}}}]}
    assert render(figure, project).stat().st_size > 100
