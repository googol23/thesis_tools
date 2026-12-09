"""Configuration loading with explicit path resolution."""
from pathlib import Path
import runpy
import yaml

def load_mapping(path, *, python_style=False):
    path = Path(path)
    if path.suffix == ".py":
        if not python_style:
            raise ValueError("Python configuration requires explicit trust")
        value = runpy.run_path(str(path))["STYLE"]
    else:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected mapping: {path}")
    return value

def load_project(path, *, trust_python=False, inventory_only=False, trust_generators=False, trust_extractors=False):
    path = Path(path).resolve()
    cfg = load_mapping(path)
    if cfg.get("schema_version") != 1:
        raise ValueError("Unsupported project schema version")
    base = path.parent
    project = cfg["project"]
    root = (base / project["root"]).resolve()
    data = (base / cfg["data"]["root"]).resolve()
    output = (base / cfg["output"]["directory"]).resolve()
    if output == root or output.is_relative_to(root):
        raise ValueError("Generated output must be outside the thesis directory")
    # Inventory commands do not render or execute Python style files.
    style = {} if inventory_only else load_mapping(base / cfg["config"]["style"], python_style=trust_python)
    figures_path = base / cfg["config"]["figures"]
    if inventory_only and (not figures_path.exists() or not figures_path.read_text(encoding="utf-8").strip()):
        definitions = {"schema_version": 1, "figures": {}}
    else:
        definitions = load_mapping(figures_path)
    if definitions.get("schema_version") != 1 or not isinstance(definitions.get("figures"), dict):
        raise ValueError("Invalid figures configuration")
    return {"root": root, "data": data, "output": output,
            "project": project, "style": style, "figures": definitions["figures"],
            "figures_path": figures_path,
            "generators": (base / cfg.get("generators", {}).get("root", "generators")).resolve(),
            "trust_generators": trust_generators,
            "extractors": (base / cfg.get("extractors", {}).get("root", "extractors")).resolve(),
            "trust_extractors": trust_extractors,
            "library": (base / cfg["library"]["root"]).resolve() if "library" in cfg else None}

def merge(base, override):
    result = dict(base)
    for key, value in override.items():
        result[key] = merge(result[key], value) if isinstance(value, dict) and isinstance(result.get(key), dict) else value
    return result

def safe_output(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError("Output path escapes output directory")
    return path
