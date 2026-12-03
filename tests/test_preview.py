import json
import sys
import pytest
import yaml
from thesis_tools.cli import main
from thesis_tools.preview import copy_inventory_images


def test_preview_cli(tmp_path, monkeypatch, capsys):
    root = tmp_path / "thesis"
    workspace = tmp_path / "integration"
    workspace.mkdir()
    (root / "images/chapter").mkdir(parents=True)
    (root / "chapters").mkdir()
    used = "images/chapter/used.png"
    unused = "images/chapter/unused.png"
    (root / used).write_bytes(b"used")
    (root / unused).write_bytes(b"unused")
    (root / "main.tex").write_text(r"\input{chapters/one}")
    (root / "chapters/one.tex").write_text(r"\includegraphics{images/chapter/used.png}")
    cfg = workspace / "project.yaml"
    cfg.write_text(yaml.safe_dump({"schema_version": 1,
        "project": {"root": "../thesis", "main_tex": "main.tex"},
        "data": {"root": "data"}, "output": {"directory": "generated"},
        "config": {"style": "style.yaml", "figures": "figures.yaml"}}))
    monkeypatch.setattr(sys, "argv", ["thesis-tools", "--config", str(cfg),
                                     "preview", "--status", "used", "--output-dir", "preview"])
    assert main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["copied"] == [used]
    assert (workspace / "preview" / used).read_bytes() == b"used"
    assert not (workspace / "preview" / unused).exists()
    assert not (workspace / "figures.yaml").exists()


def test_preview_existing_and_missing(tmp_path):
    root = tmp_path / "thesis"
    root.mkdir()
    (root / "a.png").write_bytes(b"a")
    dest = tmp_path / "preview"
    entries = [{"image": "a.png"}, {"image": "missing.png"}]
    assert copy_inventory_images(root, entries, dest)["copied_count"] == 1
    (root / "a.png").write_bytes(b"b")
    result = copy_inventory_images(root, entries, dest)
    assert result["skipped_count"] == result["missing_count"] == 1
    assert (dest / "a.png").read_bytes() == b"a"
    copy_inventory_images(root, entries, dest, overwrite=True)
    assert (dest / "a.png").read_bytes() == b"b"


def test_preview_rejects_thesis_destination(tmp_path):
    root = tmp_path / "thesis"
    root.mkdir()
    with pytest.raises(ValueError, match="separate"):
        copy_inventory_images(root, [], root / "preview")


def test_preview_rejects_escape(tmp_path):
    root = tmp_path / "thesis"
    root.mkdir()
    with pytest.raises(ValueError, match="Invalid image path"):
        copy_inventory_images(root, [{"image": "../outside.png"}], tmp_path / "preview")


def test_preview_rejects_symlink(tmp_path):
    root = tmp_path / "thesis"
    root.mkdir()
    (root / "a.png").write_bytes(b"original")
    dest = tmp_path / "preview"
    dest.mkdir()
    (dest / "a.png").symlink_to(root / "a.png")
    with pytest.raises(ValueError):
        copy_inventory_images(root, [{"image": "a.png"}], dest, overwrite=True)
    assert (root / "a.png").read_bytes() == b"original"
