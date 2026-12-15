from pathlib import Path
import pytest
from thesis_tools.registry import classify, discover, reconcile, write_discovery

def test_discovery_preserves_existing(tmp_path):
    existing = {"old": {"type": "static", "original_image": "images/a.png"}}
    inventory = {"images": [{"image": "images/a.png"}, {"image": "images/b.png"}]}
    result = discover(inventory, existing)
    assert result["figures"]["old"] == existing["old"]
    assert result["figures"]["images_b"]["type"] == "unclassified"
    assert discover(inventory, result["figures"]) == result
    target = tmp_path / "figures.yaml"
    write_discovery(target, result)
    with pytest.raises(FileExistsError):
        write_discovery(target, result)

def test_recovery_classification(tmp_path):
    project = {"data": tmp_path, "output": tmp_path / "out", "figures": {
        "plot": {"type": "line", "original_image": "images/a.png", "datasets": []},
        "static": {"type": "static", "original_image": "images/b.png"},
        "missing": {"type": "line", "original_image": "images/c.png",
                    "output": "c.pdf", "datasets": [{"source": {"file": "missing.csv"}}]}
    }}
    inventory = {"images": [{"image": f"images/{x}.png", "usage": "used"} for x in "abcd"]}
    result = reconcile(inventory, project)
    assert [e["status"] for e in result["images"]] == [
        "extraction-required", "static", "missing-data", "unconfigured"]
    assert [e["recovery_candidate"] for e in result["images"]] == [True, False, True, True]

def test_invalid_config(tmp_path):
    project = {"data": tmp_path, "output": tmp_path / "out"}
    assert classify({"type": "unknown"}, project) == "invalid-config"
    assert classify({"type": "line", "datasets": [{}]}, project) == "invalid-config"


def test_split_image_reconciliation(tmp_path):
    project = {"data": tmp_path, "output": tmp_path / "out", "figures": {
        "part_a": {"type": "static", "original_image": "images/a.png"},
        "part_b": {"type": "line", "original_image": "images/a.png", "datasets": []},
        "missing_a": {"type": "static", "original_image": "images/missing.png"},
        "missing_b": {"type": "static", "original_image": "images/missing.png"},
    }}
    inventory = {"images": [{"image": "images/a.png", "usage": "used"}]}
    result = reconcile(inventory, project)
    entry = result["images"][0]
    assert entry["figure_ids"] == ["part_a", "part_b"]
    assert entry["figure_id"] is None
    assert entry["figure_statuses"] == {"part_a": "static", "part_b": "extraction-required"}
    assert entry["status"] == "mixed"
    assert entry["recovery_candidate"]
    assert len(result["configured_without_image"]) == 2


def test_invalid_config_diagnostic_reaches_multipanel_cli(tmp_path, monkeypatch, capsys):
    import pytest
    import sys
    from thesis_tools.registry import classify
    from thesis_tools import cli

    figure = {"type": "multipanel", "output": "stack.png",
              "layout": {"nrows": 1, "ncols": 1},
              "panel_defaults": {"type": "errorbar"},
              "panels": [{"id": "T4", "datasets": [{"id": "n_side",
                          "source": {"file": "a.csv"}}]}]}
    (tmp_path / "a.csv").write_text("x,y\n1,2\n")
    project = {"output": tmp_path / "out", "data": tmp_path,
               "style": {"plot_types": {"errorbar": {"image_annotations": {}}}},
               "figures": {"stack": figure}}
    assert classify(figure, project) == "invalid-config"
    with pytest.raises(ValueError, match=r"Panel T4: n_side: image_annotations.*plot_types.errorbar"):
        classify(figure, project, raise_invalid=True)
    monkeypatch.setattr(cli, "load_project", lambda *a, **k: project)
    monkeypatch.setattr(sys, "argv", ["thesis-tools", "render", "--id", "stack"])
    assert cli.main() == 1
    assert "stack: invalid-config: Panel T4: n_side: image_annotations" in capsys.readouterr().out
    assert not project["output"].exists()
    project["style"] = {"image_annotations": {}, "plot_types": {"errorbar": {"linewidth": 1.5}}}
    assert classify(figure, project, raise_invalid=True) == "configured"
