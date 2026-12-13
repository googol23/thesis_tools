"""Lossless copying and optional resolution adjustment for original images."""
import math
from pathlib import Path
import shutil
from PIL import Image
from .config import safe_output, merge
from .image_annotations import resolve_annotations, annotate_image
from .hardware_annotations import geometry

IMAGE_TYPES = {"diagram", "picture"}
RASTER_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}
VECTOR_SUFFIXES = {".pdf", ".svg", ".eps"}


def is_rename_only(figure):
    """Explicit static paths with no processing or numerical configuration."""
    return (figure.get("type") in IMAGE_TYPES
            and isinstance(figure.get("original_image"), str)
            and isinstance(figure.get("output"), str)
            and set(figure) <= {"type", "original_image", "output", "publication"})


def image_paths(figure, project):
    root = Path(project["root"]).resolve()
    name = figure["original_image"]
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Original image must be thesis-relative")
    source = (root / relative).resolve()
    if not source.is_relative_to(root):
        raise ValueError("Original image escapes thesis root")
    output = safe_output(Path(project["output"]).resolve(), figure.get("output", name))
    if output.is_relative_to(root):
        raise ValueError("Image output must be outside thesis root")
    if source.suffix.lower() not in RASTER_SUFFIXES | VECTOR_SUFFIXES:
        raise ValueError("Unsupported image format")
    if output.suffix.lower() != source.suffix.lower():
        raise ValueError("Diagram/picture output must preserve the original extension")
    if figure.get("datasets") or figure.get("generator"):
        raise ValueError("Diagram/picture cannot use datasets or generators")
    if "annotations" in figure:
        if source.suffix.lower() not in RASTER_SUFFIXES:
            raise ValueError("Annotations are only supported for raster images")
        resolve_annotations(figure, project.get("style", {}))
    resize = figure.get("resize")
    if resize is not None:
        if source.suffix.lower() not in RASTER_SUFFIXES:
            raise ValueError("DPI resizing is only supported for raster images")
        if not isinstance(resize, dict) or set(resize) - {"target_dpi", "width_mm", "allow_upscale"}:
            raise ValueError("Invalid resize configuration")
        for key in ("target_dpi", "width_mm"):
            if key == "width_mm" and key not in resize:
                continue
            value = resize.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"resize.{key} must be a positive finite number")
        if not isinstance(resize.get("allow_upscale", False), bool):
            raise ValueError("resize.allow_upscale must be boolean")
    return source, output


def prepare_image(figure, project, *, overwrite=False, dry_run=False):
    source, output = image_paths(figure, project)
    if not source.is_file():
        raise FileNotFoundError(source)
    if output.exists() and source.samefile(output):
        raise ValueError("Image output aliases source")
    metadata = output.with_name(output.name + ".json")
    if (output.exists() or metadata.exists()) and not overwrite:
        raise FileExistsError(output)
    resize = figure.get("resize")
    info = {"operation": "copy"}
    if resize is None and "annotations" not in figure:
        if not dry_run:
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, output)
        return output, info
    with Image.open(source) as image:
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("Processing multi-frame images is not supported")
        image.load()
        width, height = image.size
        annotation = resolve_annotations(figure, project.get("style", {}), image.size)
        if annotation is not None and image.getexif().get(274, 1) != 1:
            raise ValueError("Normalize EXIF orientation before configuring image annotations")
        if resize is None:
            info = {"operation": "annotate", "original_pixels": [width, height],
                    "output_pixels": [width, height], "annotations": annotation}
            final_size, photo_rect, _, _ = geometry(annotation, (width,height))
            info.update(output_pixels=list(final_size), photo_rect=list(photo_rect))
            if not dry_run:
                rc = merge(project.get("style", {}), figure.get("style", {})).get("rcParams", {})
                result = annotate_image(image, annotation, image.size, rc)
                _save_processed(result, image, output, image.info.get("dpi"))
            return output, info
        target = resize["target_dpi"]
        width_mm = resize.get("width_mm")
        if width_mm is None:
            dpi = image.info.get("dpi")
            if not dpi or not all(math.isfinite(v) and v > 0 for v in dpi) or not math.isclose(dpi[0], dpi[1], rel_tol=.01):
                raise ValueError("Specify resize.width_mm when source has no reliable square DPI")
            width_mm = width / dpi[0] * 25.4
        requested_width = max(1, round(width_mm / 25.4 * target))
        new_width = requested_width if resize.get("allow_upscale", False) else min(width, requested_width)
        new_height = max(1, round(height * new_width / width))
        effective = new_width / (width_mm / 25.4)
        info = {"operation": "resize", "original_pixels": [width, height],
                "output_pixels": [new_width, new_height], "width_mm": width_mm,
                "target_dpi": target, "effective_dpi": effective,
                "upscale_limited": new_width < requested_width}
        if annotation is not None:
            final_size, photo_rect, _, _ = geometry(annotation, (new_width,new_height))
            info.update(operation="resize_and_annotate", annotations=annotation,
                        output_pixels=list(final_size), photo_rect=list(photo_rect))
            if final_size != (new_width,new_height):
                info["photo_width_mm"] = info["width_mm"]
                info["width_mm"] = final_size[0]/effective*25.4
        if not dry_run:
            result = image
            if (new_width, new_height) != image.size:
                # Palette and bilevel images need a continuous-tone mode for Lanczos.
                if image.mode in ("P", "1"):
                    result = image.convert("RGBA" if "transparency" in image.info else "RGB")
                result = result.resize((new_width, new_height), Image.Resampling.LANCZOS)
            if annotation is not None:
                rc = merge(project.get("style", {}), figure.get("style", {})).get("rcParams", {})
                result = annotate_image(result, annotation, image.size, rc)
            _save_processed(result, image, output, (effective, effective))
    return output, info


def _save_processed(result, source, output, dpi):
    output.parent.mkdir(parents=True, exist_ok=True)
    options = {"dpi": dpi} if dpi else {}
    for key in ("icc_profile", "exif"):
        if source.info.get(key):
            options[key] = source.info[key]
    if source.format == "JPEG":
        options.update(quality=95, subsampling=0)
    if source.format == "WEBP":
        options["lossless"] = True
    result.save(output, format=source.format, **options)
