"""Source fingerprints and render metadata; no data values are serialized."""
from hashlib import sha256
from pathlib import Path
import platform
import json
import numpy
import matplotlib
from .generators import generator_paths
from .extractors import extractor_paths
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
    if figure.get("type") in IMAGE_TYPES:
        source, _ = image_paths(figure, project)
        sources.append({"role": "original_image", "path": str(source), "sha256": fingerprint(source)})
    if figure.get("type") == "python":
        script, inputs, deps = generator_paths(figure, project)
        sources.append({"role": "generator", "path": str(script), "sha256": fingerprint(script)})
        sources.extend({"role": "input", "id": key, "path": str(path), "sha256": fingerprint(path)}
                       for key, path in inputs.items())
        sources.extend({"role": "dependency", "path": str(path), "sha256": fingerprint(path)} for path in deps)
    for ds in figure.get("datasets", []):
        cfg = DatasetConfig.from_mapping(ds, figure, merge(project["style"], figure.get("style", {})))
        source = cfg.source
        path = project["data"] / source["file"]
        sources.append({"id": ds.get("id"), "source": source, "sha256": fingerprint(path),
                        "origin": ds.get("origin", "unspecified")})
        if source.get("format") == "python":
            script, deps = extractor_paths(source, project)
            sources.append({"role": "extractor", "id": ds.get("id"), "path": str(script), "sha256": fingerprint(script)})
            sources.extend({"role": "extractor_dependency", "id": ds.get("id"), "path": str(dep), "sha256": fingerprint(dep)} for dep in deps)
    return {"schema_version": 1, "figure": figure, "global_style": project["style"],
            "sources": sources, "output": output.name,
            "output_sha256": fingerprint(output),
            "versions": {"python": platform.python_version(), "numpy": numpy.__version__,
                         "matplotlib": matplotlib.__version__}}

def write_manifest(path, content):
    path.write_text(json.dumps(content, indent=2, allow_nan=False) + "\n", encoding="utf-8")
