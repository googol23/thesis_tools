import json
import numpy as np
import pytest
from PIL import Image
from thesis_tools.plotting import render
from thesis_tools.registry import classify
from thesis_tools.image_annotations import resolve_annotations, coordinate_transform, annotation_layer


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "thesis"
    root.mkdir()
    return {"root": root, "output": tmp_path / "out", "style": {}}


def config(**annotation):
    return {"type": "picture", "original_image": "photo.png", "output": "annotated.png",
            "annotations": annotation}


def source(project, mode="RGB", size=(400,200)):
    image = Image.new(mode, size, (200, 160, 120, 100) if mode == "RGBA" else (200,160,120))
    path = project["root"] / "photo.png"
    image.save(path, dpi=(150,150))
    return path


@pytest.mark.parametrize("kind", ["picture", "diagram"])
@pytest.mark.parametrize("mode", ["RGB", "RGBA"])
def test_mask_preserves_foreground_and_alpha(project, kind, mode):
    path = source(project, mode)
    before = path.read_bytes()
    f = config(background={"dim": .5}, regions=[
        {"type":"polygon", "points":[[.2,.2],[.8,.2],[.8,.8],[.2,.8]]}])
    f["type"] = kind
    assert classify(f, project) == "configured"
    assert not render(f, project, dry_run=True).exists()
    output = render(f, project)
    with Image.open(output) as image:
        assert image.size == (400,200)
        assert image.mode == mode
        assert image.getpixel((200,100))[:3] == (200,160,120)
        assert image.getpixel((5,5))[:3] == (100,80,60)
        if mode == "RGBA":
            assert np.all(np.asarray(image)[:,:,3] == 100)
    assert path.read_bytes() == before
    meta = json.loads(output.with_name(output.name+".json").read_text())
    assert meta["image_processing"]["operation"] == "annotate"
    assert meta["image_processing"]["output_pixels"] == [400,200]
    assert meta["sources"][0]["role"] == "original_image"
    assert meta["figure"] == f


def test_mask_union_and_feather(project):
    source(project)
    f = config(background={"dim":1, "feather":.02}, regions=[
        {"type":"rectangle","start":[.1,.1],"end":[.3,.3]},
        {"type":"ellipse","start":[.4,.4],"end":[.6,.6]},
        {"type":"polyline","points":[[.7,.1],[.7,.9]],"width":.04}])
    with Image.open(render(f, project)) as image:
        for p in [(80,40),(200,100),(280,100)]:
            assert image.getpixel(p) == (200,160,120)
        assert 0 < image.getpixel((125,40))[0] < 200
        assert image.getpixel((390,190)) == (0,0,0)


@pytest.mark.parametrize("mode", ["normalized","pixels"])
def test_resize_before_annotations_and_source_coordinates(project, mode):
    source(project)
    f = config(coordinates=mode, background={"dim":1}, regions=[
        {"type":"rectangle","start":[.25,.25] if mode=="normalized" else [100,50],
         "end":[.75,.75] if mode=="normalized" else [300,150]}])
    f["resize"] = {"target_dpi":200,"width_mm":25.4}
    with Image.open(render(f,project)) as image:
        assert image.size == (200,100)
        assert image.getpixel((100,50)) == (200,160,120)
        assert image.getpixel((10,10)) == (0,0,0)
        assert image.info["dpi"][0] == pytest.approx(200,abs=.1)


@pytest.mark.parametrize("rotation", [0,45,90,-30])
def test_center_rotation_and_transparent_layer(rotation, monkeypatch):
    from thesis_tools import image_annotations as module
    f = config(items=[{"type":"text","text":"TEST","position":[.5,.5],"rotation":rotation}])
    cfg = resolve_annotations(f, {}, (401,199))
    point,_ = coordinate_transform("normalized",(401,199),(401,199))
    draw = module._draw_items
    def inspect(ax, cfg, point):
        draw(ax,cfg,point)
        artist = ax.texts[0]
        assert artist.get_ha() == artist.get_va() == "center"
        assert artist.get_rotation() == rotation % 360
        ax.figure.canvas.draw()
        bbox = artist.get_window_extent(ax.figure.canvas.get_renderer())
        np.testing.assert_allclose([(bbox.x0+bbox.x1)/2,(bbox.y0+bbox.y1)/2],
                                   ax.transData.transform(point([.5,.5])), atol=.1)
    monkeypatch.setattr(module,"_draw_items",inspect)
    layer = annotation_layer((401,199),cfg,point)
    assert layer.size == (401,199)
    assert layer.getpixel((0,0))[3] == 0
    assert np.asarray(layer)[:,:,3].max() > 0


def test_all_items_and_style_precedence(project):
    source(project, size=(800,400))
    project["style"]["image_annotations"] = {"callout":{"fontsize":10},
                                                "text":{"color":"red"}}
    f = config(items=[
        {"type":"text","text":"X","position":[.2,.2]},
        {"type":"callout","text":"Voltage","position":[.7,.2],"target":[.7,.5]},
        {"type":"rectangle","start":[.1,.1],"end":[.3,.3]},
        {"type":"ellipse","start":[.4,.4],"end":[.5,.6]},
        {"type":"polygon","points":[[.1,.6],[.2,.6],[.2,.8]]},
        {"type":"polyline","points":[[.4,.1],[.5,.2]]},
        {"type":"marker","text":"1","position":[.7,.7],"label":"Cooling"}],
        legend={"show":True,"loc":"lower right"})
    f["style"] = {"image_annotations":{"text":{"color":"yellow"}}}
    f["annotations"]["text"] = {"color":"white"}
    output = render(f,project)
    with Image.open(output) as image:
        assert image.size == (800,400)
        assert image.getpixel((0,0)) == (200,160,120)
        assert np.any(np.asarray(image) != [200,160,120])
    record = json.loads(output.with_name(output.name+".json").read_text())
    assert record["image_processing"]["annotations"]["text"]["color"] == "white"
    assert record["image_processing"]["annotations"]["callout"]["fontsize"] == 10


@pytest.mark.parametrize("bad", [
    {"coordinates":"axes"}, {"background":{"dim":2}},
    {"background":{"feather":-1}}, {"dpi":0},
    {"regions":[{"type":"polygon","points":[[0,0],[.5,.5],[1,1]]}]},
    {"regions":[{"type":"polyline","points":[[0,0],[1,1]],"width":0}]},
    {"items":[{"type":"text","text":"X","position":[1.1,.5]}]},
    {"items":[{"type":"text","text":"X","position":[.5,.5],"rotation":True}]},
    {"items":[{"type":"callout","text":"X","position":[.5,.5]}]},
    {"items":[{"type":"marker","text":"1","position":[.5,.5],"style":{"transform":"bad"}}]},
    {"items":[{"type":"ellipse","start":[0,0],"end":[0,1]}]},
    {"legend":{"show":"yes"}}, {"text":{"bbox":{"bad":1}}},
])
def test_invalid_schema(project,bad):
    source(project)
    f = config(**bad)
    assert classify(f,project) == "invalid-config"
    with pytest.raises(ValueError):
        render(f,project)
    assert not (project["output"]/"annotated.png").exists()


def test_pixel_bounds_and_vector_rejection(project):
    source(project)
    f = config(coordinates="pixels",items=[{"type":"text","text":"X","position":[401,100]}])
    with pytest.raises(ValueError):
        render(f,project,dry_run=True)
    (project["root"]/"vector.svg").write_text("<svg/>")
    f.update(original_image="vector.svg",output="vector.svg")
    assert classify(f,project) == "invalid-config"


def test_annotation_defaults_do_not_activate_copy(project):
    path = source(project)
    project["style"]["image_annotations"] = {"background":{"dim":.5}}
    f = {"type":"picture","original_image":"photo.png","output":"copy.png"}
    assert render(f,project).read_bytes() == path.read_bytes()
