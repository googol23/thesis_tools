"""Static LaTeX label/reference audit (not a TeX compiler)."""
import re
from collections import Counter
from .inventory import clean_tex

def check_references(root):
    labels, refs = [], []
    for path in sorted(root.rglob("*.tex")):
        if not path.resolve().is_relative_to(root.resolve()):
            continue
        content = clean_tex(path.read_text(encoding="utf-8"))
        labels.extend(re.findall(r"\\label\s*\{([^{}]+)\}", content))
        for match in re.findall(r"\\(?:ref|eqref|pageref|autoref|cref|Cref)\*?\s*\{([^{}]+)\}", content):
            refs.extend(x.strip() for x in match.split(","))
    return {"unused_labels": sorted(set(labels) - set(refs)),
            "undefined_references": sorted(set(refs) - set(labels)),
            "duplicate_labels": sorted(k for k, n in Counter(labels).items() if n > 1)}
