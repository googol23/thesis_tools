"""Source fingerprints and render metadata; no data values are serialized."""
from hashlib import sha256
from pathlib import Path
import platform
import json
import numpy
import matplotlib

def fingerprint(path):
    digest = sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def manifest(figure, project, output):
    sources = []
    for ds in figure["datasets"]:
        source = ds["source"]
        path = project["data"] / source["file"]
        sources.append({"id": ds.get("id"), "source": source, "sha256": fingerprint(path),
                        "origin": ds.get("origin", "unspecified")})
    return {"schema_version": 1, "figure": figure, "global_style": project["style"],
            "sources": sources, "output": output.name,
            "output_sha256": fingerprint(output),
            "versions": {"python": platform.python_version(), "numpy": numpy.__version__,
                         "matplotlib": matplotlib.__version__}}

def write_manifest(path, content):
    path.write_text(json.dumps(content, indent=2, allow_nan=False) + "\n", encoding="utf-8")
