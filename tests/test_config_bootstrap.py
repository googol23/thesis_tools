import pytest
import yaml
from thesis_tools.config import load_project

@pytest.fixture
def project(tmp_path):
    path = tmp_path / "project.yaml"
    path.write_text(yaml.safe_dump({
        "schema_version": 1, "project": {"root": "thesis"},
        "data": {"root": "data"}, "output": {"directory": "generated"},
        "config": {"style": "style.yaml", "figures": "figures.yaml"},
    }))
    return path

@pytest.mark.parametrize("content", [None, "", "  \n"])
def test_inventory_without_figures(project, content):
    if content is not None:
        project.with_name("figures.yaml").write_text(content)
    assert load_project(project, inventory_only=True)["figures"] == {}

def test_inventory_preserves_definitions(project):
    project.with_name("figures.yaml").write_text("schema_version: 1\nfigures: {a: {type: static}}\n")
    assert load_project(project, inventory_only=True)["figures"]["a"]["type"] == "static"

def test_inventory_rejects_malformed_mapping(project):
    project.with_name("figures.yaml").write_text("- invalid\n")
    with pytest.raises(ValueError, match="Expected mapping"):
        load_project(project, inventory_only=True)

def test_render_requires_configuration(project):
    project.with_name("style.yaml").write_text("{}")
    project.with_name("figures.yaml").write_text("")
    with pytest.raises(ValueError, match="Expected mapping"):
        load_project(project)
