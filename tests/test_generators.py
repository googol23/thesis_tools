import json
import pytest
from thesis_tools.plotting import render
from thesis_tools.registry import classify


def test_generator(tmp_path):
    scripts = tmp_path / "generators"
    scripts.mkdir()
    (scripts / "plot.py").write_text("def generate(fig, ax, *, inputs, parameters, style):\n    ax.plot([1, 2], [1, 2], **style['line'])\n")
    (tmp_path / "data.txt").write_text("1 2")
    project = {"generators": scripts, "data": tmp_path, "output": tmp_path / "out",
               "style": {"generators": {"test": {"line": {"color": "red"}}}}}
    figure = {"type": "python", "output": "a.pdf", "generator": {
        "script": "plot.py", "style_profile": "test", "inputs": {"a": "data.txt"}}}
    assert classify(figure, project) == "configured"
    with pytest.raises(ValueError, match="trust"):
        render(figure, project)
    project["trust_generators"] = True
    assert not render(figure, project, dry_run=True).exists()
    output = render(figure, project)
    assert output.is_file()
    manifest = json.loads(output.with_name("a.pdf.json").read_text())
    assert {s["role"] for s in manifest["sources"]} == {"generator", "input"}


def test_generator_escape(tmp_path):
    project = {"generators": tmp_path / "generators", "data": tmp_path, "output": tmp_path}
    figure = {"type": "python", "output": "a.pdf", "generator": {"script": "../bad.py"}}
    assert classify(figure, project) == "invalid-config"
