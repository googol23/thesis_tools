"""Plan and apply portable image names and their literal LaTeX references."""
from pathlib import Path
from hashlib import sha256
import json
import os
import re
import tempfile
import unicodedata

from .inventory import scan, GRAPHICS
from .gallery import _safe_path


def portable_name(path):
    path = Path(path)
    stem = unicodedata.normalize("NFKD", path.stem).encode("ascii", "ignore").decode().lower()
    stem = re.sub(r"[^a-z0-9_-]+", "_", stem).strip("_-") or "figure"
    return stem + path.suffix.lower()


def _signature(inv, mapping=None):
    mapping = mapping or {}
    return sorted((mapping.get(e["image"], e["image"]), r["tex"], r["line"])
                  for e in inv["images"] for r in e["references"])


def _unresolved(inv):
    return sorted(json.dumps(r, sort_keys=True) for r in inv["unresolved"])


def _scan(project):
    root = Path(project["root"]).resolve()
    cfg = project["project"]
    dirs = cfg.get("image_directories", ["images"])
    return scan(root, dirs, cfg.get("main_tex")), scan(root, dirs, None)


def _plan(project, scope):
    root = Path(project["root"]).resolve()
    active, all_tex = _scan(project)
    entries = {}
    refs = {}
    for inv in (active, all_tex):
        for e in inv["images"]:
            entries[e["image"]] = e
            for r in e["references"]:
                key = (r["tex"], r["line"], r["reference"])
                refs.setdefault(key, set()).add(e["image"])
    used = {name for names in refs.values() for name in names}
    selected = sorted(used if scope == "used" else entries)
    moves = []
    for name in selected:
        src = _safe_path(root, name)
        target = portable_name(src)
        if target == src.name:
            continue
        if not src.is_file():
            raise ValueError(f"Missing image: {name}")
        # Preserve already portable names and reserve every existing sibling.
        occupied = {p.name.casefold() for p in src.parent.iterdir() if p != src}
        occupied.update(Path(m["destination"]).name.casefold() for m in moves
                        if Path(m["destination"]).parent == Path(name).parent)
        if target.casefold() in occupied:
            stem, ext = Path(target).stem, Path(target).suffix
            suffix = sha256(name.encode()).hexdigest()[:10]
            target = f"{stem}_{suffix}{ext}"
            n = 1
            while target.casefold() in occupied:
                target = f"{stem}_{suffix}_{n}{ext}"
                n += 1
        moves.append({"source": name, "destination": str(Path(name).with_name(target)),
                      "sha256": sha256(src.read_bytes()).hexdigest(),
                      "figure_ids": [k for k, f in project.get("figures", {}).items()
                                     if f.get("original_image") == name]})
    mapping = {m["source"]: m["destination"] for m in moves}
    edits = {}
    for (tex, line, reference), names in refs.items():
        if not names.intersection(mapping):
            continue
        if len(names) != 1:
            raise ValueError(f"Ambiguous image reference: {tex}:{line}: {reference}")
        old = next(iter(names))
        # Explicit project-relative path avoids extension/search-path ambiguity.
        edits.setdefault(tex, {})[(line, reference)] = mapping[old]
    changes = []
    replacements = {}
    for tex, wanted in sorted(edits.items()):
        path = _safe_path(root, tex)
        original = path.read_bytes()
        content = original.decode("utf-8")
        # Mask comments without changing offsets, including CRLF line endings.
        masked = re.sub(r"(?<!\\)%[^\r\n]*", lambda m: " " * len(m[0]), content)
        spans = []
        seen = set()
        for match in GRAPHICS.finditer(masked):
            key = (masked.count("\n", 0, match.start()) + 1, match[1])
            if key in wanted:
                start, end = match.span(1)
                spans.append((start, end, wanted[key]))
                seen.add(key)
        if seen != set(wanted):
            raise ValueError(f"Could not locate all literal references in {tex}")
        updated = content
        for start, end, value in reversed(spans):
            updated = updated[:start] + value + updated[end:]
        replacements[tex] = (original, updated.encode("utf-8"))
        changes.append({"tex": tex, "sha256": sha256(original).hexdigest(),
                        "references": [{"line": line, "old": ref, "new": dest}
                                       for (line, ref), dest in sorted(wanted.items())]})
    unresolved = [json.loads(v) for v in sorted(set(_unresolved(active) + _unresolved(all_tex)))]
    result = {"schema_version": 1, "scope": scope, "used_images": sorted(used),
              "rename_count": len(moves), "renames": moves, "tex_changes": changes,
              "unresolved": unresolved, "blocked": bool(unresolved)}
    return result, replacements, (active, all_tex)


def _write(path, payload):
    """Replace a text file atomically, retaining its permission bits."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.chmod(tmp, path.stat().st_mode & 0o777)
        except BaseException:
            tmp.unlink()
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def rename_figures(project, *, scope="used", reviewed_plan=None, apply=False, allow_unresolved=False):
    if scope not in ("used", "all"):
        raise ValueError("Invalid rename scope")
    root = Path(project["root"]).resolve()
    plan, replacements, before = _plan(project, scope)
    if not apply:
        return plan
    if reviewed_plan != plan:
        raise ValueError("Reviewed plan missing or stale; regenerate and review the plan")
    if plan["blocked"] and not allow_unresolved:
        raise ValueError("Unresolved LaTeX references: review before using --allow-unresolved")
    mapping = {m["source"]: m["destination"] for m in plan["renames"]}
    completed = []
    edited = []
    try:
        for move in plan["renames"]:
            src = _safe_path(root, move["source"])
            dst = _safe_path(root, move["destination"])
            if sha256(src.read_bytes()).hexdigest() != move["sha256"]:
                raise ValueError(f"Image changed: {src}")
            # Stage through a unique sibling to support case-only renames.
            with tempfile.TemporaryDirectory(dir=src.parent) as temp:
                staged = Path(temp) / "image"
                os.link(src, staged)
                src.unlink()
                try:
                    os.link(staged, dst)
                except BaseException:
                    os.link(staged, src)
                    raise
            completed.append((src, dst))
        for tex, (original, updated) in replacements.items():
            path = _safe_path(root, tex)
            if path.read_bytes() != original:
                raise ValueError(f"LaTeX file changed: {tex}")
            _write(path, updated)
            edited.append((path, original))
        after = _scan(project)
        for old, new in zip(before, after):
            if _signature(old, mapping) != _signature(new) or _unresolved(old) != _unresolved(new):
                raise ValueError("LaTeX reference resolution changed unexpectedly")
    except BaseException as exc:
        failures = []
        for path, original in reversed(edited):
            try:
                _write(path, original)
            except OSError as err:
                failures.append(str(err))
        for src, dst in reversed(completed):
            try:
                with tempfile.TemporaryDirectory(dir=src.parent) as temp:
                    staged = Path(temp) / "image"
                    os.link(dst, staged)
                    dst.unlink()
                    try:
                        os.link(staged, src)
                    except BaseException:
                        os.link(staged, dst)
                        raise
            except OSError as err:
                failures.append(str(err))
        if failures:
            raise RuntimeError("Rename rollback incomplete: " + "; ".join(failures)) from exc
        raise
    return {**plan, "applied": True}
