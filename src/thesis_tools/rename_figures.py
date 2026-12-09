"""Plan and apply portable image names and their literal LaTeX references."""
from pathlib import Path
from hashlib import sha256
import json
import os
import re
import tempfile
import unicodedata
import yaml
from copy import deepcopy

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


def _registry_plan(project, mapping, explicit_sources=()):
    """Update existing definitions, never rediscover or reset scientific settings."""
    path = project.get("figures_path")
    if path is None:
        if any(f.get("original_image") in mapping for f in project.get("figures", {}).values()):
            raise ValueError("Figure registry path required to synchronize affected definitions")
        return None, None
    path = Path(path).absolute()
    if not path.exists():
        return None, None
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Unsafe figure registry path: {path}")
    original = path.read_bytes()
    definitions = yaml.safe_load(original)
    if definitions is None and not original.strip():
        return None, None
    if not isinstance(definitions, dict) or not isinstance(definitions.get("figures"), dict):
        raise ValueError("Invalid figure registry")
    figures = definitions["figures"]
    if figures != project["figures"]:
        raise ValueError("Figure registry changed since project loading")
    affected = {key for key, f in figures.items() if f.get("original_image") in mapping}
    if not affected:
        return None, None
    counts = {}
    for figure in figures.values():
        image = figure.get("original_image")
        counts[image] = counts.get(image, 0) + 1
    occupied = {str(key).casefold() for key in figures if key not in affected}
    new_ids = {}
    updates = {}
    def normalized_id(key):
        stem = unicodedata.normalize("NFKD", key).encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", "_", stem).strip("_") or "figure"
    for key in sorted(affected, key=lambda k: (normalized_id(k) != k, k)):
        old = figures[key]["original_image"]
        new = mapping[old]
        base = normalized_id(key)
        # Only replace an inventory-derived ID; preserve manually named parts.
        if base == normalized_id(str(Path(old).with_suffix(""))):
            base = normalized_id(str(Path(new).with_suffix("")))
        new_id = base
        if new_id.casefold() in occupied:
            suffix = sha256((new + "\0" + key).encode()).hexdigest()[:10]
            new_id = f"{base}_{suffix}"
            while new_id.casefold() in occupied:
                new_id += "_"
        occupied.add(new_id.casefold())
        new_ids[key] = new_id
        definition = deepcopy(figures[key])
        definition["original_image"] = new
        old_output = definition.get("output")
        # Follow the image rename only when output used the old image stem.
        # Preserve its format, including PNG-to-PDF rendering definitions.
        if isinstance(old_output, str):
            out = Path(old_output)
            # An explicit rename is authoritative for a single definition
            # whose output belongs to the same image directory. Split outputs
            # keep their independently chosen names and rendering formats.
            follow_override = (old in explicit_sources and counts[old] == 1
                               and out.parent == Path(old).parent and bool(out.suffix))
            if follow_override or out.with_suffix("") == Path(old).with_suffix(""):
                definition["output"] = str(Path(new).with_suffix(out.suffix.lower()))
            elif out.suffix:
                definition["output"] = str(out.with_name(portable_name(out)))
        updates[key] = definition
    result = {new_ids.get(k, k): updates.get(k, v) for k, v in figures.items()}
    # A pre-existing shared output is not introduced by this operation. Reject
    # newly introduced collisions, including case-insensitive collisions.
    outputs = {}
    for key, f in result.items():
        name = f.get("output")
        if isinstance(name, str):
            outputs.setdefault(name.casefold(), []).append(key)
    for name, keys in outputs.items():
        if len(keys) > 1 and any(updates[k].get("output") != figures[k].get("output")
                                 for k in affected if new_ids[k] in keys):
            raise ValueError(f"Renamed figure output collision: {name}")
    new_definitions = {**definitions, "figures": result}
    # Edit only scalar keys and fields in the original YAML/JSON text. This
    # retains comments, formatting and exact scientific parameter spellings.
    text = original.decode("utf-8")
    node = yaml.compose(text, Loader=yaml.SafeLoader)
    figure_node = next(v for k, v in node.value if k.value == "figures")
    spans = []
    def replace_scalar(node, value):
        if not isinstance(node, yaml.ScalarNode) or node.start_mark.index >= node.end_mark.index:
            raise ValueError("Unsupported registry scalar; expand YAML aliases before renaming")
        # JSON string quoting is valid YAML and JSON, including flow mappings.
        spans.append((node.start_mark.index, node.end_mark.index, json.dumps(value, ensure_ascii=False)))
    for key_node, value_node in figure_node.value:
        key = key_node.value
        if key not in affected:
            continue
        if new_ids[key] != key:
            replace_scalar(key_node, new_ids[key])
        for field_node, field_value in value_node.value:
            field = field_node.value
            if field in ("original_image", "output") and updates[key].get(field) != figures[key].get(field):
                replace_scalar(field_value, updates[key][field])
    ordered = sorted(spans)
    if any(a[1] > b[0] for a, b in zip(ordered, ordered[1:])):
        raise ValueError("Overlapping YAML edits; expand shared aliases before renaming")
    for start, end, value in reversed(ordered):
        text = text[:start] + value + text[end:]
    if yaml.safe_load(text) != new_definitions:
        raise ValueError("Registry rewrite did not preserve existing definitions; expand aliases or merge keys")
    changes = [{"old_id": key, "new_id": new_ids[key],
                "original_image": {"old": figures[key]["original_image"], "new": updates[key]["original_image"]},
                "output": {"old": figures[key].get("output"), "new": updates[key].get("output")}}
               for key in sorted(affected)]
    return {"path": str(path), "sha256": sha256(original).hexdigest(),
            "changes": changes}, (path, original, text.encode("utf-8"))


def _plan(project, scope, destinations=None, prefer_output_names=False):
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
    if destinations is None:
        destinations = {}
    if not isinstance(destinations, dict):
        raise ValueError("Custom destinations must be a JSON object mapping source paths to destination paths")
    invalid = sorted(set(destinations) - set(selected))
    if invalid:
        from difflib import get_close_matches
        details = []
        for name in invalid:
            if name in entries:
                details.append(f"{name}: unused image; use --scope all or remove this override")
                continue
            basename = Path(name).name.casefold()
            matches = sorted(p for p in entries if Path(p).name.casefold() == basename)
            if not matches:
                matches = get_close_matches(name, sorted(entries), n=3, cutoff=0.65)
            hint = f"; possible matches: {', '.join(matches)}" if matches else ""
            details.append(f"{name}: not found in scanned image inventory{hint}")
        raise ValueError("Invalid custom destination sources:\n  " + "\n  ".join(details))
    moves = []
    suggestions = []
    for name in selected:
        src = _safe_path(root, name)
        target = portable_name(src)
        matching = [f for f in project.get("figures", {}).values() if f.get("original_image") == name]
        suggested = None
        if len(matching) == 1 and isinstance(matching[0].get("output"), str):
            out = Path(matching[0]["output"])
            if out.parent == Path(name).parent and out.suffix:
                suggested = str(Path(name).with_name(portable_name(out.with_suffix(src.suffix))))
                if suggested != str(Path(name).with_name(target)):
                    suggestions.append({"source": name, "destination": suggested})
        explicit = name in destinations
        if explicit:
            dest = destinations[name]
            if not isinstance(dest, str):
                raise ValueError("Custom destination must be a path string")
            dst = _safe_path(root, dest)
            if dst.parent != src.parent or dst.suffix != src.suffix.lower() or portable_name(dst) != dst.name:
                raise ValueError(f"Custom destination must be a portable filename in the same directory and format: {dest}")
            target = dst.name
        elif prefer_output_names and suggested:
            target = Path(suggested).name
        if target == src.name:
            continue
        if not src.is_file():
            raise ValueError(f"Missing image: {name}")
        # Preserve already portable names and reserve every existing sibling.
        occupied = {p.name.casefold() for p in src.parent.iterdir() if p != src}
        occupied.update(Path(m["destination"]).name.casefold() for m in moves
                        if Path(m["destination"]).parent == Path(name).parent)
        if target.casefold() in occupied:
            if explicit:
                raise ValueError(f"Custom destination collision: {name} -> {target}")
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
    registry, registry_edit = _registry_plan(project, mapping, destinations)
    result = {"schema_version": 5, "scope": scope, "used_images": sorted(used),
              "custom_destinations": destinations, "prefer_output_names": prefer_output_names,
              "output_name_suggestions": suggestions,
              "rename_count": len(moves), "renames": moves, "tex_changes": changes,
              "unresolved": unresolved, "blocked": bool(unresolved),
              "registry_changes": registry}
    return result, replacements, (active, all_tex), registry_edit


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


def rename_figures(project, *, scope="used", reviewed_plan=None, apply=False, allow_unresolved=False,
                   destinations=None, prefer_output_names=False):
    if scope not in ("used", "all"):
        raise ValueError("Invalid rename scope")
    root = Path(project["root"]).resolve()
    if apply and isinstance(reviewed_plan, dict):
        destinations = reviewed_plan.get("custom_destinations")
        prefer_output_names = reviewed_plan.get("prefer_output_names", False)
    plan, replacements, before, registry_edit = _plan(project, scope, destinations, prefer_output_names)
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
        if registry_edit is not None:
            path, original, updated = registry_edit
            if path.resolve() != path or path.read_bytes() != original:
                raise ValueError("Figure registry changed since planning")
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
