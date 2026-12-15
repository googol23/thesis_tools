"""Inventory reconciliation and non-destructive configuration discovery."""
from hashlib import sha256
from pathlib import Path
import re
import yaml
import json
from .config import safe_output
from .generators import generator_paths
from .extractors import extractor_paths, input_kind
from .dataset_config import DatasetConfig, PLOT_TYPES
from .static_images import IMAGE_TYPES, image_paths

def classify(figure, project, *, raise_invalid=False):
    """Classify without side effects; optionally expose configuration errors."""
    def invalid(message):
        if raise_invalid:
            raise ValueError(message)
        return "invalid-config"

    if figure is None:
        return "unconfigured"
    if figure.get("type") == "static":
        return "static"
    if figure.get("type") == "unclassified":
        return "unconfigured"
    if figure.get("type") in IMAGE_TYPES:
        try:
            source, _ = image_paths(figure, project)
        except (KeyError, TypeError, ValueError):
            if raise_invalid:
                raise
            return "invalid-config"
        return "configured" if source.is_file() else "missing-data"
    if figure.get("type") == "python":
        try:
            script, inputs, deps = generator_paths(figure, project)
            safe_output(project["output"], figure["output"])
        except (KeyError, TypeError, ValueError):
            if raise_invalid:
                raise
            return "invalid-config"
        return "configured" if all(p.is_file() for p in [script, *inputs.values(), *deps]) else "missing-data"
    if figure.get("type") == "multipanel":
        from .multipanel import panel_definitions
        try:
            _, _, panels = panel_definitions(figure, project.get("style", {}))
            safe_output(project["output"], figure["output"])
            statuses = []
            for panel, definition in panels:
                try:
                    statuses.append(classify({**definition, "output": figure["output"]},
                                             {**project, "style": panel.style},
                                             raise_invalid=raise_invalid))
                except (KeyError, TypeError, ValueError, AttributeError) as exc:
                    raise ValueError(f"Panel {panel.id}: {exc}") from exc
            return next((s for s in ("invalid-config", "missing-data", "extraction-required")
                         if s in statuses), "configured")
        except (KeyError, TypeError, ValueError, AttributeError):
            if raise_invalid:
                raise
            return "invalid-config"
    if figure.get("type") not in PLOT_TYPES:
        return invalid(f"Unsupported figure type: {figure.get('type')!r}")
    datasets = figure.get("datasets", [])
    if not isinstance(datasets, list):
        return invalid("datasets must be a list")
    if not datasets:
        return "extraction-required"
    for ds in datasets:
        try:
            cfg = DatasetConfig.from_mapping(ds, figure, project.get("style", {}))
            source = cfg.source
            name = source.get("file")
            if not name or not isinstance(name, str):
                return invalid(f"Dataset {cfg.id or cfg.kind}: source.file must be a nonempty string")
            if source.get("format") == "python":
                script, deps = extractor_paths(source, project)
                if not all(p.is_file() for p in [script, *deps]):
                    return "missing-data"
        except (KeyError, TypeError, ValueError, AttributeError):
            if raise_invalid:
                raise
            return "invalid-config"
        path = project["data"] / name
        directory = source.get("format") == "python" and input_kind(source) == "directory"
        if not (path.is_dir() if directory else path.is_file()):
            return "missing-data"
    try:
        safe_output(project["output"], figure["output"])
    except (KeyError, TypeError, ValueError):
        if raise_invalid:
            raise
        return "invalid-config"
    return "configured"

def _figure_images(figure):
    """Include the live output of a definition with an archived original."""
    original = figure.get("original_image")
    images = [original] if original else []
    many = figure.get("original_images")
    if isinstance(many, list):
        images.extend(p for p in many if isinstance(p, str) and p not in images)
    output = figure.get("output")
    if output and (not original or figure.get("publication") == "stage"
                   or Path(original).is_relative_to("images/gallery")) and output not in images:
        images.append(output)
    return images


def reconcile(inventory, project):
    configured = {}
    for key, figure in project["figures"].items():
        for image in _figure_images(figure):
            configured.setdefault(image, []).append(key)
    recovery = {"unconfigured", "missing-data", "extraction-required"}
    for entry in inventory["images"]:
        keys = configured.get(entry["image"], [])
        statuses = {key: classify(project["figures"][key], project) for key in keys}
        distinct = set(statuses.values())
        entry["figure_ids"] = keys
        entry["figure_statuses"] = statuses
        entry["figure_id"] = keys[0] if len(keys) == 1 else None
        entry["status"] = next(iter(distinct)) if len(distinct) == 1 else (
            "mixed" if distinct else "unconfigured")
        entry["recovery_candidate"] = entry["usage"] == "used" and (
            bool(distinct & recovery) if distinct else True)
    available = {e["image"] for e in inventory["images"]}
    inventory["configured_without_image"] = [
        {"figure_id": key, "image": image, "status": classify(project["figures"][key], project)}
        for image, keys in sorted(configured.items()) for key in keys if image not in available
    ]
    return inventory

def discover(inventory, figures):
    result = dict(figures)
    known = {image for f in figures.values() for image in _figure_images(f)}
    for entry in inventory["images"]:
        image = entry["image"]
        if image in known:
            continue
        stem = re.sub(r"[^a-zA-Z0-9]+", "_", str(Path(image).with_suffix(""))).strip("_")
        key = stem or "figure"
        if key in result:
            key += "_" + sha256(image.encode()).hexdigest()[:10]
        while key in result:
            key += "_"
        result[key] = {"type": "unclassified", "original_image": image,
                       "output": str(Path(image).with_suffix(".pdf")),
                       "axes": {"xlabel": "", "ylabel": ""}, "datasets": []}
        known.add(image)
    return {"schema_version": 1, "figures": result}

def write_discovery(path, definitions):
    path = Path(path)
    content = (json.dumps(definitions, indent=2) + "\n" if path.suffix == ".json"
               else yaml.safe_dump(definitions, sort_keys=False))
    with path.open("x", encoding="utf-8") as stream:
        stream.write(content)

def select_images(inventory, paths):
    """Select exact discovered paths, preserving inventory order."""
    if not paths:
        return inventory
    requested = set(paths)
    available = {entry["image"] for entry in inventory["images"]}
    missing = requested - available
    if missing:
        raise ValueError("Images not found in inventory: " + ", ".join(sorted(missing)))
    return {**inventory, "images": [
        entry for entry in inventory["images"] if entry["image"] in requested
    ]}


def discover_used(inventory, figures):
    """Export a used-only subset without changing the source registry or IDs."""
    used = [entry for entry in inventory["images"] if entry["usage"] == "used"]
    paths = {entry["image"] for entry in used}
    # Reserve existing IDs, even those not exported, to avoid reassigning them.
    result = discover({**inventory, "images": used}, figures)
    result["figures"] = {key: value for key, value in result["figures"].items()
                         if paths.intersection(_figure_images(value))}
    return result
