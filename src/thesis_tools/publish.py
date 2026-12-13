"""Review and publish verified generated figures into a local thesis clone."""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import tempfile

from .gallery import _safe_path
from .inventory import EXTENSIONS, scan
from .provenance import fingerprint, manifest
from .static_images import IMAGE_TYPES, image_paths, is_rename_only
from .dataset_config import PLOT_TYPES


def _scan(project):
    root = Path(project["root"]).resolve()
    cfg = project["project"]
    dirs = cfg.get("image_directories", ["images"])
    return scan(root, dirs, cfg.get("main_tex")), scan(root, dirs, None)


def _signature(inventory):
    return (
        sorted((e["image"], r["tex"], r["line"], r["reference"])
               for e in inventory["images"] for r in e["references"]),
        sorted(json.dumps(r, sort_keys=True) for r in inventory["unresolved"]),
    )


def _output_name(figure):
    if figure.get("type") in IMAGE_TYPES:
        return figure.get("output", figure.get("original_image"))
    return figure.get("output")


def _declared_originals(figure):
    """Collect declared paths conservatively, even for an invalid definition."""
    original = figure.get("original_image")
    paths = [original] if isinstance(original, str) else []
    many = figure.get("original_images")
    if isinstance(many, list):
        paths.extend(p for p in many if isinstance(p, str))
    return list(dict.fromkeys(paths))


def _validate_originals(figure):
    original = figure.get("original_image")
    if original is not None and (not isinstance(original, str) or not original.strip()):
        raise ValueError("original_image must be a nonempty path string or null")
    if "original_images" in figure:
        many = figure["original_images"]
        if (original is not None or not isinstance(many, list) or not many
                or any(not isinstance(p, str) or not p.strip() for p in many)):
            raise ValueError("original_images must be a nonempty list of paths, without original_image")
        if len({str(Path(p)).casefold() for p in many}) != len(many):
            raise ValueError("original_images contains duplicate paths")
        if figure.get("type") in IMAGE_TYPES:
            raise ValueError("Static image rendering requires a single original_image")
    if figure.get("publication", "replace") not in ("replace", "stage"):
        raise ValueError("publication must be replace or stage")
    return _declared_originals(figure)


def _json_value(value):
    return json.loads(json.dumps(value, allow_nan=False))


def _plan(project, ids, include_unreferenced, *, replacement=False, direct_static=False, overwrite=False):
    root = Path(project["root"]).resolve()
    generated = Path(project["output"]).resolve()
    if generated == root or generated.is_relative_to(root) or root.is_relative_to(generated):
        raise ValueError("Generated and thesis directories must be disjoint")
    before = _scan(project)
    references = {}
    for inventory in before:
        for entry in inventory["images"]:
            if entry["references"]:
                references.setdefault(entry["image"], set()).update(
                    (r["tex"], r["line"], r["reference"]) for r in entry["references"])
    figures = project["figures"]
    selected = sorted(figures if ids is None else set(ids))
    if set(selected) - set(figures):
        raise ValueError("Unknown figure IDs: " + ", ".join(sorted(set(selected) - set(figures))))
    names = Counter(str(Path(name)).casefold() for f in figures.values()
                    if isinstance((name := _output_name(f)), str))
    originals = Counter(str(Path(p)).casefold() for f in figures.values()
                        for p in _declared_originals(f))
    original_owners = {}
    for key, f in figures.items():
        for p in _declared_originals(f):
            original_owners.setdefault(str(Path(p)).casefold(), set()).add(key)
    dirs = [_safe_path(root, name) for name in project["project"].get("image_directories", ["images"])]
    items = []
    for key in selected:
        figure = figures[key]
        original = figure.get("original_image")
        name = _output_name(figure)
        paths = _declared_originals(figure)
        split = any(originals[str(Path(p)).casefold()] > 1 for p in paths)
        manual = split or "original_images" in figure or figure.get("publication") == "stage" or not paths
        row = {"figure_id": key, "original_image": original, "destination": name,
               "split": split}
        if "original_images" in figure:
            row["original_images"] = figure["original_images"]
        if replacement:
            row["publication"] = "stage" if manual else "replace"
        items.append(row)
        def skip(status, reason):
            row.update(status=status, reason=reason)
        if figure.get("type") in ("unclassified", "static"):
            skip("skipped", "not a renderable definition")
            continue
        if figure.get("type") not in PLOT_TYPES | IMAGE_TYPES | {"python", "multipanel"}:
            skip("invalid", "unsupported figure type")
            continue
        try:
            paths = _validate_originals(figure)
            if not isinstance(name, str) or (not paths and not replacement):
                raise ValueError("figure requires original_image and an output path")
            source = _safe_path(generated, name)
            destination = _safe_path(root, name)
            for p in paths:
                _safe_path(root, p)
            if original_owners.get(str(Path(name)).casefold(), set()) - {key}:
                raise ValueError("destination is owned by another configured or unconfigured figure")
            if manual and str(Path(name)).casefold() in {str(Path(p)).casefold() for p in paths}:
                raise ValueError("split or staged output would overwrite an original")
            if name != str(Path(name)) or destination.suffix.lower() not in EXTENSIONS:
                raise ValueError("noncanonical or unsupported output path")
            if not any(destination.is_relative_to(d) and destination != d for d in dirs):
                raise ValueError("destination is outside configured image directories")
            if ".git" in destination.relative_to(root).parts:
                raise ValueError("Git metadata is not a publish destination")
            if names[str(Path(name)).casefold()] != 1:
                raise ValueError("duplicate configured output path (case-insensitive)")
            if destination.parent.exists():
                if any(p.name.casefold() == destination.name.casefold() and p != destination
                       for p in destination.parent.iterdir()):
                    raise ValueError("case-insensitive destination collision")
            if destination.exists() and not destination.is_file():
                raise ValueError("destination is not a regular file")
            row["references"] = [
                {"tex": t, "line": l, "reference": r} for t, l, r in sorted(references.get(name, set()))]
            row["original_references"] = [
                {"tex": t, "line": l, "reference": r}
                for t, l, r in sorted({ref for p in paths for ref in references.get(p, set())})]
            if not row["references"] and not (include_unreferenced and (row["original_references"] or replacement)):
                skip("deferred", "output not referenced; review split or alternate output manually")
                continue
            if row["split"] and name == original:
                skip("invalid", "split output would overwrite the combined original")
                continue
            if direct_static and is_rename_only(figure):
                # No render artifact is required for an explicitly unmodified
                # static image. The reviewed source checksum is authoritative.
                original_path, _ = image_paths(figure, project)
                if not original_path.is_file():
                    skip("missing", "original image missing; check its configured path")
                    continue
                digest = fingerprint(original_path)
                old_digest = fingerprint(destination) if destination.is_file() else None
                row.update(source=str(original_path), source_kind="original",
                           output_sha256=digest, destination_sha256=old_digest)
                if old_digest == digest:
                    skip("unchanged", "destination already contains identical original bytes")
                elif old_digest is not None and not overwrite:
                    skip("invalid", "rename-only destination already exists with different bytes")
                else:
                    row.update(status="ready", action="replace" if old_digest is not None else "create")
                continue
            if not source.is_file():
                skip("missing", "generated output missing")
                continue
            meta = _safe_path(generated, name + ".json")
            if not meta.is_file():
                skip("stale", "render manifest missing")
                continue
            record = json.loads(meta.read_text(encoding="utf-8"))
            digest = fingerprint(source)
            old_digest = fingerprint(destination) if destination.is_file() else None
            row.update(source=str(source), output_sha256=digest, destination_sha256=old_digest,
                       manifest_sha256=fingerprint(meta))
            if (record.get("schema_version") != 1 or record.get("output") != source.name
                    or record.get("output_sha256") != digest
                    or record.get("figure") != _json_value(figure)
                    or record.get("global_style") != _json_value(project["style"])):
                skip("stale", "manifest does not match output, figure configuration or global style")
                continue
            # A static image may already have been published over its input.
            # Do not repeatedly resize or flag that identical destination as stale.
            if figure.get("type") in IMAGE_TYPES and name == original and old_digest == digest:
                skip("unchanged", "destination already contains verified output bytes")
                continue
            current = manifest(figure, project, source)
            if record.get("sources") != _json_value(current["sources"]):
                skip("stale", "declared source files or dependencies changed")
                continue
            if old_digest == digest:
                skip("unchanged", "destination already contains verified output bytes")
            elif old_digest is not None and not row["references"] and name != original and not replacement:
                skip("invalid", "refusing to overwrite an unrelated unreferenced destination")
            else:
                row.update(status="ready", action="replace" if old_digest is not None else "create")
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            skip("invalid", str(exc))
    unresolved = [json.loads(v) for v in sorted(set(
        json.dumps(r, sort_keys=True) for inv in before for r in inv["unresolved"]))]
    return {"schema_version": 1, "root": str(root), "generated": str(generated),
            "figure_ids": selected, "include_unreferenced": include_unreferenced,
            "items": items, "counts": dict(sorted(Counter(r["status"] for r in items).items())),
            "unresolved": unresolved, "blocked": bool(unresolved)}, before


def _stage_new_plan(project, ids):
    """Select only new verified output files, never replace an existing image."""
    plan, before = _plan(project, ids, True, replacement=True)
    root = Path(plan["root"])
    gallery = _safe_path(root, "images/gallery")
    owners = {}
    for key, figure in project["figures"].items():
        for name in [*_declared_originals(figure), _output_name(figure)]:
            if isinstance(name, str):
                owners.setdefault(str(Path(name)).casefold(), set()).add(key)
    for row in plan["items"]:
        if row["status"] != "ready":
            continue
        name = row["destination"]
        if _safe_path(root, name).is_relative_to(gallery):
            status, reason = "invalid", "gallery cannot be a staging destination"
        elif owners.get(str(Path(name)).casefold(), set()) - {row["figure_id"]}:
            status, reason = "invalid", "destination belongs to another figure definition"
        elif row["destination_sha256"] is not None:
            status, reason = "deferred", "stage-new never overwrites existing files"
        else:
            row["note"] = "new output only; original images and LaTeX remain unchanged"
            continue
        row.update(status=status, reason=reason)
        row.pop("action", None)
    plan.update(mode="stage-new", counts=dict(sorted(Counter(
        r["status"] for r in plan["items"]).items())))
    return plan, before


def publish(project, *, ids=None, include_unreferenced=False, stage_new=False,
            reviewed_plan=None, apply=False, allow_unresolved=False):
    """Only ready entries are copied; a reviewed plan is mandatory for writes."""
    if apply:
        if not isinstance(reviewed_plan, dict):
            raise ValueError("A reviewed publish plan is required")
        ids = reviewed_plan["figure_ids"]
        include_unreferenced = reviewed_plan["include_unreferenced"]
        stage_new = reviewed_plan.get("mode") == "stage-new"
    if stage_new:
        plan, before = _stage_new_plan(project, ids)
    else:
        plan, before = _plan(project, ids, include_unreferenced)
    if not apply:
        return plan
    if reviewed_plan != plan:
        raise ValueError("Reviewed publish plan is stale; generate and review a new plan")
    if plan["blocked"] and not allow_unresolved:
        raise ValueError("Unresolved LaTeX references: review before using --allow-unresolved")
    root = Path(plan["root"])
    generated = Path(plan["generated"])
    completed = []
    created_dirs = []
    # Backups live outside the thesis tree; temporary writes are atomic siblings.
    def replace(src, dst, *, exclusive=False):
        fd, tmp_name = tempfile.mkstemp(dir=dst.parent, prefix=".publish-")
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            shutil.copyfile(src, tmp)
            os.chmod(tmp, (dst.stat().st_mode if dst.exists() else src.stat().st_mode) & 0o777)
            if exclusive:
                # A concurrent creation must not turn staging into overwrite.
                os.link(tmp, dst)
            else:
                os.replace(tmp, dst)
        finally:
            tmp.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="thesis-publish-") as temp:
        backups = Path(temp)
        try:
            for index, row in enumerate(plan["items"]):
                if row["status"] != "ready":
                    continue
                dst = _safe_path(root, row["destination"])
                src = _safe_path(generated, row["destination"])
                meta = _safe_path(generated, row["destination"] + ".json")
                old = fingerprint(dst) if dst.is_file() else None
                if (old != row["destination_sha256"] or fingerprint(src) != row["output_sha256"]
                        or fingerprint(meta) != row["manifest_sha256"]):
                    raise ValueError("Publish input changed: " + row["destination"])
                missing = []
                parent = dst.parent
                while not parent.exists():
                    missing.append(parent)
                    parent = parent.parent
                for directory in reversed(missing):
                    directory.mkdir()
                    created_dirs.append(directory)
                backup = None
                if old is not None:
                    backup = backups / str(index)
                    shutil.copy2(dst, backup)
                replace(src, dst, exclusive=stage_new)
                completed.append((dst, backup))
                if fingerprint(dst) != row["output_sha256"]:
                    raise ValueError("Published bytes failed checksum verification")
            after = _scan(project)
            if any(_signature(a) != _signature(b) for a, b in zip(before, after)):
                raise ValueError("LaTeX reference resolution changed during publication")
        except BaseException as exc:
            failures = []
            for dst, backup in reversed(completed):
                try:
                    if backup is None:
                        dst.unlink()
                    else:
                        replace(backup, dst)
                except OSError as err:
                    failures.append(str(err))
            for directory in reversed(created_dirs):
                try:
                    directory.rmdir()
                except OSError as err:
                    failures.append(str(err))
            if failures:
                # The original clone remains under Git; report incomplete rollback.
                raise RuntimeError("Publish rollback incomplete: " + "; ".join(failures)) from exc
            raise
    return {**plan, "applied": True, "published_count": len(completed)}
