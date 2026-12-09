"""Relocate inventory-unused images to a flat gallery, without overwriting."""
from pathlib import Path
from hashlib import sha256
import os

from .inventory import scan, EXTENSIONS


def _safe_path(root, name):
    rel = Path(name)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
        raise ValueError(f"Unsafe image path: {name}")
    path = root / rel
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f"Symlink or unsafe image path: {name}")
    return path


def relocate_unused(project, *, inventory=None, apply=False, allow_unresolved=False):
    """Plan from a fresh scan; optionally restrict candidates to a saved inventory."""
    root = Path(project["root"]).resolve()
    settings = project["project"]
    image_dirs = settings.get("image_directories", ["images"])
    gallery = _safe_path(root, "images/gallery")
    if gallery.exists() and not gallery.is_dir():
        raise ValueError("images/gallery is not a directory")
    # Also protect references in inactive chapters and other .tex files.
    active = scan(root, image_dirs, settings.get("main_tex"))
    all_tex = scan(root, image_dirs, None)
    unresolved = active["unresolved"] + all_tex["unresolved"]
    used = {e["image"] for inv in (active, all_tex) for e in inv["images"]
            if e["usage"] == "used"}
    candidates = {e["image"] for e in active["images"] if e["usage"] == "unused"}
    if inventory is not None:
        if not isinstance(inventory, dict) or not isinstance(inventory.get("images"), list):
            raise ValueError("Expected JSON inventory with an images list")
        candidates &= {e["image"] for e in inventory["images"] if e["usage"] == "unused"}
    protected = sorted(candidates & used)
    candidates -= used
    # Reserve case-insensitively to avoid collisions on other platforms.
    reserved = {p.name.casefold() for p in gallery.iterdir()} if gallery.exists() else set()
    moves = []
    for name in sorted(candidates):
        src = _safe_path(root, name)
        if src.is_relative_to(gallery):
            continue
        if not src.is_file() or src.suffix.lower() not in EXTENSIONS:
            raise ValueError(f"Invalid inventory image: {name}")
        filename = src.name
        if filename.casefold() in reserved:
            digest = sha256(name.encode()).hexdigest()[:12]
            filename = f"{src.stem}_{digest}{src.suffix}"
            counter = 1
            while filename.casefold() in reserved:
                filename = f"{src.stem}_{digest}_{counter}{src.suffix}"
                counter += 1
        reserved.add(filename.casefold())
        dst = gallery / filename
        ids = [key for key, figure in project.get("figures", {}).items()
               if figure.get("original_image") == name]
        moves.append({"source": name, "destination": dst.relative_to(root).as_posix(),
                      "figure_ids": ids})
    result = {"mode": "apply" if apply else "dry-run", "gallery": "images/gallery",
              "move_count": len(moves), "moves": moves,
              "protected_by_other_tex": protected,
              "unresolved": unresolved, "blocked": bool(unresolved and not allow_unresolved)}
    if not apply or not moves:
        return result
    if result["blocked"]:
        raise ValueError("Unresolved LaTeX references: review dry-run output before using --allow-unresolved")
    gallery.mkdir(parents=True, exist_ok=True)
    completed = []
    try:
        for move in moves:
            src = _safe_path(root, move["source"])
            dst = _safe_path(root, move["destination"])
            # Hard link + unlink is an exclusive, same-filesystem move.
            # Unlike rename, link refuses an existing destination.
            os.link(src, dst)
            try:
                src.unlink()
            except Exception:
                dst.unlink()
                raise
            completed.append((src, dst))
        after_active = scan(root, image_dirs, settings.get("main_tex"))
        after_all = scan(root, image_dirs, None)
        def signature(inv):
            return sorted((e["image"], r["tex"], r["line"], r["reference"])
                          for e in inv["images"] for r in e["references"])
        if signature(active) != signature(after_active) or signature(all_tex) != signature(after_all):
            raise ValueError("LaTeX reference resolution changed after relocation")
    except Exception as exc:
        failures = []
        for src, dst in reversed(completed):
            try:
                os.link(dst, src)
                dst.unlink()
            except OSError as rollback_error:
                failures.append(f"{dst} -> {src}: {rollback_error}")
        if failures:
            raise RuntimeError("Gallery rollback incomplete: " + "; ".join(failures)) from exc
        raise
    return result
