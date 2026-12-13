"""Numbered hardware annotations and pixel-preserving external legend."""
import math
import numpy as np
from PIL import Image
import matplotlib
import matplotlib.patheffects as pe
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyBboxPatch
from matplotlib.text import Text

BADGE = {"radius": 23, "facecolor": "#173C55", "edgecolor": "#FFFFFF",
         "linewidth": 2.7, "color": "#FFFFFF", "fontsize": 27, "fontweight": "bold"}
LEADER = {"color": "#FFFFFF", "linewidth": 2.7, "stroke_color": "#173C55",
          "stroke_width": 4.8, "stroke_alpha": .55, "endpoint_radius": 4.7,
          "endpoint_edgecolor": "#173C55", "endpoint_linewidth": .8}
CANVAS = {"margin": 0, "gap": 15, "background": "white"}
EXTERNAL = {"placement": "inside", "width": 365, "padding": 18,
            "radius": 12, "border_width": 1.5, "separator_color": "#C7D1DB",
            "separator_width": 1, "fontweight": "semibold",
            "linespacing": 1.2}
EXTERNAL_KEYS = set(EXTERNAL)


def scale_for(cfg, size):
    height = cfg["reference_height"]
    return size[1] / height if height is not None else 1.


def geometry(cfg, size):
    """Output dimensions and photo rectangle; all units are final pixels."""
    w, h = size
    scale = scale_for(cfg, size)
    margin = round(cfg["canvas"]["margin"] * scale)
    external = (cfg["legend"]["show"] and cfg["legend"]["placement"] == "right"
                and bool(badge_entries(cfg)))
    gap = round(cfg["canvas"]["gap"] * scale) if external else 0
    width = max(1, round(cfg["legend"]["width"] * scale)) if external else 0
    if external and (width <= 2 * cfg["legend"]["padding"] * scale +
                     2 * cfg["badge"]["radius"] * scale + 4):
        raise ValueError("External annotation legend is too narrow")
    return (w + 2*margin + gap + width, h + 2*margin), (margin, margin, w, h), gap, width


def badge_entries(cfg):
    """First occurrence defines order; repeated component IDs deduplicate."""
    entries = {}
    for item in cfg["items"]:
        if item.get("type") == "badge" and item.get("label"):
            number = item["text"]
            label = item["label"]
            if number in entries and entries[number] != label:
                raise ValueError("Conflicting labels for annotation badge " + number)
            entries[number] = label
    return list(entries.items())


def validate_style(cfg, mapping, number):
    for group, defaults in (("badge", BADGE), ("leader", LEADER), ("canvas", CANVAS)):
        values = mapping(cfg[group], set(defaults), group)
        for key, default in defaults.items():
            value = values[key]
            if key == "fontweight":
                Text(0, 0, "1", fontweight=value)
            elif isinstance(default, (float, int)):
                n = number(value, f"{group}.{key}", 0,
                           1 if key == "stroke_alpha" else None)
                if key in ("radius", "fontsize") and n <= 0:
                    raise ValueError(f"{group}.{key} must be positive")
            else:
                to_rgba(value)
    if cfg["reference_height"] is not None and number(
            cfg["reference_height"], "reference_height", 0) <= 0:
        raise ValueError("reference_height must be positive")
    lg = cfg["legend"]
    if lg["placement"] not in ("inside", "right"):
        raise ValueError("legend.placement must be inside or right")
    for key in ("width", "padding", "radius", "border_width", "separator_width", "linespacing"):
        v = number(lg[key], f"legend.{key}", 0)
        if key in ("width", "linespacing") and v <= 0:
            raise ValueError(f"legend.{key} must be positive")
    to_rgba(lg["separator_color"])
    Text(0, 0, "test", fontweight=lg["fontweight"])


def draw_badge(ax, pos, number, style, scale, dpi, *, legend=False):
    """Fixed-radius circular badge, independent of digit count."""
    def pt(v):
        return v * scale * 72 / dpi
    ax.add_patch(Circle(pos, style["radius"]*scale,
                        facecolor=style["facecolor"], edgecolor="none" if legend else style["edgecolor"],
                        linewidth=0 if legend else pt(style["linewidth"]), zorder=10))
    ax.text(*pos, number, ha="center", va="center", color=style["color"],
            fontsize=pt(style["fontsize"]), fontweight=style["fontweight"],
            clip_on=True, usetex=False, zorder=11)


def draw_leader(ax, path, style, scale, dpi):
    def pt(v):
        return v * scale * 72 / dpi
    line = Line2D(*zip(*path), color=style["color"], linewidth=pt(style["linewidth"]),
                  solid_capstyle="round", solid_joinstyle="round", zorder=7)
    if style["stroke_width"]:
        line.set_path_effects([pe.Stroke(linewidth=pt(style["stroke_width"]),
                                         foreground=style["stroke_color"],
                                         alpha=style["stroke_alpha"]), pe.Normal()])
    ax.add_line(line)
    if style["endpoint_radius"]:
        ax.add_patch(Circle(path[-1], style["endpoint_radius"]*scale,
                            facecolor=style["color"], edgecolor=style["endpoint_edgecolor"],
                            linewidth=pt(style["endpoint_linewidth"]), zorder=8))


def decorate_canvas(photo, cfg, rc=None):
    """Add margins and optional numbered legend without resampling the photo."""
    size, rect, gap, width = geometry(cfg, photo.size)
    x, y, w, h = rect
    if size == photo.size:
        return photo
    rgba = tuple(round(v*255) for v in to_rgba(cfg["canvas"]["background"]))
    mode = photo.mode
    background = Image.new("RGBA", size, rgba)
    background.paste(photo.convert("RGBA"), (x,y))
    if not width:
        return background if mode == "RGBA" else background.convert("RGB")
    lg = cfg["legend"]
    entries = badge_entries(cfg)
    scale = scale_for(cfg, photo.size)
    dpi = cfg["dpi"]
    fonts = {k:v for k,v in (rc or {}).items() if k.startswith("font.") or k.startswith("mathtext.")}
    with matplotlib.rc_context({**fonts, "text.usetex": False}):
        fig = Figure(figsize=(math.nextafter(width/dpi, math.inf), math.nextafter(h/dpi, math.inf)),
                     dpi=dpi, layout="none", facecolor=(0,0,0,0))
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes([0,0,1,1], facecolor=(0,0,0,0))
        ax.set(xlim=(0,width), ylim=(h,0))
        ax.set_axis_off()
        def pt(v):
            return v * scale * 72 / dpi
        navy = cfg["badge"]["facecolor"]
        pad = lg["padding"] * scale
        inset = max(1, lg["border_width"]*scale)
        radius = min(lg["radius"]*scale, width/4, h/4)
        ax.add_patch(FancyBboxPatch((inset,inset),width-2*inset,h-2*inset,
                                   boxstyle=f"round,pad=0,rounding_size={radius}",
                                   facecolor=lg.get("facecolor","#FAFBFC"),
                                   edgecolor=lg.get("edgecolor",navy), linewidth=pt(lg["border_width"])))
        row_h = (h-2*pad)/len(entries)
        if row_h <= 0:
            raise ValueError("External annotation legend has no vertical space")
        badge = dict(cfg["badge"])
        badge["radius"] = min(badge["radius"], row_h/(2.5*scale))
        badge["fontsize"] = min(badge["fontsize"], badge["radius"]*1.25)
        center_x = pad + badge["radius"]*scale
        text_x = center_x + badge["radius"]*scale + 15*scale
        available = width - pad - text_x
        if available <= 0:
            raise ValueError("External annotation legend has no label space")
        labels = []
        for i,(number,label) in enumerate(entries):
            cy = pad+(i+.5)*row_h
            draw_badge(ax, (center_x,cy), number, badge, scale,dpi,legend=True)
            labels.append(ax.text(text_x,cy,label,ha="left",va="center",clip_on=True,
                                  color=lg.get("labelcolor","#101F2F"),
                                  fontsize=lg["fontsize"]*scale,
                                  fontweight=lg["fontweight"], linespacing=lg["linespacing"],
                                  usetex=False,zorder=12))
            if i+1 < len(entries):
                sy = pad+(i+1)*row_h
                ax.plot([pad,width-pad],[sy,sy],color=lg["separator_color"],
                        lw=pt(lg["separator_width"]),zorder=4)
        canvas.draw()
        renderer = canvas.get_renderer()
        # One shared size avoids visually inconsistent legend rows.
        shrink = 1.
        for text in labels:
            box = text.get_window_extent(renderer)
            shrink = min(shrink, available/max(box.width,1), row_h*.85/max(box.height,1))
        if shrink < 1:
            for text in labels:
                text.set_fontsize(text.get_fontsize()*shrink)
            canvas.draw()
        layer = Image.fromarray(np.asarray(canvas.buffer_rgba()).copy())
        if layer.size != (width,h):
            raise ValueError("External annotation legend canvas size mismatch")
        background.alpha_composite(layer, (x+w+gap,y))
    return background if mode == "RGBA" else background.convert("RGB")
