from thesis_tools.inventory import scan

def test_inventory(tmp_path):
    (tmp_path / "images").mkdir()
    for name in ("used.pdf", "unused.png"):
        (tmp_path / "images" / name).touch()
    (tmp_path / "main.tex").write_text(
        "\\graphicspath{{images/}}\n\\includegraphics{used}\n"
        "% \\includegraphics{unused.png}\n\\includegraphics{missing}\n"
    )
    result = scan(tmp_path, main_tex="main.tex")
    assert {x["image"]: x["usage"] for x in result["images"]} == {
        "images/used.pdf": "used", "images/unused.png": "unused"
    }
    assert len(result["unresolved"]) == 1
