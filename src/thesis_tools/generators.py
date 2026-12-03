"""Trusted Python figure generators. Not a sandbox."""
from pathlib import Path
import runpy
import sys
from copy import deepcopy
from .config import merge


def generator_paths(figure, project):
    spec = figure["generator"]
    if not isinstance(spec, dict) or not isinstance(spec.get("script"), str):
        raise ValueError("Generator requires a script path")
    root = Path(project["generators"]).resolve()
    script = (root / spec["script"]).resolve()
    if script.suffix != ".py" or not script.is_relative_to(root):
        raise ValueError("Generator must be a Python file inside generators root")
    inputs = spec.get("inputs", {})
    if not isinstance(inputs, dict) or any(not isinstance(v, str) for v in inputs.values()):
        raise ValueError("Generator inputs must map names to file paths")
    paths = {key: (Path(project["data"]) / value).resolve() for key, value in inputs.items()}
    dependencies = spec.get("dependencies", [])
    if not isinstance(dependencies, list) or any(not isinstance(v, str) for v in dependencies):
        raise ValueError("Generator dependencies must be a list of paths")
    deps = [(root / value).resolve() for value in dependencies]
    if any(not p.is_relative_to(root) for p in deps):
        raise ValueError("Generator dependency escapes generators root")
    return script, paths, deps


def draw_generator(fig, ax, figure, project, style):
    if not project.get("trust_generators", False):
        raise ValueError("Python generator requires --trust-python-generators")
    script, inputs, dependencies = generator_paths(figure, project)
    for path in [script, *inputs.values(), *dependencies]:
        if not path.is_file():
            raise FileNotFoundError(path)
    spec = figure["generator"]
    # Allow sibling helper modules; restore search path even on failure.
    previous = sys.path[:]
    try:
        sys.path.insert(0, str(script.parent))
        namespace = runpy.run_path(str(script))
        entry = namespace.get("generate")
        if not callable(entry):
            raise ValueError("Generator must define generate(fig, ax, *, inputs, parameters, style)")
        profile = spec.get("style_profile", "")
        overrides = style.get("generators", {}).get(profile, {})
        cosmetics = deepcopy(merge(style, overrides))
        cosmetics["legend"] = merge(merge(style.get("legend", {}), overrides.get("legend", {})),
                                    figure.get("legend", {}))
        entry(fig, ax, inputs=inputs, parameters=spec.get("parameters", {}), style=cosmetics)
    finally:
        sys.path[:] = previous
