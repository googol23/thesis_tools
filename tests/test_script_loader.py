import sys
from pathlib import Path
import pytest
from thesis_tools.data import load_dataset
from thesis_tools.script_loader import script_namespace, resolve_dependencies


def test_local_helpers_isolated(tmp_path):
    original_path = sys.path[:]
    for i in (1, 2):
        root = tmp_path / str(i)
        root.mkdir()
        (root / "helper.py").write_text(f"VALUE = {i}\n")
        script = root / "plot.py"
        script.write_text("from helper import VALUE\n")
        with script_namespace(script, {}, []) as namespace:
            assert namespace["VALUE"] == i
        assert sys.path == original_path


def test_shared_library_dependency(tmp_path):
    root = tmp_path / "scripts"
    lib = tmp_path / "library"
    root.mkdir()
    lib.mkdir()
    (lib / "model.py").write_text("VALUE = 42\n")
    (root / "extract.py").write_text(
        "from model import VALUE\ndef extract(path, *, parameters):\n    return {'x': [VALUE]}\n")
    data = tmp_path / "input.txt"
    data.touch()
    project = {"extractors": root, "library": lib, "trust_extractors": True}
    source = {"format": "python", "script": "extract.py", "file": "input.txt",
              "dependencies": ["library:model.py"]}
    assert load_dataset(source, tmp_path, project=project) == {"x": [42]}
    with pytest.raises(ValueError):
        resolve_dependencies(root, ["library:../input.txt"], project)


def test_restores_after_failure(tmp_path):
    script = tmp_path / "bad.py"
    (tmp_path / "unique_test_helper.py").write_text("VALUE = 1\n")
    script.write_text("import unique_test_helper\nraise RuntimeError('failure')\n")
    old = sys.path[:]
    with pytest.raises(RuntimeError):
        with script_namespace(script, {}, []):
            pass
    assert sys.path == old
    assert "unique_test_helper" not in sys.modules
