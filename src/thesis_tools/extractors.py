"""Trusted Python dataset extraction, independent of plot rendering."""
from pathlib import Path
from copy import deepcopy
import inspect
import runpy
import sys


def input_kind(source):
    kind = source.get("input_kind", "file")
    if kind not in ("file", "directory"):
        raise ValueError("Python source input_kind must be file or directory")
    if kind == "directory":
        pattern = source.get("input_glob", "**/*")
        if not isinstance(pattern, str) or not pattern or Path(pattern).is_absolute() or ".." in Path(pattern).parts:
            raise ValueError("Directory input_glob must be a relative glob")
    return kind


def extractor_paths(source, project):
    input_kind(source)
    name = source.get("script")
    if not isinstance(name, str) or not name:
        raise ValueError("Python dataset source requires script")
    root = Path(project["extractors"]).resolve()
    script = (root / name).resolve()
    if script.suffix != ".py" or not script.is_relative_to(root):
        raise ValueError("Extractor must be a Python file inside extractors root")
    deps = source.get("dependencies", [])
    if not isinstance(deps, list) or any(not isinstance(v, str) for v in deps):
        raise ValueError("Extractor dependencies must be a list of paths")
    dependencies = [(root / v).resolve() for v in deps]
    if any(not p.is_relative_to(root) for p in dependencies):
        raise ValueError("Extractor dependency escapes extractors root")
    if not isinstance(source.get("parameters", {}), dict):
        raise ValueError("Extractor parameters must be a mapping")
    return script, dependencies


def extract_dataset(path, source, project, *, context=None):
    if not project or not project.get("trust_extractors", False):
        raise ValueError("Python dataset source requires --trust-python-extractors")
    script, dependencies = extractor_paths(source, project)
    if not (path.is_dir() if input_kind(source) == 'directory' else path.is_file()):
        raise FileNotFoundError(path)
    for required in [script, *dependencies]:
        if not required.is_file():
            raise FileNotFoundError(required)
    previous = sys.path[:]
    try:
        sys.path.insert(0, str(script.parent))
        entry = runpy.run_path(str(script)).get("extract")
        if not callable(entry):
            raise ValueError("Extractor must define extract(path, *, parameters)")
        kwargs = {"parameters": deepcopy(source.get("parameters", {}))}
        param = inspect.signature(entry).parameters.get("context")
        if param is not None and param.kind in (inspect.Parameter.KEYWORD_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD):
            kwargs["context"] = context
        return entry(path, **kwargs)
    finally:
        sys.path[:] = previous
