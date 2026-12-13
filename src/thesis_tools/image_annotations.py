"""Declarative raster annotations, rendered on an independent Agg canvas."""
from copy import deepcopy
import math
import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle, Ellipse, Polygon, FancyArrowPatch
from matplotlib.text import Text, Annotation
from matplotlib.colors import to_rgba
from matplotlib.legend import Legend
from PIL import Image
from .config import merge
from .image_masks import foreground_mask, process_background

_SHAPES = {"rectangle": {"start", "end"}, "ellipse": {"start", "end"},
           "polygon": {"points"}, "polyline": {"points", "width"}}
_TEXT = {"color", "fontsize", "fontweight", "fontstyle", "fontfamily",
         "ha", "va", "multialignment", "alpha", "zorder", "bbox", "rotation"}
_OUTLINE = {"color", "linewidth", "linestyle", "alpha", "zorder", "facecolor"}
_BOX = {"boxstyle", "facecolor", "edgecolor", "linewidth", "linestyle", "alpha", "pad"}
_ARROW = {"arrowstyle", "color", "linewidth", "linestyle", "alpha", "mutation_scale",
          "shrinkA", "shrinkB", "connectionstyle"}
_LEGEND = {"show", "loc", "fontsize", "title", "title_fontsize", "frameon", "facecolor",
           "edgecolor", "framealpha", "ncols", "bbox_to_anchor", "labelcolor"}
_DEFAULTS = {
    "coordinates": "normalized", "dpi": 100,
    "background": {"dim": 0, "tint": 0, "tint_color": "#64748b", "blur": 0, "feather": 0},
    "text": {"color": "white", "fontsize": 12, "ha": "center", "va": "center",
             "multialignment": "center", "rotation": 0},
    "callout": {"color": "black", "fontsize": 12, "ha": "center", "va": "center",
                "multialignment": "center", "rotation": 0,
                "bbox": {"facecolor": "white", "edgecolor": "black", "boxstyle": "round,pad=0.25"},
                "arrowprops": {"arrowstyle": "->", "color": "black", "linewidth": 1.5}},
    "outline": {"color": "white", "linewidth": 1.5, "facecolor": "none"},
    "marker": {"color": "white", "fontsize": 12, "ha": "center", "va": "center",
               "fontweight": "bold", "rotation": 0,
               "bbox": {"boxstyle": "circle,pad=0.25", "facecolor": "#0072B2", "edgecolor": "white"}},
    "legend": {"show": False, "loc": "upper right", "fontsize": 12},
    "regions": [], "items": [],
}


def _mapping(value, allowed, name):
    if not isinstance(value, dict) or set(value) - allowed:
        raise ValueError(f"Invalid {name} mapping or unknown keys")
    return value


def _number(value, name, minimum=None, maximum=None):
    if (type(value) not in (int, float) or not math.isfinite(value)
            or (minimum is not None and value < minimum)
            or (maximum is not None and value > maximum)):
        raise ValueError(f"Invalid finite numeric value for {name}")
    return float(value)


def _point(value, mode, size=None):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("Annotation coordinates require [x, y]")
    bounds = (1, 1) if mode == "normalized" else (size or (None, None))
    return tuple(_number(v, "coordinate", 0, bound) for v, bound in zip(value, bounds))


def _shape(spec, mode, size=None, *, region=False):
    kind = spec.get("type")
    if kind not in _SHAPES:
        raise ValueError("Unsupported annotation region/outline shape")
    extra = {"id"} if region else {"style", "label"}
    _mapping(spec, _SHAPES[kind] | {"type"} | extra, "annotation shape")
    if region and "id" in spec and (not isinstance(spec["id"], str) or not spec["id"].strip()):
        raise ValueError("Region id must be a nonempty string")
    if kind in ("rectangle", "ellipse"):
        a, b = (_point(spec.get(key), mode, size) for key in ("start", "end"))
        if a[0] == b[0] or a[1] == b[1]:
            raise ValueError("Annotation shape requires nonzero width and height")
    else:
        points = spec.get("points")
        minimum = 3 if kind == "polygon" else 2
        if not isinstance(points, list) or len(points) < minimum:
            raise ValueError("Annotation shape has too few points")
        p = [_point(v, mode, size) for v in points]
        if len(set(p)) < minimum:
            raise ValueError("Annotation shape has too few distinct points")
        if kind == "polygon":
            area = sum(x*y2 - y*x2 for (x,y), (x2,y2) in zip(p, p[1:]+p[:1]))
            if abs(area) <= 1e-12:
                raise ValueError("Annotation polygon has zero area")
        elif region:
            if _number(spec.get("width"), "polyline width", 0, 1 if mode == "normalized" else None) <= 0:
                raise ValueError("Mask polyline width must be positive")
        elif "width" in spec:
            raise ValueError("Use style.linewidth for an outline polyline")


def _text_options(style, kind):
    allowed = _TEXT | ({"arrowprops"} if kind == "callout" else set())
    options = dict(_mapping(style, allowed, f"{kind} style"))
    rotation = _number(options.pop("rotation", 0), "rotation")
    if options.get("bbox") is not None:
        _mapping(options["bbox"], _BOX, "annotation bbox")
    if "fontsize" in options:
        if _number(options["fontsize"], "fontsize", 0) <= 0:
            raise ValueError("fontsize must be positive")
    arrow = options.pop("arrowprops", None)
    if kind == "callout":
        _mapping(arrow, _ARROW, "arrowprops")
        FancyArrowPatch((0,0), (1,1), **arrow)
    options.update(rotation=rotation, rotation_mode="anchor", clip_on=True, usetex=False)
    Text(0, 0, "test", **options)
    return options, arrow


def _outline_options(style, kind):
    options = dict(_mapping(style, _OUTLINE, "outline style"))
    color = options.pop("color", "white")
    if kind == "polyline":
        if options.pop("facecolor", "none") != "none":
            raise ValueError("Polyline cannot have a facecolor")
        options["color"] = color
        Line2D([], [], **options)
    else:
        options["edgecolor"] = color
        Rectangle((0,0), 1, 1, **options)
    return options


def resolve_annotations(figure, global_style, size=None):
    """Resolve and validate the declarative schema; size is source pixels."""
    if "annotations" not in figure:
        return None
    local = _mapping(figure["annotations"], set(_DEFAULTS), "annotations")
    profile = _mapping(global_style.get("image_annotations", {}), set(_DEFAULTS)-{"regions","items"},
                       "global image_annotations")
    local_profile = _mapping(figure.get("style", {}).get("image_annotations", {}),
                             set(_DEFAULTS)-{"regions","items"}, "figure image_annotations")
    for layer in (profile, local_profile, local):
        for key in ("background", "text", "callout", "outline", "marker", "legend"):
            if key in layer and not isinstance(layer[key], dict):
                raise ValueError(f"annotations.{key} must be a mapping")
    cfg = merge(merge(merge(deepcopy(_DEFAULTS), profile), local_profile), local)
    mode = cfg["coordinates"]
    if mode not in ("normalized", "pixels"):
        raise ValueError("annotations.coordinates must be normalized or pixels")
    if _number(cfg["dpi"], "annotation dpi", 0, 2400) <= 0:
        raise ValueError("annotation dpi must be positive")
    bg = _mapping(cfg["background"], set(_DEFAULTS["background"]), "background")
    for k in ("dim", "tint"):
        _number(bg[k], k, 0, 1)
    to_rgba(bg["tint_color"])
    for k in ("blur", "feather"):
        _number(bg[k], k, 0, 1 if mode == "normalized" else (max(size) if size else None))
    if not isinstance(cfg["regions"], list) or not isinstance(cfg["items"], list):
        raise ValueError("annotations.regions and items must be lists")
    ids = set()
    for r in cfg["regions"]:
        if not isinstance(r, dict):
            raise ValueError("Region must be a mapping")
        _shape(r, mode, size, region=True)
        if "id" in r:
            if r["id"] in ids:
                raise ValueError("Duplicate region id")
            ids.add(r["id"])
    try:
        for kind in ("text", "callout", "marker"):
            _text_options(cfg[kind], kind)
        _outline_options(cfg["outline"], "rectangle")
        legend = _mapping(cfg["legend"], _LEGEND, "annotation legend")
        if type(legend["show"]) is not bool:
            raise ValueError("legend.show must be boolean")
        if legend["show"]:
            # Validate loc, font and other artist kwargs with a disposable axes.
            Legend(Figure().add_subplot(), [], [], **{k:v for k,v in legend.items() if k != "show"})
        for item in cfg["items"]:
            if not isinstance(item, dict):
                raise ValueError("Annotation item must be a mapping")
            kind = item.get("type")
            if kind in _SHAPES:
                _shape(item, mode, size)
                _outline_options(merge(cfg["outline"], _mapping(item.get("style", {}), _OUTLINE, "outline style")), kind)
            elif kind in ("text", "callout", "marker"):
                allowed = {"type", "text", "position", "rotation", "style", "label"}
                if kind == "callout":
                    allowed.add("target")
                _mapping(item, allowed, "annotation item")
                if not isinstance(item.get("text"), str) or not item["text"].strip():
                    raise ValueError("Annotation text must be a nonempty string")
                _point(item.get("position"), mode, size)
                if kind == "callout":
                    _point(item.get("target"), mode, size)
                style = merge(cfg[kind], _mapping(item.get("style", {}), _TEXT | ({"arrowprops"} if kind == "callout" else set()), "text style"))
                if "rotation" in item:
                    style["rotation"] = item["rotation"]
                _text_options(style, kind)
            else:
                raise ValueError("Unsupported annotation item type")
            if "label" in item and (not isinstance(item["label"], str) or not item["label"].strip()):
                raise ValueError("Annotation legend label must be a nonempty string")
    except (TypeError, AttributeError, KeyError) as exc:
        raise ValueError(f"Invalid image annotation: {exc}") from exc
    return cfg


def coordinate_transform(mode, original_size, output_size):
    """Image-edge coordinates, top-left origin; pixel mode uses source size."""
    w, h = output_size
    ow, oh = original_size
    sx, sy = (w, h) if mode == "normalized" else (w/ow, h/oh)
    def point(p):
        return p[0]*sx, p[1]*sy
    def length(n):
        return n*min(sx, sy)
    return point, length


def _draw_items(ax, cfg, point):
    handles = {}
    for item in cfg["items"]:
        kind = item["type"]
        label = item.get("label")
        if kind in _SHAPES:
            style = _outline_options(merge(cfg["outline"], item.get("style", {})), kind)
            if kind in ("rectangle", "ellipse"):
                a, b = point(item["start"]), point(item["end"])
                x, y = min(a[0],b[0]), min(a[1],b[1])
                w, h = abs(a[0]-b[0]), abs(a[1]-b[1])
                artist = (Rectangle((x,y),w,h,**style) if kind == "rectangle" else
                          Ellipse((x+w/2,y+h/2),w,h,**style))
                ax.add_patch(artist)
            else:
                pts = [point(p) for p in item["points"]]
                if kind == "polygon":
                    artist = Polygon(pts, closed=True, **style)
                    ax.add_patch(artist)
                else:
                    artist = Line2D(*zip(*pts), **style)
                    ax.add_line(artist)
            color = item.get("style", {}).get("color", cfg["outline"]["color"])
        else:
            style = merge(cfg[kind], item.get("style", {}))
            if "rotation" in item:
                style["rotation"] = item["rotation"]
            opts, arrow = _text_options(style, kind)
            pos = point(item["position"])
            if kind == "callout":
                artist = ax.annotate(item["text"], xy=point(item["target"]), xytext=pos,
                                     xycoords="data", textcoords="data", arrowprops=arrow,
                                     annotation_clip=True, **opts)
            else:
                artist = ax.text(*pos, item["text"], **opts)
            color = style.get("color", "white")
            if kind == "marker":
                color = (style.get("bbox") or {}).get("facecolor", color)
                if label:
                    label = item["text"] + " — " + label
        if label:
            handles.setdefault(label, Line2D([], [], color=color, marker="o", linestyle="none"))
    if cfg["legend"]["show"] and handles:
        ax.legend(list(handles.values()), list(handles), **{k:v for k,v in cfg["legend"].items() if k!="show"})


def annotation_layer(size, cfg, point, rc=None):
    """Transparent annotation-only layer; source pixels never go through Agg."""
    w, h = size
    dpi = cfg["dpi"]
    # Preserve the user typography, but never let plot layout/export settings
    # or TeX execution control this independent raster canvas.
    fonts = {k:v for k,v in (rc or {}).items() if k.startswith("font.") or k.startswith("mathtext.")}
    with matplotlib.rc_context({**fonts, "text.usetex": False}):
        # Slight upward rounding prevents floating-point truncation by Agg.
        fig = Figure(figsize=(math.nextafter(w/dpi, math.inf), math.nextafter(h/dpi, math.inf)),
                     dpi=dpi, layout="none", facecolor=(0,0,0,0))
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes([0,0,1,1], facecolor=(0,0,0,0))
        ax.set(xlim=(0,w), ylim=(h,0))
        ax.set_axis_off()
        _draw_items(ax, cfg, point)
        canvas.draw()
        layer = Image.fromarray(__import__("numpy").asarray(canvas.buffer_rgba()).copy())
        if layer.size != size:
            raise ValueError("Annotation canvas did not preserve requested pixel dimensions")
        return layer


def annotate_image(image, cfg, original_size, rc=None):
    """Composite the processed background and transparent vector annotations."""
    alpha = "A" in image.getbands() or "transparency" in image.info
    base = image.convert("RGBA" if alpha else "RGB")
    point, length = coordinate_transform(cfg["coordinates"], original_size, base.size)
    mask = foreground_mask(base.size, cfg["regions"], point, length, cfg["background"]["feather"])
    base = process_background(base, mask, cfg["background"], length)
    if cfg["items"]:
        layer = annotation_layer(base.size, cfg, point, rc)
        result = Image.alpha_composite(base.convert("RGBA"), layer)
        # Compositing fully transparent pixels can discard hidden RGB values.
        # Paste only where the annotation layer actually covers a pixel.
        result = Image.composite(result, base.convert("RGBA"), layer.getchannel("A").point(lambda a: 255 if a else 0))
        return result if alpha else result.convert("RGB")
    return base
