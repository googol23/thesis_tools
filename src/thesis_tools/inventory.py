"""Static LaTeX inventory; dynamic TeX macros are not expanded."""
from pathlib import Path
import re

EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg", ".webp", ".tif", ".tiff")
GRAPHICS = re.compile(r"\\includegraphics\*?\s*(?:\[[^\]]*\]\s*)?\{([^{}]+)\}")
INCLUDES = re.compile(r"\\(?:input|include)\s*\{([^{}]+)\}")
GRAPHICSPATH = re.compile(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\}\s*)+)\}")

def clean_tex(text):
    return re.sub(r"(?<!\\)%[^\n]*", "", text)

def scan(root, image_dirs=("images",), main_tex=None):
    root = Path(root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(root)
    images = {}
    for directory in image_dirs:
        for path in (root / directory).rglob("*"):
            if path.is_file() and path.suffix.lower() in EXTENSIONS:
                key = str(path.resolve().relative_to(root))
                images[key] = {"image": key, "references": [], "usage": "unused"}
    pending = [root / main_tex] if main_tex else sorted(root.rglob("*.tex"))
    visited, unresolved, references = set(), [], []
    search_dirs = [root]
    while pending:
        tex = pending.pop(0).resolve()
        if tex in visited:
            continue
        visited.add(tex)
        if not tex.is_file():
            unresolved.append({"tex": str(tex), "reason": "missing_tex"})
            continue
        content = clean_tex(tex.read_text(encoding="utf-8"))
        for match in GRAPHICSPATH.finditer(content):
            search_dirs.extend(root / x for x in re.findall(r"\{([^{}]+)\}", match[1]))
        for match in INCLUDES.finditer(content):
            name = Path(match[1])
            if not name.suffix:
                name = name.with_suffix(".tex")
            candidate = root / name
            pending.append(candidate if candidate.exists() else tex.parent / name)
        for match in GRAPHICS.finditer(content):
            references.append((tex, match[1], content.count("\n", 0, match.start()) + 1))
    for tex, name, line in references:
        location = {"tex": str(tex.relative_to(root)), "line": line, "reference": name}
        candidates = [p / name for p in [root, tex.parent, *search_dirs]]
        if not Path(name).suffix:
            candidates = [p.with_suffix(ext) for p in candidates for ext in EXTENSIONS]
        found = next((p.resolve() for p in candidates if p.is_file()), None)
        if found is None or not found.is_relative_to(root):
            unresolved.append({**location, "reason": "missing_or_dynamic_image"})
            continue
        key = str(found.relative_to(root))
        entry = images.setdefault(key, {"image": key, "references": [], "usage": "used"})
        entry["references"].append(location)
        entry["usage"] = "used"
    return {"images": [images[k] for k in sorted(images)], "unresolved": unresolved}
