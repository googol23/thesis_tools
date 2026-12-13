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


def replacement_fixture(tmp_path):
    import yaml
    p = fixture(tmp_path)
    path = tmp_path / "figures.yaml"
    p["figures_path"] = path
    path.write_text("# preserve comment\n" + yaml.safe_dump(
        {"schema_version": 1, "figures": p["figures"]}, sort_keys=False))
    return p


def save_registry(p):
    import yaml
    p["figures_path"].write_text("# preserve comment\n" + yaml.safe_dump(
        {"schema_version": 1, "figures": p["figures"]}, sort_keys=False))


@pytest.mark.parametrize("renamed", [False, True])
def test_replace_originals_and_registry(tmp_path, renamed):
    import yaml
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    root = p["root"]
    a = p["figures"]["a"]
    if renamed:
        a["output"] = "images/renamed.pdf"
        save_registry(p)
        rendered(p, a)
    tex = root / "main.tex"
    tex.write_text("% \\includegraphics{images/a.png}\n" + tex.read_text())
    plan = publish_replacements(p)
    assert plan["counts"] == {"ready": 1}
    assert len(plan["archives"]) == 1
    assert (root / "images/a.png").read_bytes() == b"old"
    result = publish_replacements(p, reviewed_plan=plan, apply=True)
    assert result["archived_count"] == 1
    assert (root / "images/gallery/a.png").read_bytes() == b"old"
    assert (root / a["output"]).read_bytes() == b"new"
    assert tex.read_text() == "% \\includegraphics{images/a.png}\n" + r"\includegraphics{" + a["output"] + "}\n"
    if renamed:
        assert not (root / "images/a.png").exists()
    assert p["figures_path"].read_text().startswith("# preserve comment")
    p["figures"] = yaml.safe_load(p["figures_path"].read_text())["figures"]
    assert p["figures"]["a"]["original_image"] == "images/gallery/a.png"
    assert p["figures"]["a"]["output"] == a["output"]
    rendered(p, p["figures"]["a"])
    assert publish_replacements(p)["counts"] == {"unchanged": 1}


def test_replace_split_staging_retains_original_after_reference_edits(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    a = p["figures"]["a"]
    a["output"] = "images/part_a.png"
    b = {**a, "output": "images/part_b.png"}
    p["figures"]["b"] = b
    save_registry(p)
    rendered(p, a)
    rendered(p, b)
    plan = publish_replacements(p)
    assert not plan["archives"] and not plan["tex_changes"]
    publish_replacements(p, reviewed_plan=plan, apply=True)
    assert (p["root"] / "images/a.png").read_bytes() == b"old"
    tex = p["root"] / "main.tex"
    tex.write_text(r"\includegraphics{images/part_a.png}" + "\n" +
                   r"\includegraphics{images/part_b.png}" + "\n")
    plan = publish_replacements(p)
    assert not plan["archives"] and not plan["tex_changes"] and not plan["registry_changes"]
    assert plan["counts"] == {"unchanged": 2}
    publish_replacements(p, reviewed_plan=plan, apply=True)
    assert (p["root"] / "images/a.png").read_bytes() == b"old"
    assert not (p["root"] / "images/gallery").exists()


def test_replace_protects_unconfigured_original(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    p["figures"]["unknown"] = {"type": "unclassified", "original_image": "images/a.png"}
    save_registry(p)
    plan = publish_replacements(p)
    assert plan["counts"] == {"invalid": 1, "skipped": 1}
    assert not plan["archives"]
    assert (p["root"] / "images/a.png").read_bytes() == b"old"


def test_replace_rollback_on_reference_change(tmp_path, monkeypatch):
    from thesis_tools import publish_replace as module
    p = replacement_fixture(tmp_path)
    a = p["figures"]["a"]
    a["output"] = "images/renamed.png"
    save_registry(p)
    rendered(p, a)
    plan = module.publish_replacements(p)
    before = p["figures_path"].read_bytes()
    real = module._scan
    def fail(project):
        result = real(project)
        if (p["root"] / "images/renamed.png").exists():
            raise ValueError("reference verification failure")
        return result
    monkeypatch.setattr(module, "_scan", fail)
    with pytest.raises(ValueError, match="reference verification failure"):
        module.publish_replacements(p, reviewed_plan=plan, apply=True)
    assert (p["root"] / "images/a.png").read_bytes() == b"old"
    assert not (p["root"] / "images/renamed.png").exists()
    assert p["figures_path"].read_bytes() == before
    assert (p["root"] / "main.tex").read_text() == r"\includegraphics{images/a.png}" + "\n"


def test_stage_new_split_merge_and_no_overwrite(tmp_path):
    p = replacement_fixture(tmp_path)
    root = p["root"]
    original = p["figures"]["a"]
    split1 = {**original, "original_image": "images/combined.png",
              "output": "images/part1.png"}
    split2 = {**split1, "output": "images/part2.png"}
    merged = {k: v for k, v in original.items() if k != "original_image"}
    merged["output"] = "images/merged.png"
    p["figures"].update(part1=split1, part2=split2, merged=merged)
    (root / "images/combined.png").write_bytes(b"combined")
    (root / "main.tex").write_text(r"\includegraphics{images/a.png}" + "\n" +
                                  r"\includegraphics{images/combined.png}" + "\n")
    save_registry(p)
    for f in (split1, split2, merged):
        rendered(p, f)
    original_registry = p["figures_path"].read_bytes()
    original_tex = (root / "main.tex").read_bytes()
    plan = publish(p, stage_new=True)
    assert plan["mode"] == "stage-new"
    assert plan["counts"] == {"deferred": 1, "ready": 3}
    assert publish(p, reviewed_plan=plan, apply=True)["published_count"] == 3
    assert (root / "images/a.png").read_bytes() == b"old"
    assert (root / "images/combined.png").read_bytes() == b"combined"
    assert p["figures_path"].read_bytes() == original_registry
    assert (root / "main.tex").read_bytes() == original_tex
    assert not (root / "images/gallery").exists()
    for f in (split1, split2, merged):
        path = root / f["output"]
        assert path.read_bytes() == b"new"
        assert not path.with_name(path.name + ".json").exists()
    assert publish(p, stage_new=True)["counts"] == {"deferred": 1, "unchanged": 3}


def test_stage_new_protects_unconfigured_destinations(tmp_path):
    p = fixture(tmp_path)
    a = p["figures"]["a"]
    a["output"] = "images/unconfigured.png"
    p["figures"]["protected"] = {"type": "unclassified", "original_image": a["output"]}
    rendered(p, a)
    plan = publish(p, stage_new=True)
    assert plan["counts"] == {"invalid": 1, "skipped": 1}
    assert not (p["root"] / a["output"]).exists()


def test_stage_new_rejects_stale_review_if_destination_created(tmp_path):
    p = fixture(tmp_path)
    a = p["figures"]["a"]
    a["output"] = "images/new.png"
    rendered(p, a)
    plan = publish(p, stage_new=True)
    path = p["root"] / a["output"]
    path.write_bytes(b"another file")
    with pytest.raises(ValueError, match="stale"):
        publish(p, reviewed_plan=plan, apply=True)
    assert path.read_bytes() == b"another file"


def test_mixed_publication_archive_normal_stage_merge_and_split(tmp_path):
    import yaml
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    root = p["root"]
    a = p["figures"]["a"]
    split = {**a, "original_image": "images/combined.png",
             "output": "images/part1.png"}
    other = {**split, "output": "images/part2.png"}
    merge = {k: v for k, v in a.items() if k != "original_image"}
    merge.update(original_images=["images/old1.png", "images/old2.png"],
                 output="images/merged.png")
    manual = {**a, "original_image": "images/manual.png",
              "output": "images/manual_new.png", "publication": "stage"}
    p["figures"].update(split=split, other=other, merged=merge, manual=manual)
    old = ["combined", "old1", "old2", "manual"]
    for name in old:
        (root / f"images/{name}.png").write_bytes(name.encode())
    tex = root / "main.tex"
    tex.write_text(tex.read_text() + "".join(
        r"\includegraphics{images/" + name + ".png}\n" for name in old))
    original_tex = tex.read_bytes()
    save_registry(p)
    for f in (split, other, merge, manual):
        rendered(p, f)
    plan = publish_replacements(p)
    assert plan["counts"] == {"ready": 5}
    assert [r["source"] for r in plan["archives"]] == ["images/a.png"]
    assert not plan["tex_changes"]
    assert [r["figure_id"] for r in plan["registry_changes"]["changes"]] == ["a"]
    result = publish_replacements(p, reviewed_plan=plan, apply=True)
    assert result["published_count"] == 5 and result["archived_count"] == 1
    assert (root / "images/gallery/a.png").read_bytes() == b"old"
    assert (root / "images/a.png").read_bytes() == b"new"
    for name in old:
        assert (root / f"images/{name}.png").read_bytes() == name.encode()
    for f in (split, other, merge, manual):
        assert (root / f["output"]).read_bytes() == b"new"
    assert tex.read_bytes() == original_tex
    updated = yaml.safe_load(p["figures_path"].read_text())["figures"]
    assert all(updated[k] == p["figures"][k] for k in ("split", "other", "merged", "manual"))


def test_merge_originals_protect_other_definitions(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    a = p["figures"]["a"]
    merge = {k: v for k, v in a.items() if k != "original_image"}
    merge.update(original_images=["images/a.png", "images/other.png"],
                 output="images/merged.png")
    p["figures"]["merge"] = merge
    (p["root"] / "images/other.png").write_bytes(b"other")
    save_registry(p)
    rendered(p, merge)
    plan = publish_replacements(p)
    assert plan["counts"] == {"invalid": 1, "ready": 1}
    assert not plan["archives"]
    publish_replacements(p, reviewed_plan=plan, apply=True)
    assert (p["root"] / "images/a.png").read_bytes() == b"old"
    assert (p["root"] / "images/other.png").read_bytes() == b"other"


def test_manual_publication_existing_alternate_is_not_overwritten(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    a = p["figures"]["a"]
    a.update(publication="stage", output="images/alternate.png")
    save_registry(p)
    rendered(p, a)
    (p["root"] / a["output"]).write_bytes(b"existing")
    plan = publish_replacements(p)
    assert plan["counts"] == {"deferred": 1}
    assert not plan["archives"]
    publish_replacements(p, reviewed_plan=plan, apply=True)
    assert (p["root"] / a["output"]).read_bytes() == b"existing"
    assert (p["root"] / a["original_image"]).read_bytes() == b"old"


def test_replace_unreferenced_ordinary_original(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    (p["root"] / "main.tex").write_text("No graphics here.\n")
    plan = publish_replacements(p)
    assert len(plan["archives"]) == 1
    publish_replacements(p, reviewed_plan=plan, apply=True)
    assert (p["root"] / "images/gallery/a.png").read_bytes() == b"old"
    assert (p["root"] / "images/a.png").read_bytes() == b"new"


@pytest.mark.parametrize("fields", [
    {"original_images": ["images/old.png"]},
    {"publication": "unknown"},
    {"original_image": None, "original_images": []},
    {"original_image": None, "original_images": ["../outside.png"]},
])
def test_invalid_publication_configuration(tmp_path, fields):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    p["figures"]["a"].update(fields)
    save_registry(p)
    assert publish_replacements(p)["counts"] == {"invalid": 1}


@pytest.mark.parametrize("kind", ["picture", "diagram"])
@pytest.mark.parametrize("existing", [False, True])
def test_rename_only_publishes_without_render(tmp_path, kind, existing):
    import yaml
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    root = p["root"]
    p["figures"]["a"] = {"type": kind, "original_image": "images/a.png",
                        "output": "images/renamed.png"}
    save_registry(p)
    dst = root / "images/renamed.png"
    if existing:
        dst.write_bytes(b"old")
        (root / "main.tex").write_text(r"\includegraphics{images/renamed.png}" + "\n")
    assert not (p["output"] / "images/renamed.png").exists()
    plan = publish_replacements(p)
    assert plan["counts"] == {"ready": 1}
    row = plan["items"][0]
    assert row["source_kind"] == "original"
    assert row["action"] == ("retain" if existing else "create")
    assert "manifest_sha256" not in row
    assert (root / "images/a.png").read_bytes() == b"old"
    assert len(plan["archives"]) == 1
    assert len(plan["tex_changes"]) == (0 if existing else 1)
    result = publish_replacements(p, reviewed_plan=plan, apply=True)
    assert result["archived_count"] == 1
    assert (root / "images/gallery/a.png").read_bytes() == dst.read_bytes() == b"old"
    assert not (root / "images/a.png").exists()
    assert (root / "main.tex").read_text() == r"\includegraphics{images/renamed.png}" + "\n"
    p["figures"] = yaml.safe_load(p["figures_path"].read_text())["figures"]
    assert p["figures"]["a"]["original_image"] == "images/gallery/a.png"
    assert publish_replacements(p)["counts"] == {"unchanged": 1}


def test_rename_only_same_name_without_render(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    p["figures"]["a"] = {"type": "picture", "original_image": "images/a.png",
                        "output": "images/a.png"}
    save_registry(p)
    plan = publish_replacements(p)
    assert plan["counts"] == {"unchanged": 1}
    assert not plan["archives"] and not plan["tex_changes"]


def test_rename_only_source_change_invalidates_plan(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    p["figures"]["a"] = {"type": "diagram", "original_image": "images/a.png",
                        "output": "images/renamed.png"}
    save_registry(p)
    plan = publish_replacements(p)
    (p["root"] / "images/a.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="stale"):
        publish_replacements(p, reviewed_plan=plan, apply=True)
    assert not (p["root"] / "images/renamed.png").exists()


@pytest.mark.parametrize("case", ["collision", "extension", "missing", "resize"])
def test_rename_only_safety(tmp_path, case):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    f = {"type": "picture", "original_image": "images/a.png",
         "output": "images/renamed.png"}
    p["figures"]["a"] = f
    if case == "collision":
        (p["root"] / f["output"]).write_bytes(b"unrelated")
    elif case == "extension":
        f["output"] = "images/renamed.jpg"
    elif case == "missing":
        (p["root"] / f["original_image"]).unlink()
    else:
        f["resize"] = {"target_dpi": 300, "width_mm": 80}
    save_registry(p)
    plan = publish_replacements(p)
    assert plan["counts"] == {("invalid" if case in ("collision", "extension") else "missing"): 1}
    assert not plan["archives"]


def test_rename_only_shared_original_stages_without_archival(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    a = {"type": "picture", "original_image": "images/a.png", "output": "images/part1.png"}
    b = {**a, "output": "images/part2.png"}
    p["figures"] = {"a": a, "b": b}
    save_registry(p)
    plan = publish_replacements(p)
    assert plan["counts"] == {"ready": 2}
    assert not plan["archives"] and not plan["registry_changes"]
    publish_replacements(p, reviewed_plan=plan, apply=True)
    for name in ("a.png", "part1.png", "part2.png"):
        assert (p["root"] / "images" / name).read_bytes() == b"old"


def test_rename_only_rollback(tmp_path, monkeypatch):
    from thesis_tools import publish_replace as module
    p = replacement_fixture(tmp_path)
    p["figures"]["a"] = {"type": "diagram", "original_image": "images/a.png",
                        "output": "images/renamed.png"}
    save_registry(p)
    plan = module.publish_replacements(p)
    before = p["figures_path"].read_bytes()
    scan = module._scan
    def fail(project):
        if (p["root"] / "images/renamed.png").exists():
            raise ValueError("simulated failure")
        return scan(project)
    monkeypatch.setattr(module, "_scan", fail)
    with pytest.raises(ValueError, match="simulated failure"):
        module.publish_replacements(p, reviewed_plan=plan, apply=True)
    assert (p["root"] / "images/a.png").read_bytes() == b"old"
    assert not (p["root"] / "images/renamed.png").exists()
    assert not (p["root"] / "images/gallery").exists()
    assert p["figures_path"].read_bytes() == before
    assert (p["root"] / "main.tex").read_text() == r"\includegraphics{images/a.png}" + "\n"


@pytest.mark.parametrize("kind", ["line", "picture", "diagram"])
@pytest.mark.parametrize("stage", [False, True])
def test_publish_overwrite_existing_alternate(tmp_path, kind, stage):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    root = p["root"]
    a = p["figures"]["a"]
    if kind != "line":
        a = {"type": kind, "original_image": "images/a.png"}
        p["figures"]["a"] = a
    a["output"] = "images/alternate.png"
    if stage:
        a["publication"] = "stage"
    save_registry(p)
    if kind == "line":
        rendered(p, a)
    dst = root / a["output"]
    dst.write_bytes(b"manually uploaded")
    tex = root / "main.tex"
    tex.write_text(r"\includegraphics{images/alternate.png}" + "\n")
    before = tex.read_bytes()
    assert publish_replacements(p)["counts"] != {"ready": 1}
    plan = publish_replacements(p, overwrite=True)
    assert plan["overwrite"] is True
    assert plan["counts"] == {"ready": 1}
    assert plan["items"][0]["action"] == "replace"
    assert len(plan["archives"]) == (0 if stage else 1)
    assert dst.read_bytes() == b"manually uploaded"
    result = publish_replacements(p, reviewed_plan=plan, apply=True)
    assert result["published_count"] == 1
    assert dst.read_bytes() == (b"new" if kind == "line" else b"old")
    assert tex.read_bytes() == before
    if stage:
        assert (root / "images/a.png").read_bytes() == b"old"
        assert not plan["registry_changes"]
    else:
        assert not (root / "images/a.png").exists()
        assert (root / "images/gallery/a.png").read_bytes() == b"old"


def test_overwrite_does_not_override_other_figure_ownership(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    a = p["figures"]["a"]
    a["output"] = "images/protected.png"
    p["figures"]["protected"] = {"type": "unclassified", "original_image": a["output"]}
    (p["root"] / a["output"]).write_bytes(b"protected")
    save_registry(p)
    rendered(p, a)
    plan = publish_replacements(p, overwrite=True)
    assert plan["counts"] == {"invalid": 1, "skipped": 1}
    assert not plan["archives"]


def test_overwrite_does_not_override_stale_artifact(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    (p["output"] / "images/a.png").write_bytes(b"tampered")
    assert publish_replacements(p, overwrite=True)["counts"] == {"stale": 1}


def test_overwrite_plan_rejects_changed_destination(tmp_path):
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    a = p["figures"]["a"]
    a["output"] = "images/alternate.png"
    save_registry(p)
    rendered(p, a)
    dst = p["root"] / a["output"]
    dst.write_bytes(b"manual")
    plan = publish_replacements(p, overwrite=True)
    dst.write_bytes(b"changed")
    with pytest.raises(ValueError, match="stale"):
        publish_replacements(p, reviewed_plan=plan, apply=True)
    assert dst.read_bytes() == b"changed"
    assert (p["root"] / "images/a.png").read_bytes() == b"old"


def test_overwrite_rollback_restores_both_original_and_destination(tmp_path, monkeypatch):
    from thesis_tools import publish_replace as module
    p = replacement_fixture(tmp_path)
    a = p["figures"]["a"]
    a["output"] = "images/alternate.png"
    save_registry(p)
    rendered(p, a)
    dst = p["root"] / a["output"]
    dst.write_bytes(b"manual")
    plan = module.publish_replacements(p, overwrite=True)
    scan = module._scan
    def fail(project):
        if dst.read_bytes() == b"new":
            raise ValueError("simulated failure")
        return scan(project)
    monkeypatch.setattr(module, "_scan", fail)
    with pytest.raises(ValueError, match="simulated"):
        module.publish_replacements(p, reviewed_plan=plan, apply=True)
    assert dst.read_bytes() == b"manual"
    assert (p["root"] / "images/a.png").read_bytes() == b"old"
    assert not (p["root"] / "images/gallery").exists()


def test_annotated_picture_publication_archives_original(tmp_path):
    import yaml
    from PIL import Image
    from thesis_tools.plotting import render
    from thesis_tools.publish_replace import publish_replacements
    p = replacement_fixture(tmp_path)
    root = p["root"]
    original = root / "images/a.png"
    Image.new("RGB", (200, 100), "white").save(original)
    old = original.read_bytes()
    p["figures"]["a"] = {"type": "picture", "original_image": "images/a.png",
                        "output": "images/a.png",
                        "annotations": {"background": {"dim": .5},
                        "regions": [{"type": "rectangle", "start": [.2,.2], "end": [.8,.8]}]}}
    save_registry(p)
    assert publish_replacements(p)["counts"] == {"stale": 1}
    rendered_path = render(p["figures"]["a"], p, overwrite=True)
    plan = publish_replacements(p)
    assert plan["counts"] == {"ready": 1}
    assert "source_kind" not in plan["items"][0]
    publish_replacements(p, reviewed_plan=plan, apply=True)
    assert (root / "images/gallery/a.png").read_bytes() == old
    assert original.read_bytes() == rendered_path.read_bytes()
    p["figures"] = yaml.safe_load(p["figures_path"].read_text())["figures"]
    render(p["figures"]["a"], p, overwrite=True)
    assert publish_replacements(p)["counts"] == {"unchanged": 1}
