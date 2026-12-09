from pathlib import Path
import pytest
from thesis_tools.gallery import relocate_unused


def project(tmp_path):
    for folder in ("images/chapter_01", "images/chapter_02", "images/gallery"):
        (tmp_path / folder).mkdir(parents=True)
    for name in ("chapter_01/used.png", "chapter_01/old.png", "chapter_02/old.png",
                 "chapter_02/draft.png", "gallery/already.png"):
        (tmp_path / "images" / name).write_bytes(name.encode())
    (tmp_path / "main.tex").write_text(r"\includegraphics{images/chapter_01/used.png}")
    (tmp_path / "draft.tex").write_text(r"\includegraphics{images/chapter_02/draft.png}")
    return {"root": tmp_path, "project": {"main_tex": "main.tex", "image_directories": ["images"]},
            "figures": {"old": {"original_image": "images/chapter_01/old.png"}}}


def test_dry_run_apply_and_idempotence(tmp_path):
    p = project(tmp_path)
    plan = relocate_unused(p)
    assert plan["move_count"] == 2
    assert not plan["blocked"]
    assert plan["protected_by_other_tex"] == ["images/chapter_02/draft.png"]
    assert plan["moves"][0]["figure_ids"] == ["old"]
    assert (tmp_path / plan["moves"][0]["source"]).is_file()
    result = relocate_unused(p, apply=True)
    assert result["moves"] == plan["moves"]
    for move in result["moves"]:
        assert not (tmp_path / move["source"]).exists()
        assert (tmp_path / move["destination"]).read_bytes() == move["source"].removeprefix("images/").encode()
    assert len({m["destination"] for m in result["moves"]}) == 2
    assert relocate_unused(p)["move_count"] == 0
    assert (tmp_path / "images/chapter_01/used.png").is_file()
    assert (tmp_path / "images/chapter_02/draft.png").is_file()


def test_saved_inventory_revalidated(tmp_path):
    p = project(tmp_path)
    inventory = {"images": [{"image": "images/chapter_01/used.png", "usage": "unused"},
                            {"image": "images/chapter_02/old.png", "usage": "unused"}]}
    plan = relocate_unused(p, inventory=inventory)
    assert [m["source"] for m in plan["moves"]] == ["images/chapter_02/old.png"]


def test_unresolved_blocks_apply(tmp_path):
    p = project(tmp_path)
    (tmp_path / "main.tex").write_text(r"\includegraphics{missing.png}")
    assert relocate_unused(p)["blocked"]
    with pytest.raises(ValueError, match="Unresolved"):
        relocate_unused(p, apply=True)
    assert (tmp_path / "images/chapter_01/old.png").exists()


def test_existing_destination_not_overwritten(tmp_path):
    p = project(tmp_path)
    dst = tmp_path / "images/gallery/old.png"
    dst.write_bytes(b"existing")
    result = relocate_unused(p, apply=True)
    assert dst.read_bytes() == b"existing"
    assert all(m["destination"] != "images/gallery/old.png" for m in result["moves"])


def test_rollback_on_failure(tmp_path, monkeypatch):
    from thesis_tools import gallery
    p = project(tmp_path)
    real_link = gallery.os.link
    calls = 0
    def fail_second(src, dst):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated failure")
        return real_link(src, dst)
    monkeypatch.setattr(gallery.os, "link", fail_second)
    with pytest.raises(OSError, match="simulated"):
        relocate_unused(p, apply=True)
    assert (tmp_path / "images/chapter_01/old.png").is_file()
    assert (tmp_path / "images/chapter_02/old.png").is_file()
    assert sorted(x.name for x in (tmp_path / "images/gallery").iterdir()) == ["already.png"]
