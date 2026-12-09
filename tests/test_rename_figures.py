import pytest
from thesis_tools.rename_figures import rename_figures, portable_name


def project(tmp_path):
    (tmp_path / "images").mkdir()
    (tmp_path / "images/ADC:Gain.2.PNG").write_bytes(b"image")
    (tmp_path / "images/adc_gain_2.png").write_bytes(b"collision")
    (tmp_path / "images/Unused.JPG").write_bytes(b"unused")
    (tmp_path / "main.tex").write_text(
        "\\graphicspath{{images/}}\n"
        "\\includegraphics[width=.5\\textwidth]{ADC:Gain.2.PNG}\n"
        "% \\includegraphics{ADC:Gain.2.PNG}\n")
    (tmp_path / "draft.tex").write_text("\\includegraphics{images/ADC:Gain.2.PNG}\n")
    return {"root": tmp_path, "project": {"main_tex": "main.tex"}, "figures": {}}


@pytest.mark.parametrize("old,new", [
    ("ÉNC:Test.2.PNG", "enc_test_2.png"),
    ("A B + C.pdf", "a_b_c.pdf"),
    ("你好.JPG", "figure.jpg"),
    ("already_ok.pdf", "already_ok.pdf"),
])
def test_names(old, new):
    assert portable_name(old) == new


def test_plan_apply(tmp_path):
    p = project(tmp_path)
    plan = rename_figures(p)
    assert plan["rename_count"] == 1
    assert not plan["blocked"]
    move = plan["renames"][0]
    assert move["destination"] != "images/adc_gain_2.png"
    assert (tmp_path / move["source"]).exists()
    rename_figures(p, reviewed_plan=plan, apply=True)
    assert not (tmp_path / move["source"]).exists()
    assert (tmp_path / move["destination"]).read_bytes() == b"image"
    assert (tmp_path / "images/adc_gain_2.png").read_bytes() == b"collision"
    assert (tmp_path / "images/Unused.JPG").exists()
    assert "{" + move["destination"] + "}" in (tmp_path / "main.tex").read_text()
    assert "% \\includegraphics{ADC:Gain.2.PNG}" in (tmp_path / "main.tex").read_text()
    assert move["destination"] in (tmp_path / "draft.tex").read_text()
    assert rename_figures(p)["rename_count"] == 0


def test_all_and_stale_plan(tmp_path):
    p = project(tmp_path)
    plan = rename_figures(p, scope="all")
    assert plan["rename_count"] == 2
    (tmp_path / "images/Unused.JPG").write_bytes(b"changed")
    with pytest.raises(ValueError, match="stale"):
        rename_figures(p, scope="all", reviewed_plan=plan, apply=True)


def test_extensionless_and_case_only(tmp_path):
    p = project(tmp_path)
    (tmp_path / "images/TEST.png").write_bytes(b"case")
    (tmp_path / "main.tex").write_text("\\includegraphics{images/TEST}\n")
    plan = rename_figures(p)
    rename_figures(p, reviewed_plan=plan, apply=True)
    assert (tmp_path / "images/test.png").read_bytes() == b"case"
    assert (tmp_path / "main.tex").read_text() == "\\includegraphics{images/test.png}\n"


def test_unresolved(tmp_path):
    p = project(tmp_path)
    with (tmp_path / "main.tex").open("a") as stream:
        stream.write("\\includegraphics{missing.png}\n")
    plan = rename_figures(p)
    assert plan["blocked"]
    with pytest.raises(ValueError, match="Unresolved"):
        rename_figures(p, reviewed_plan=plan, apply=True)
    rename_figures(p, reviewed_plan=plan, apply=True, allow_unresolved=True)
