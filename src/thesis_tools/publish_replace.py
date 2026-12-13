"""Reviewed publication with archival of original images and literal TeX edits."""
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

import yaml

from .gallery import _safe_path
from .inventory import GRAPHICS
from .provenance import fingerprint
from .publish import _plan, _scan, _signature, _output_name, _declared_originals
from .rename_figures import _write


def _registry_edit(project, changes):
    """Patch original_image and implicit output only; preserve comments and IDs."""
    if not changes:
        return None, None
    if not project.get("figures_path"):
        raise ValueError("Figure registry path required to archive originals")
    path = Path(project["figures_path"]).absolute()
    if path.resolve() != path or not path.is_file():
        raise ValueError("Unsafe figure registry path")
    original = path.read_bytes()
    text = original.decode("utf-8")
    config = yaml.safe_load(text)
    if config["figures"] != project["figures"]:
        raise ValueError("Figure registry changed since loading")
    expected = deepcopy(config)
    root_node = yaml.compose(text, Loader=yaml.SafeLoader)
    figure_node = next(v for k, v in root_node.value if k.value == "figures")
    spans = []
    for key_node, node in figure_node.value:
        key = key_node.value
        if key not in changes:
            continue
        new, output = changes[key]
        fields = {k.value: v for k, v in node.value}
        field = fields.get("original_image")
        if not isinstance(field, yaml.ScalarNode):
            raise ValueError("Expand registry aliases before publication")
        spans.append((field.start_mark.index, field.end_mark.index, json.dumps(new, ensure_ascii=False)))
        expected["figures"][key]["original_image"] = new
        if "output" not in fields:
            expected["figures"][key]["output"] = output
            if node.flow_style:
                i = node.end_mark.index - 1
                spans.append((i, i, ', "output": ' + json.dumps(output, ensure_ascii=False)))
            else:
                first = node.value[0][0]
                i = first.start_mark.index
                newline = "\r\n" if "\r\n" in text else "\n"
                spans.append((i, i, "output: " + json.dumps(output, ensure_ascii=False)
                              + newline + " " * first.start_mark.column))
    ordered = sorted(spans)
    if any(a[1] > b[0] for a, b in zip(ordered, ordered[1:])):
        raise ValueError("Overlapping registry edits; expand aliases")
    for start, end, value in reversed(ordered):
        text = text[:start] + value + text[end:]
    if yaml.safe_load(text) != expected:
        raise ValueError("Registry rewrite did not preserve existing settings; expand aliases")
    summary = {"path": str(path), "sha256": sha256(original).hexdigest(),
               "changes": [{"figure_id": key, "original_image": new, "output": output}
                           for key, (new, output) in sorted(changes.items())]}
    return summary, (path, original, text.encode("utf-8"))


def _tex_edits(root, before, mapping):
    refs = defaultdict(set)
    for inv in before:
        for entry in inv["images"]:
            for r in entry["references"]:
                refs[(r["tex"], r["line"], r["reference"])].add(entry["image"])
    wanted = defaultdict(dict)
    for (tex, line, ref), names in refs.items():
        if names.intersection(mapping):
            if len(names) != 1:
                raise ValueError(f"Ambiguous LaTeX reference: {tex}:{line}: {ref}")
            wanted[tex][(line, ref)] = mapping[next(iter(names))]
    edits, summary = {}, []
    for tex, replacements in sorted(wanted.items()):
        path = _safe_path(root, tex)
        original = path.read_bytes()
        content = original.decode("utf-8")
        masked = re.sub(r"(?<!\\)%[^\r\n]*", lambda m: " " * len(m[0]), content)
        spans, seen = [], set()
        for match in GRAPHICS.finditer(masked):
            key = (masked.count("\n", 0, match.start()) + 1, match[1])
            if key in replacements:
                spans.append((*match.span(1), replacements[key]))
                seen.add(key)
        if seen != set(replacements):
            raise ValueError(f"Could not locate all literal references in {tex}")
        for start, end, value in reversed(spans):
            content = content[:start] + value + content[end:]
        edits[path] = (original, content.encode("utf-8"))
        summary.append({"tex": tex, "sha256": sha256(original).hexdigest(),
                        "references": [{"line": line, "old": ref, "new": dest}
                                       for (line, ref), dest in sorted(replacements.items())]})
    return summary, edits


def _expected_signature(inv, mapping):
    refs, unresolved = _signature(inv)
    return (sorted((mapping.get(image, image), tex, line, mapping.get(image, ref))
                   for image, tex, line, ref in refs), unresolved)


def _replacement_plan(project, ids, *, overwrite=False):
    plan, before = _plan(project, ids, True, replacement=True, direct_static=True,
                         overwrite=overwrite)
    root = Path(plan["root"])
    gallery = _safe_path(root, "images/gallery")
    if gallery.exists() and not gallery.is_dir():
        raise ValueError("images/gallery is not a directory")
    reserved = {p.name.casefold() for p in gallery.iterdir()} if gallery.exists() else set()
    figures = project["figures"]
    groups = defaultdict(list)
    owners = defaultdict(set)
    for key, f in figures.items():
        original = f.get("original_image")
        if isinstance(original, str):
            groups[original].append(key)
        for p in _declared_originals(f):
            owners[str(Path(p)).casefold()].add(key)
        name = _output_name(f)
        if isinstance(name, str):
            owners[name.casefold()].add(key)
    by_id = {r["figure_id"]: r for r in plan["items"]}
    archives, changes, mapping = [], {}, {}
    verified = {"ready", "unchanged"}

    def stop(row, reason, status="deferred"):
        row.update(status=status, reason=reason)
        row.pop("action", None)

    for row in plan["items"]:
        if row["status"] not in verified:
            continue
        name, original = row["destination"], row["original_image"]
        dst = _safe_path(root, name)
        if dst.is_relative_to(gallery):
            stop(row, "gallery cannot be a publication destination", "invalid")
            continue
        if owners[name.casefold()] - {row["figure_id"]}:
            stop(row, "destination is owned by another configured or unconfigured figure", "invalid")
            continue
        if row["publication"] == "stage":
            # Never archive originals or edit their references/registry, even
            # after the user has manually updated every LaTeX reference.
            if row["status"] == "ready" and row["destination_sha256"] is not None and not overwrite:
                stop(row, "manual staging does not overwrite differing existing destinations")
                continue
            row["note"] = "manual publication; originals, LaTeX and registry retained"
            continue
        archived = bool(original and _safe_path(root, original).is_relative_to(gallery))
        if archived and not _safe_path(root, original).is_file():
            stop(row, "archived original is missing", "invalid")
            continue
        if original and not archived and not _safe_path(root, original).is_file():
            stop(row, "original image is missing", "invalid")
            continue
        # A renamed or new destination cannot overwrite an unrelated file.
        if (row["destination_sha256"] is not None and row["destination_sha256"] != row["output_sha256"]
                and name != original and not archived and not overwrite):
            stop(row, "existing alternate destination differs; review ownership manually", "invalid")
            continue
        if original and not archived and name == original and len(groups[original]) > 1:
            stop(row, "shared original cannot be overwritten", "invalid")
            continue
        if not original and row["destination_sha256"] is not None and row["status"] == "ready":
            stop(row, "declare original_image before replacing an existing file", "invalid")
            continue
        if row["status"] == "ready" and not row["references"] and (not original or archived or not row["original_references"]):
            row["note"] = "output staged; add its LaTeX reference manually"

    for original, keys in sorted(groups.items()):
        src = _safe_path(root, original)
        if src.is_relative_to(gallery):
            continue
        rows = [by_id[k] for k in keys if k in by_id]
        if len(rows) != len(keys) or any(r["status"] not in verified for r in rows):
            # In particular, never rewrite or archive an original shared by
            # an unconfigured definition or a nonselected split part.
            for row in rows:
                if row["status"] in verified:
                    row["note"] = "shared original retained; not all definitions are verified and selected"
            continue
        if len(keys) > 1 or any(r["publication"] == "stage" for r in rows):
            continue
        row = rows[0]
        if row["status"] == "unchanged" and row["destination"] == original:
            continue
        if row["destination"] != original and row["original_references"]:
            mapping[original] = row["destination"]
        # Archive only if no unselected destination would be affected.
        if owners[original.casefold()] - set(keys):
            raise ValueError("Original also owned by another figure: " + original)
        filename = src.name
        if filename.casefold() in reserved:
            suffix = sha256(original.encode()).hexdigest()[:12]
            filename = f"{src.stem}_{suffix}{src.suffix}"
            n = 1
            while filename.casefold() in reserved:
                filename = f"{src.stem}_{suffix}_{n}{src.suffix}"
                n += 1
        reserved.add(filename.casefold())
        archive = (gallery / filename).relative_to(root).as_posix()
        archives.append({"source": original, "destination": archive,
                         "sha256": fingerprint(src), "figure_ids": keys})
        for row in rows:
            changes[row["figure_id"]] = (archive, row["destination"])
            row["archive"] = archive
            row["status"] = "ready"
            row["action"] = ("create" if row["destination_sha256"] is None else
                             "retain" if row["destination"] != original
                             and row["destination_sha256"] == row["output_sha256"] else "replace")
            row.pop("reason", None)
    tex_changes, tex_edits = _tex_edits(root, before, mapping)
    registry_changes, registry_edit = _registry_edit(project, changes)
    plan.update(schema_version=3, mode="replace-originals", archives=archives,
                tex_changes=tex_changes, registry_changes=registry_changes,
                counts=dict(sorted(Counter(r["status"] for r in plan["items"]).items())))
    if overwrite:
        plan["overwrite"] = True
    return plan, before, mapping, tex_edits, registry_edit


def publish_replacements(project, *, ids=None, reviewed_plan=None, apply=False, allow_unresolved=False,
                         overwrite=False):
    """Plan or apply one reviewed, rollback-capable local publication."""
    if apply:
        if not isinstance(reviewed_plan, dict) or reviewed_plan.get("mode") != "replace-originals":
            raise ValueError("Reviewed replacement publish plan required")
        if overwrite:
            raise ValueError("Select overwrite during planning, not applying")
        ids = reviewed_plan["figure_ids"]
        overwrite = reviewed_plan.get("overwrite", False)
        if not isinstance(overwrite, bool):
            raise ValueError("Invalid reviewed overwrite option")
    plan, before, mapping, edits, registry_edit = _replacement_plan(project, ids, overwrite=overwrite)
    if not apply:
        return plan
    if plan != reviewed_plan:
        raise ValueError("Reviewed publish plan is stale; generate a new plan")
    # Archiving removes original filenames. Dynamic/unresolved references
    # cannot be proven safe; the existing override remains explicit.
    if plan["blocked"] and not allow_unresolved:
        raise ValueError("Unresolved LaTeX references; review before using --allow-unresolved")
    root, generated = Path(plan["root"]), Path(plan["generated"])
    created_dirs, archived, copied, edited = [], [], [], []

    def mkdir(path):
        missing = []
        while not path.exists():
            missing.append(path)
            path = path.parent
        for directory in reversed(missing):
            directory.mkdir()
            created_dirs.append(directory)

    def publication_source(row, *, after_archive=False):
        if row.get("source_kind") == "original":
            name = row.get("archive", row["original_image"]) if after_archive else row["original_image"]
            return _safe_path(root, name)
        return _safe_path(generated, row["destination"])

    def copy_atomic(src, dst, *, exclusive=False):
        fd, name = tempfile.mkstemp(dir=dst.parent, prefix=".publish-")
        os.close(fd)
        temp = Path(name)
        try:
            shutil.copy2(src, temp)
            if exclusive:
                os.link(temp, dst)
            else:
                os.replace(temp, dst)
        finally:
            temp.unlink(missing_ok=True)

    ready = [r for r in plan["items"] if r["status"] == "ready"]
    with tempfile.TemporaryDirectory(prefix="thesis-replace-") as temp:
        backups = Path(temp)
        try:
            # Verify all generated artifacts and destinations before any write.
            for row in ready:
                dst = _safe_path(root, row["destination"])
                src = publication_source(row)
                old = fingerprint(dst) if dst.is_file() else None
                if old != row["destination_sha256"] or fingerprint(src) != row["output_sha256"]:
                    raise ValueError("Publish input changed: " + row["destination"])
                if row.get("source_kind") != "original":
                    meta = _safe_path(generated, row["destination"] + ".json")
                    if fingerprint(meta) != row["manifest_sha256"]:
                        raise ValueError("Publish manifest changed: " + row["destination"])
            for move in plan["archives"]:
                src, dst = (_safe_path(root, move[k]) for k in ("source", "destination"))
                if fingerprint(src) != move["sha256"]:
                    raise ValueError("Original image changed: " + move["source"])
                mkdir(dst.parent)
                os.link(src, dst)
                try:
                    src.unlink()
                except BaseException:
                    dst.unlink()
                    raise
                archived.append((src, dst))
            for i, row in enumerate(ready):
                dst = _safe_path(root, row["destination"])
                src = publication_source(row, after_archive=True)
                if fingerprint(src) != row["output_sha256"]:
                    raise ValueError("Publish source changed: " + row["destination"])
                # If the destination was itself archived, it must now be
                # absent. Otherwise its bytes must still match the reviewed
                # plan, including explicitly permitted alternate overwrites.
                expected = (None if row.get("archive") and row["destination"] == row["original_image"]
                            else row["destination_sha256"])
                current = fingerprint(dst) if dst.is_file() else None
                if current != expected or (dst.exists() and not dst.is_file()):
                    raise ValueError("Publish destination changed: " + row["destination"])
                if current == row["output_sha256"]:
                    continue
                mkdir(dst.parent)
                backup = None
                if current is not None:
                    backup = backups / str(i)
                    shutil.copy2(dst, backup)
                    if fingerprint(backup) != expected:
                        raise ValueError("Publish destination changed: " + row["destination"])
                # New paths must not silently overwrite a concurrent creation.
                copy_atomic(src, dst, exclusive=current is None)
                copied.append((dst, backup))
                if fingerprint(dst) != row["output_sha256"]:
                    raise ValueError("Published output checksum mismatch")
            if registry_edit:
                path, original, updated = registry_edit
                edits[path] = (original, updated)
            for path, (original, updated) in edits.items():
                if path.read_bytes() != original:
                    raise ValueError("Text file changed during publication: " + str(path))
                _write(path, updated)
                edited.append((path, original))
            after = _scan(project)
            for old, new in zip(before, after):
                if _expected_signature(old, mapping) != _signature(new):
                    raise ValueError("LaTeX reference resolution changed unexpectedly")
        except BaseException as exc:
            failures = []
            for path, payload in reversed(edited):
                try:
                    _write(path, payload)
                except OSError as err:
                    failures.append(str(err))
            for dst, backup in reversed(copied):
                try:
                    if backup is None:
                        dst.unlink()
                    else:
                        copy_atomic(backup, dst)
                except OSError as err:
                    failures.append(str(err))
            for src, dst in reversed(archived):
                try:
                    os.link(dst, src)
                    dst.unlink()
                except OSError as err:
                    failures.append(str(err))
            for directory in reversed(created_dirs):
                try:
                    directory.rmdir()
                except OSError as err:
                    failures.append(str(err))
            if failures:
                raise RuntimeError("Publication rollback incomplete: " + "; ".join(failures)) from exc
            raise
    return {**plan, "applied": True, "published_count": len(copied),
            "archived_count": len(archived), "tex_changed_count": len(edits) - bool(registry_edit)}
