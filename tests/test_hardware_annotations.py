import json
import pytest
import numpy as np
from PIL import Image
from thesis_tools.plotting import render
from thesis_tools.image_annotations import resolve_annotations, annotate_image


def example():
    return {"annotations":{"coordinates":"pixels","reference_size":[400,200],
        "reference_height":200,"canvas":{"margin":10,"gap":5},
        "background":{"dim":.5},
        "regions":[{"type":"rectangle","start":[40,40],"end":[120,140],
                    "outline":True,"corner_radius":12}],
        "items":[{"type":"badge","text":"1","label":"Voltage","position":[230,40],
                  "leaders":[[[200,70],[150,80]],[[250,70],[280,90]]]},
                 {"type":"badge","text":"1","label":"Voltage","position":[340,150]},
                 {"type":"badge","text":"2","label":"Cooling pipes","position":[230,140]}],
        "badge":{"radius":12,"fontsize":14},
        "outline":{"stroke_color":"blue","stroke_width":3,"linestyle":[0,[5,3]]},
        "legend":{"show":True,"placement":"right","width":150,"padding":8,"fontsize":10}}}


def test_external_canvas_dimensions_and_pixels(tmp_path):
    root=tmp_path/"thesis"
    root.mkdir()
    original=root/"a.png"
    Image.new("RGB",(400,200),(200,160,120)).save(original)
    before=original.read_bytes()
    f={**example(),"type":"picture","original_image":"a.png","output":"out.png"}
    project={"root":root,"output":tmp_path/"generated","style":{}}
    output=render(f,project)
    with Image.open(output) as im:
        assert im.size==(575,220)
        assert im.getpixel((90,100))==(200,160,120)
        assert im.getpixel((400,15))==(100,80,60)
        assert im.getpixel((0,0))==(255,255,255)
        assert np.any(np.asarray(im)[:,425:,:] != 255)
    record=json.loads(output.with_name(output.name+".json").read_text())
    assert record["image_processing"]["output_pixels"]==[575,220]
    assert record["image_processing"]["photo_rect"]==[10,10,400,200]
    assert original.read_bytes()==before


def test_reference_scaling_and_deduplication():
    from thesis_tools.hardware_annotations import badge_entries
    cfg=resolve_annotations(example(),{},(800,400))
    assert badge_entries(cfg)==[("1","Voltage"),("2","Cooling pipes")]
    assert annotate_image(Image.new("RGB",(800,400)),cfg,(800,400)).size==(1150,440)
    with pytest.raises(ValueError,match="aspect"):
        resolve_annotations(example(),{},(800,500))


def test_external_legend_disabled():
    f=example()
    f["annotations"]["legend"]["show"]=False
    cfg=resolve_annotations(f,{},(400,200))
    assert annotate_image(Image.new("RGB",(400,200)),cfg,(400,200)).size==(420,220)


def test_foreground_tint_and_rounding():
    f={"annotations":{"coordinates":"pixels","background":{"dim":.5,
        "foreground_tint":.5,"tint_color":"blue"},
        "regions":[{"type":"rectangle","start":[10,10],"end":[90,90],"corner_radius":20}]}}
    cfg=resolve_annotations(f,{},(100,100))
    result=annotate_image(Image.new("RGB",(100,100),(200,100,0)),cfg,(100,100))
    assert result.getpixel((50,50))==(100,50,127)
    assert result.getpixel((10,10))==(100,50,0)


@pytest.mark.parametrize("bad",[
    {"badge":{"radius":0}},{"legend":{"placement":"bottom"}},
    {"leader":{"stroke_alpha":2}},{"reference_height":0},
    {"canvas":{"margin":-1}},{"reference_size":[400,0]},
    {"items":[{"type":"badge","text":"1","position":[200,100],"leaders":[[]]}]},
    {"items":[{"type":"badge","text":"1","position":[200,100],"label":"a"},
              {"type":"badge","text":"1","position":[300,100],"label":"b"}]},
])
def test_bad_hardware_configuration(bad):
    f=example()
    f["annotations"].update(bad)
    with pytest.raises(ValueError):
        resolve_annotations(f,{},(400,200))
