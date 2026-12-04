"""Scoped imports for trusted sequential local scripts; not a sandbox."""
from contextlib import contextmanager
from pathlib import Path
import importlib
import runpy
import sys


def resolve_dependencies(root, names, project):
    result = []
    for name in names:
        shared = name.startswith("library:")
        if shared and not project.get("library"):
            raise ValueError("library: dependency requires a configured library root")
        base = Path(project["library"] if shared else root).resolve()
        value = name.removeprefix("library:") if shared else name
        path = (base / value).resolve()
        if not path.is_relative_to(base) or path == base:
            raise ValueError("Script dependency escapes its root")
        result.append(path)
    return result


@contextmanager
def script_namespace(script, project, dependencies):
    roots = [script.parent]
    if project.get("library"):
        roots.append(Path(project["library"]).resolve())
    roots.extend(p.parent for p in dependencies)
    roots = list(dict.fromkeys(roots))
    # Only local import names are temporarily displaced. External packages
    # (including the DB API) are left alone unless shadowed by a local name.
    names = set()
    for root in roots:
        if root.is_dir():
            names.update(p.stem for p in root.glob("*.py") if p.stem.isidentifier())
            names.update(p.name for p in root.iterdir()
                         if p.is_dir() and p.name.isidentifier() and (p / "__init__.py").is_file())
    def local_name(name):
        return name.split(".", 1)[0] in names
    previous_path = sys.path[:]
    previous = {k: v for k, v in sys.modules.copy().items() if local_name(k)}
    try:
        for name in previous:
            sys.modules.pop(name, None)
        sys.path[:0] = [str(p) for p in roots]
        importlib.invalidate_caches()
        yield runpy.run_path(str(script))
    finally:
        for name in list(sys.modules):
            if local_name(name):
                sys.modules.pop(name, None)
        sys.modules.update(previous)
        sys.path[:] = previous_path
