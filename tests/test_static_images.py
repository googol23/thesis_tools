import json
import pytest
from PIL import Image
from thesis_tools.plotting import render
from thesis_tools.registry import classify


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "thesis"
    root.mkdir()
    return {"root": root, "output": tmp_path / "out", "style": {}}


@pytest.mark.parametrize("kind", ["diagram", "picture"])
def test_copy(project, kind):
    source = project["root"] / "image.png"
    Image.new("RGB", (200, 100)).save(source)
    figure = {"type": kind, "original_image": "image.png"}
    assert classify(figure, project) == "configured"
    assert not render(figure, project, dry_run=True).exists()
    output = render(figure, project)
    assert source.read_bytes() == output.read_bytes()
    record = json.loads(output.with_name("image.png.json").read_text())
    assert record["sources"][0]["role"] == "original_image"
    assert record["image_processing"]["operation"] == "copy"


def test_resize(project):
    source = project["root"] / "image.png"
    Image.new("RGBA", (1200, 600)).save(source)
    figure = {"type": "picture", "original_image": "image.png",
              "resize": {"target_dpi": 300, "width_mm": 50.8}}
    output = render(figure, project)
    with Image.open(output) as image:
        assert image.size == (600, 300)
        assert image.mode == "RGBA"
        assert image.info["dpi"][0] == pytest.approx(300, abs=.1)
    with Image.open(source) as image:
        assert image.size == (1200, 600)


def test_no_upscale(project):
    Image.new("RGB", (100, 50)).save(project["root"] / "image.png")
    figure = {"type": "picture", "original_image": "image.png",
              "resize": {"target_dpi": 300, "width_mm": 25.4}}
    output = render(figure, project)
    record = json.loads(output.with_name("image.png.json").read_text())
    assert record["image_processing"]["effective_dpi"] == 100
    assert record["image_processing"]["upscale_limited"]


def test_vector_copy_and_reject_resize(project):
    source = project["root"] / "drawing.svg"
    source.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    figure = {"type": "diagram", "original_image": "drawing.svg"}
    assert render(figure, project).read_bytes() == source.read_bytes()
    figure["resize"] = {"target_dpi": 300}
    assert classify(figure, project) == "invalid-config"


def test_missing_dpi(project):
    Image.new("RGB", (100, 50)).save(project["root"] / "image.png")
    figure = {"type": "picture", "original_image": "image.png",
              "resize": {"target_dpi": 300}}
    with pytest.raises(ValueError, match="width_mm"):
        render(figure, project, dry_run=True)


def test_extension_mismatch(project):
    figure = {"type": "picture", "original_image": "image.png", "output": "image.pdf"}
    assert classify(figure, project) == "invalid-config"


@pytest.mark.parametrize("kind", ["picture", "diagram"])
def test_rename_only_render_is_lossless(project, kind):
    source = project["root"] / "old.png"
    Image.new("RGB", (200, 100)).save(source, dpi=(72, 72))
    figure = {"type": kind, "original_image": "old.png", "output": "new.png"}
    output = render(figure, project)
    assert output.name == "new.png"
    assert output.read_bytes() == source.read_bytes()
