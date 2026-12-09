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


def test_registry_synchronization(tmp_path):
    import yaml
    p = project(tmp_path)
    registry = tmp_path / "figures.yaml"
    registry.write_text(
        "schema_version: 1\nfigures:\n"
        "  images_ADC_Gain_2: # keep this comment\n"
        "    original_image: 'images/ADC:Gain.2.PNG'\n"
        "    output: 'images/ADC:Gain.2.pdf'\n"
        "    type: line\n"
        "    source_defaults: {format: python, script: iv.py, scale: {y: -1e6}}\n"
        "    datasets: [{source: {file: RAW.txt}}]\n"
        "  untouched: {original_image: images/Unused.JPG, output: other.pdf}\n")
    p["figures_path"] = registry
    p["figures"] = yaml.safe_load(registry.read_text())["figures"]
    before = registry.read_bytes()
    plan = rename_figures(p)
    change = plan["registry_changes"]["changes"][0]
    assert change["new_id"].startswith("images_adc_gain_2")
    assert change["output"]["new"].endswith(".pdf")
    assert registry.read_bytes() == before
    rename_figures(p, reviewed_plan=plan, apply=True)
    after = yaml.safe_load(registry.read_text())["figures"]
    expected = dict(p["figures"]["images_ADC_Gain_2"])
    expected["original_image"] = change["original_image"]["new"]
    expected["output"] = change["output"]["new"]
    assert after[change["new_id"]] == expected
    assert after["untouched"] == p["figures"]["untouched"]
    assert "# keep this comment" in registry.read_text()
    assert "y: -1e6" in registry.read_text()


def test_registry_stale(tmp_path):
    import yaml
    p = project(tmp_path)
    registry = tmp_path / "figures.yaml"
    registry.write_text("schema_version: 1\nfigures:\n  old: {original_image: 'images/ADC:Gain.2.PNG'}\n")
    p["figures_path"] = registry
    p["figures"] = yaml.safe_load(registry.read_text())["figures"]
    plan = rename_figures(p)
    with registry.open("a") as stream:
        stream.write("# changed\n")
    with pytest.raises(ValueError, match="stale"):
        rename_figures(p, reviewed_plan=plan, apply=True)
    assert (tmp_path / "images/ADC:Gain.2.PNG").exists()


def test_registry_rollback(tmp_path, monkeypatch):
    import importlib
    import yaml
    module = importlib.import_module("thesis_tools.rename_figures")
    p = project(tmp_path)
    registry = tmp_path / "figures.yaml"
    registry.write_text("schema_version: 1\nfigures:\n  old: {original_image: 'images/ADC:Gain.2.PNG'}\n")
    p["figures_path"] = registry
    p["figures"] = yaml.safe_load(registry.read_text())["figures"]
    before = registry.read_bytes()
    main = (tmp_path / "main.tex").read_bytes()
    plan = rename_figures(p)
    scan = module._scan
    calls = 0
    def fail_after(project):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ValueError("simulated post-rename failure")
        return scan(project)
    monkeypatch.setattr(module, "_scan", fail_after)
    with pytest.raises(ValueError, match="simulated"):
        rename_figures(p, reviewed_plan=plan, apply=True)
    assert registry.read_bytes() == before
    assert (tmp_path / "main.tex").read_bytes() == main
    assert (tmp_path / "images/ADC:Gain.2.PNG").read_bytes() == b"image"


def test_duplicate_registry_ids_preserved(tmp_path):
    import yaml
    p = project(tmp_path)
    registry = tmp_path / "figures.yaml"
    registry.write_text("schema_version: 1\nfigures:\n  a: {original_image: 'images/ADC:Gain.2.PNG', output: a.pdf}\n  b: {original_image: 'images/ADC:Gain.2.PNG', output: b.pdf}\n")
    p["figures_path"] = registry
    p["figures"] = yaml.safe_load(registry.read_text())["figures"]
    plan = rename_figures(p)
    changes = plan["registry_changes"]["changes"]
    assert len({c["new_id"] for c in changes}) == 2
    rename_figures(p, reviewed_plan=plan, apply=True)
    after = yaml.safe_load(registry.read_text())["figures"]
    assert {f["output"] for f in after.values()} == {"a.pdf", "b.pdf"}


def test_split_custom_ids_and_outputs(tmp_path):
    import yaml
    p = project(tmp_path)
    registry = tmp_path / "figures.yaml"
    registry.write_text(
        "schema_version: 1\nfigures:\n"
        "  Custom_N: {original_image: 'images/ADC:Gain.2.PNG', output: 'images/ADC.N.PNG', type: line}\n"
        "  Different_P: {original_image: 'images/ADC:Gain.2.PNG', output: 'images/ADC.P.PNG', type: scatter}\n")
    p["figures_path"] = registry
    p["figures"] = yaml.safe_load(registry.read_text())["figures"]
    plan = rename_figures(p)
    rename_figures(p, reviewed_plan=plan, apply=True)
    after = yaml.safe_load(registry.read_text())["figures"]
    assert set(after) == {"custom_n", "different_p"}
    assert after["custom_n"]["output"] == "images/adc_n.png"
    assert after["different_p"]["output"] == "images/adc_p.png"
    assert after["custom_n"]["original_image"] == after["different_p"]["original_image"]
    assert after["custom_n"]["type"] == "line"
    assert after["different_p"]["type"] == "scatter"


def test_custom_destination_preserves_existing_output_and_updates_id(tmp_path):
    import yaml
    p = project(tmp_path)
    registry = tmp_path / "figures.yaml"
    registry.write_text(
        "schema_version: 1\nfigures:\n"
        "  images_ADC_Gain_2: {original_image: 'images/ADC:Gain.2.PNG', output: images/adc_comparison.png, type: line}\n")
    p["figures_path"] = registry
    p["figures"] = yaml.safe_load(registry.read_text())["figures"]
    plan = rename_figures(p, destinations={"images/ADC:Gain.2.PNG": "images/adc_comparison.png"})
    assert plan["registry_changes"]["changes"][0]["new_id"] == "images_adc_comparison"
    rename_figures(p, reviewed_plan=plan, apply=True)
    after = yaml.safe_load(registry.read_text())["figures"]
    assert after["images_adc_comparison"]["original_image"] == "images/adc_comparison.png"
    assert after["images_adc_comparison"]["output"] == "images/adc_comparison.png"
    assert "images/adc_comparison.png" in (tmp_path / "main.tex").read_text()


def test_custom_destination_collision(tmp_path):
    p = project(tmp_path)
    with pytest.raises(ValueError, match="collision"):
        rename_figures(p, destinations={"images/ADC:Gain.2.PNG": "images/adc_gain_2.png"})


def test_prefer_output_names(tmp_path):
    import yaml
    p = project(tmp_path)
    registry = tmp_path / "figures.yaml"
    registry.write_text("schema_version: 1\nfigures:\n  old: {original_image: 'images/ADC:Gain.2.PNG', output: images/improved.pdf}\n")
    p["figures_path"] = registry
    p["figures"] = yaml.safe_load(registry.read_text())["figures"]
    plan = rename_figures(p, prefer_output_names=True)
    assert plan["renames"][0]["destination"] == "images/improved.png"
    rename_figures(p, reviewed_plan=plan, apply=True)
    assert (tmp_path / "images/improved.png").exists()


def test_override_source_diagnostics(tmp_path):
    p = project(tmp_path)
    with pytest.raises(ValueError) as error:
        rename_figures(p, destinations={
            "images/Unused.JPG": "images/unused.jpg",
            "images/adc:gain.2.png": "images/gain.png",
        })
    message = str(error.value)
    assert "images/Unused.JPG: unused image; use --scope all" in message
    assert "images/adc:gain.2.png: not found" in message
    assert "possible matches: images/ADC:Gain.2.PNG" in message
    plan = rename_figures(p, scope="all", destinations={
        "images/Unused.JPG": "images/unused.jpg",
    })
    assert any(m["destination"] == "images/unused.jpg" for m in plan["renames"])


def test_override_moved_to_gallery_hint(tmp_path):
    p = project(tmp_path)
    (tmp_path / "images/gallery").mkdir()
    (tmp_path / "images/Unused.JPG").rename(tmp_path / "images/gallery/Unused.JPG")
    with pytest.raises(ValueError, match="possible matches: images/gallery/Unused.JPG"):
        rename_figures(p, destinations={"images/Unused.JPG": "images/unused.jpg"})


def test_explicit_override_updates_single_curated_output(tmp_path):
    import yaml
    p = project(tmp_path)
    registry = tmp_path / "figures.yaml"
    registry.write_text("schema_version: 1\nfigures:\n  old: {original_image: 'images/ADC:Gain.2.PNG', output: images/previous_name.pdf}\n")
    p["figures_path"] = registry
    p["figures"] = yaml.safe_load(registry.read_text())["figures"]
    plan = rename_figures(p, destinations={"images/ADC:Gain.2.PNG": "images/adc_gain.png"})
    assert plan["registry_changes"]["changes"][0]["output"]["new"] == "images/adc_gain.pdf"
    rename_figures(p, reviewed_plan=plan, apply=True)
    assert yaml.safe_load(registry.read_text())["figures"]["old"]["output"] == "images/adc_gain.pdf"


def test_explicit_override_preserves_split_outputs(tmp_path):
    import yaml
    p = project(tmp_path)
    registry = tmp_path / "figures.yaml"
    registry.write_text("schema_version: 1\nfigures:\n  part_a: {original_image: 'images/ADC:Gain.2.PNG', output: images/part_a.png}\n  part_b: {original_image: 'images/ADC:Gain.2.PNG', output: images/part_b.png}\n")
    p["figures_path"] = registry
    p["figures"] = yaml.safe_load(registry.read_text())["figures"]
    plan = rename_figures(p, destinations={"images/ADC:Gain.2.PNG": "images/adc_gain.png"})
    rename_figures(p, reviewed_plan=plan, apply=True)
    after = yaml.safe_load(registry.read_text())["figures"]
    assert {f["output"] for f in after.values()} == {"images/part_a.png", "images/part_b.png"}
    assert {f["original_image"] for f in after.values()} == {"images/adc_gain.png"}
