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
