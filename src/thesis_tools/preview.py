"""Copy original images to a separate review directory."""
from pathlib import Path
import shutil


def copy_inventory_images(root, entries, destination, *, overwrite=False):
    root = Path(root).resolve()
    destination = Path(destination).resolve()
    if destination.is_relative_to(root) or root.is_relative_to(destination):
        raise ValueError("Preview directory must be separate from thesis root")
    copied, missing, skipped = [], [], []
    for entry in entries:
        relative = Path(entry["image"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Invalid image path: {relative}")
        source = (root / relative).resolve()
        target = destination / relative
        resolved = target.resolve()
        if not source.is_relative_to(root) or not resolved.is_relative_to(destination) or resolved.is_relative_to(root):
            raise ValueError(f"Image path escapes its directory: {relative}")
        if not source.is_file():
            missing.append(relative.as_posix())
            continue
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError(f"Unsafe preview target: {target}")
        if target.exists():
            if source.samefile(target):
                raise ValueError(f"Preview target aliases source: {target}")
            if not overwrite:
                skipped.append(relative.as_posix())
                continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if overwrite and target.exists():
            target.unlink()
        shutil.copy2(source, target)
        copied.append(relative.as_posix())
    return {"destination": str(destination), "copied": copied,
            "missing": missing, "skipped": skipped,
            "copied_count": len(copied), "missing_count": len(missing),
            "skipped_count": len(skipped)}
