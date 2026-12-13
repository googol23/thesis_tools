"""Source fingerprints and render metadata; no data values are serialized."""
from hashlib import sha256
from pathlib import Path
import platform
import json
import numpy
import matplotlib
import scipy
import PIL
from .generators import generator_paths
from .extractors import extractor_paths, input_kind
from .dataset_config import DatasetConfig
from .config import merge
from .static_images import IMAGE_TYPES, image_paths

def fingerprint(path):
    digest = sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def manifest(figure, project, output):
    sources = []
    directory_cache = {}
    if figure.get("type") in IMAGE_TYPES:
        source, _ = image_paths(figure, project)
        sources.append({"role": "original_image", "path": str(source), "sha256": fingerprint(source)})
    if figure.get("type") == "python":
        script, inputs, deps = generator_paths(figure, project)
        sources.append({"role": "generator", "path": str(script), "sha256": fingerprint(script)})
        sources.extend({"role": "input", "id": key, "path": str(path), "sha256": fingerprint(path)}
                       for key, path in inputs.items())
        sources.extend({"role": "dependency", "path": str(path), "sha256": fingerprint(path)} for path in deps)
    if figure.get("type") == "multipanel":
        from .multipanel import panel_definitions
        _, _, panels = panel_definitions(figure, project["style"])
        definitions = [(panel.id, definition, panel.style) for panel, definition in panels]
    else:
        definitions = [(None, figure, merge(project["style"], figure.get("style", {})))]
    for panel_id, definition, style in definitions:
      start = len(sources)
      for ds in definition.get("datasets", []):
        cfg = DatasetConfig.from_mapping(ds, definition, style)
        source = cfg.source
        path = project["data"] / source["file"]
        entry = {"id": ds.get("id"), "source": source, "origin": ds.get("origin", "unspecified")}
        if source.get("format") == "python" and input_kind(source) == "directory":
            pattern = source.get("input_glob", "**/*")
            key = (path.resolve(), pattern)
            if key not in directory_cache:
                records = [{"path": str(p.relative_to(path)), "sha256": fingerprint(p)}
                           for p in sorted(path.glob(pattern)) if p.is_file()]
                directory_cache[key] = (records, sha256(json.dumps(records, sort_keys=True).encode()).hexdigest())
            records, digest = directory_cache[key]
            entry.update({"input_kind": "directory", "files": records, "sha256": digest})
        else:
            entry["sha256"] = fingerprint(path)
        sources.append(entry)
        if source.get("format") == "python":
            script, deps = extractor_paths(source, project)
            sources.append({"role": "extractor", "id": ds.get("id"), "path": str(script), "sha256": fingerprint(script)})
            sources.extend({"role": "extractor_dependency", "id": ds.get("id"), "path": str(dep), "sha256": fingerprint(dep)} for dep in deps)
      if panel_id is not None:
        for entry in sources[start:]:
            entry["panel_id"] = panel_id
    return {"schema_version": 1, "figure": figure, "global_style": project["style"],
            "sources": sources, "output": output.name,
            "output_sha256": fingerprint(output),
            "versions": {"python": platform.python_version(), "numpy": numpy.__version__,
                         "matplotlib": matplotlib.__version__, "scipy": scipy.__version__, "pillow": PIL.__version__}}

def write_manifest(path, content):
    path.write_text(json.dumps(content, indent=2, allow_nan=False) + "\n", encoding="utf-8")
