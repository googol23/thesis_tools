from thesis_tools.inventory import scan
from thesis_tools.registry import select_images, discover
import pytest

def test_nested_project_subset(tmp_path):
    for folder in ("chapters", "appendices", "images/chapter_01/nested",
                   "images/mcbm@SIS18_setup", "submission"):
        (tmp_path / folder).mkdir(parents=True)
    a = "images/chapter_01/nested/plot.pdf"
    b = "images/mcbm@SIS18_setup/setup.png"
    c = "images/chapter_01/nested/unused.png"
    for path in (a, b, c):
        (tmp_path / path).touch()
    (tmp_path / "main.tex").write_text(r"\input{chapters/one}\include{appendices/a}")
    (tmp_path / "chapters/one.tex").write_text(r"\includegraphics{images/chapter_01/nested/plot}")
    (tmp_path / "appendices/a.tex").write_text(r"\includegraphics{images/mcbm@SIS18_setup/setup.png}")
    (tmp_path / "submission/other.tex").write_text(r"\includegraphics{images/chapter_01/nested/unused.png}")
    inv = scan(tmp_path, main_tex="main.tex")
    assert {e["image"]: e["usage"] for e in inv["images"]} == {a: "used", b: "used", c: "unused"}
    selected = select_images(inv, [a, b])
    result = discover(selected, {})
    assert {f["original_image"] for f in result["figures"].values()} == {a, b}
    assert len(inv["images"]) == 3

def test_unknown_subset():
    with pytest.raises(ValueError, match="not found"):
        select_images({"images": []}, ["images/no.pdf"])
