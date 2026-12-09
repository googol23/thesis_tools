import json
import pytest
from thesis_tools.publish import publish
from thesis_tools.provenance import manifest, write_manifest


def fixture(tmp_path):
    root = tmp_path / "thesis"
    output = tmp_path / "generated"
    data = tmp_path / "data"
    for folder in (root / "images", output / "images", data):
        folder.mkdir(parents=True)
    (root / "images/a.png").write_bytes(b"old")
    (root / "main.tex").write_text(r"\includegraphics{images/a.png}" + "\n")
    (data / "data.csv").write_text("x,y\n1,2\n")
    figure = {"type": "line", "original_image": "images/a.png", "output": "images/a.png",
              "datasets": [{"source": {"file": "data.csv", "format": "csv", "columns": {"x": "x", "y": "y"}}}]}
    project = {"root": root, "output": output, "data": data, "style": {},
               "project": {"main_tex": "main.tex"}, "figures": {"a": figure}}
    rendered(project, figure)
    return project


def rendered(project, figure, content=b"new"):
    output = project["output"] / figure["output"]
    output.write_bytes(content)
    write_manifest(output.with_name(output.name + ".json"), manifest(figure, project, output))


def test_publish_review_and_apply(tmp_path):
    p = fixture(tmp_path)
    dst = p["root"] / "images/a.png"
    plan = publish(p)
    assert plan["counts"] == {"ready": 1}
    assert dst.read_bytes() == b"old"
    result = publish(p, reviewed_plan=plan, apply=True)
    assert result["published_count"] == 1
    assert dst.read_bytes() == b"new"
    assert not (dst.parent / "a.png.json").exists()
    assert publish(p)["counts"] == {"unchanged": 1}


@pytest.mark.parametrize("change", ["source", "style", "figure", "output"])
def test_stale_outputs(tmp_path, change):
    p = fixture(tmp_path)
    if change == "source":
        (p["data"] / "data.csv").write_text("x,y\n2,3\n")
    elif change == "style":
        p["style"]["legend"] = {"loc": "upper left"}
    elif change == "figure":
        p["figures"]["a"]["axes"] = {"xlabel": "changed"}
    else:
        (p["output"] / "images/a.png").write_bytes(b"tampered")
    assert publish(p)["counts"] == {"stale": 1}
    assert (p["root"] / "images/a.png").read_bytes() == b"old"


def test_stale_reviewed_plan(tmp_path):
    p = fixture(tmp_path)
    plan = publish(p)
    (p["root"] / "images/a.png").write_bytes(b"edited")
    with pytest.raises(ValueError, match="stale"):
        publish(p, reviewed_plan=plan, apply=True)


def test_split_outputs(tmp_path):
    p = fixture(tmp_path)
    a = p["figures"]["a"]
    a["output"] = "images/part_a.png"
    b = {**a, "output": "images/part_b.png"}
    p["figures"]["b"] = b
    rendered(p, a)
    rendered(p, b)
    assert publish(p)["counts"] == {"deferred": 2}
    plan = publish(p, include_unreferenced=True)
    assert plan["counts"] == {"ready": 2}
    publish(p, reviewed_plan=plan, apply=True)
    assert (p["root"] / "images/a.png").read_bytes() == b"old"
    assert (p["root"] / "images/part_a.png").read_bytes() == b"new"
    assert (p["root"] / "images/part_b.png").read_bytes() == b"new"
    assert (p["root"] / "main.tex").read_text() == r"\includegraphics{images/a.png}" + "\n"


def test_unresolved_and_rollback(tmp_path):
    p = fixture(tmp_path)
    tex = p["root"] / "main.tex"
    tex.write_text(tex.read_text() + r"\includegraphics{images/new.png}" + "\n")
    plan = publish(p)
    assert plan["blocked"]
    with pytest.raises(ValueError, match="Unresolved"):
        publish(p, reviewed_plan=plan, apply=True)
    # Adding a previously missing image would change reference resolution.
    a = p["figures"]["a"]
    a["output"] = "images/new.png"
    rendered(p, a)
    plan = publish(p, include_unreferenced=True)
    with pytest.raises(ValueError, match="resolution changed"):
        publish(p, reviewed_plan=plan, apply=True, allow_unresolved=True)
    assert not (p["root"] / "images/new.png").exists()


def test_duplicate_outputs_and_unsafe_path(tmp_path):
    p = fixture(tmp_path)
    p["figures"]["b"] = dict(p["figures"]["a"])
    assert publish(p)["counts"] == {"invalid": 2}
    p["figures"].pop("b")
    p["figures"]["a"]["output"] = "../outside.png"
    assert publish(p)["counts"] == {"invalid": 1}
