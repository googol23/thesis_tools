"""Semantic colors and a deterministic per-figure categorical cycle."""
from dataclasses import replace
from matplotlib.colors import is_color_like, to_hex, to_rgba
from cycler import cycler

SINGLE_COLOR_TYPES = frozenset({"line", "scatter", "errorbar", "histogram_1d"})


def has_explicit_color(kind, options):
    keys = ("color", "c", "facecolor", "facecolors", "edgecolor", "edgecolors") if kind == "scatter" else (
        ("color", "facecolor", "edgecolor") if kind == "histogram_1d" else ("color", "c"))
    # 'none' is a transparency instruction, not a categorical color.
    return any(options.get(k) is not None and
               not (isinstance(options[k], str) and options[k].lower() in ("none", "face"))
               for k in keys)


def _color(value):
    # Reject C0 etc.: semantic colors must not depend on rcParams.
    if not isinstance(value, str) or (value.startswith("C") and value[1:].isdigit()) or not is_color_like(value):
        raise ValueError(f"Invalid fixed palette color: {value!r}")
    if to_rgba(value)[3] == 0:
        raise ValueError("Palette colors must not be transparent")
    return value


def resolve_palette(style):
    spec = style.get("palette", {})
    if not isinstance(spec, dict) or set(spec) - {"semantic", "cycle", "assignment"}:
        raise ValueError("palette supports semantic, cycle and assignment")
    assignment = spec.get("assignment", "cycle")
    if assignment not in ("cycle", "proximity"):
        raise ValueError("palette.assignment must be cycle or proximity")
    semantic = spec.get("semantic", {})
    cycle = spec.get("cycle", [])
    if not isinstance(semantic, dict) or any(not isinstance(k, str) or not k.strip() for k in semantic):
        raise ValueError("palette.semantic must map nonempty roles to colors")
    if not isinstance(cycle, list):
        raise ValueError("palette.cycle must be a list of colors")
    if assignment == "proximity" and not cycle:
        raise ValueError("palette.assignment: proximity requires a nonempty palette.cycle")
    return {"semantic": {k: _color(v) for k, v in semantic.items()},
            "cycle": [_color(v) for v in cycle], "assignment": assignment}


def _apply_color(cfg, color, source):
    options = dict(cfg.options)
    if cfg.kind == "scatter":
        # Preserve hollow markers; color their outline instead of filling.
        hollow = any(isinstance(options.get(k), str) and options[k].lower() == "none"
                     for k in ("facecolor", "facecolors"))
        for key in ("color", "c", "facecolor", "facecolors", "edgecolor", "edgecolors"):
            options.pop(key, None)
        if hollow:
            options.update(facecolors="none", edgecolors=color)
        else:
            options["color"] = color
    elif cfg.kind == "histogram_1d":
        for key in ("color", "facecolor", "edgecolor"):
            if not (isinstance(options.get(key), str) and options[key].lower() == "none"):
                options.pop(key, None)
        options["color"] = color
    else:
        options.pop("c", None)
        options["color"] = color
    return replace(cfg, options=options, color_source=source)


def assign_colors(configs, palette):
    """Fixed roles and explicit colors never advance the automatic cycle."""
    result = []
    index = 0
    cycle = palette["cycle"]
    for cfg in configs:
        if cfg.kind not in SINGLE_COLOR_TYPES:
            result.append(cfg)
            continue
        if cfg.color_role is not None and cfg.color_role not in palette["semantic"]:
            raise ValueError(f"{cfg.id}: unknown color_role {cfg.color_role!r}")
        if cfg.color_source == "semantic":
            cfg = _apply_color(cfg, palette["semantic"][cfg.color_role], "semantic")
        elif cfg.color_source is None and cycle:
            cfg = _apply_color(cfg, cycle[index % len(cycle)], "cycle")
            index += 1
        result.append(cfg)
    return result


def assign_proximity_colors(pairs, palette, axes=None):
    """Reassign automatic curve colors only; fixed colors remain constraints."""
    from .proximity import optimize_colors

    pairs = list(pairs)
    indices = [i for i, (cfg, _) in enumerate(pairs)
               if cfg.kind in ("line", "errorbar")]
    if not indices:
        return pairs
    # Matplotlib's Cn references are relative to the configured palette.
    def rgba(value):
        if isinstance(value, str) and value.startswith("C") and value[1:].isdigit():
            value = palette["cycle"][int(value[1:]) % len(palette["cycle"])]
        try:
            return to_rgba(value)
        except (ValueError, TypeError):
            return None

    curves, fixed, auto, baseline, selected = [], {}, [], [], []
    for i in indices:
        cfg, data = pairs[i]
        value = cfg.options.get("color", cfg.options.get("c"))
        color = rgba(value) if value is not None else None
        if color is None or color[3] == 0:
            continue
        j = len(curves)
        curves.append(data)
        selected.append(i)
        if cfg.color_source == "cycle":
            auto.append(j)
            baseline.append(color)
        else:
            fixed[j] = color
    if not auto:
        return pairs
    colors = list(dict.fromkeys(to_rgba(c) for c in palette["cycle"]))
    assigned = optimize_colors(curves, colors, auto, fixed, baseline, axes or {})
    if assigned is None:
        return pairs
    for j, k in zip(auto, assigned):
        i = selected[j]
        cfg, data = pairs[i]
        # Keep the original configured color spelling in provenance.
        color = next(c for c in palette["cycle"] if to_rgba(c) == colors[k])
        pairs[i] = (_apply_color(cfg, color, "proximity"), data)
    return pairs


def palette_rcparams(style, palette):
    rc = dict(style.get("rcParams", {}))
    if palette["cycle"]:
        rc["axes.prop_cycle"] = cycler(color=palette["cycle"])
    return rc


def color_metadata(cfg):
    if cfg.kind not in SINGLE_COLOR_TYPES:
        return {}
    result = {"color_role": cfg.color_role,
              "color_source": cfg.color_source or "matplotlib"}
    for key in ("edgecolors", "edgecolor", "color", "c", "facecolors", "facecolor"):
        value = cfg.options.get(key)
        if isinstance(value, str) and value.lower() not in ("none", "face") and is_color_like(value):
            result["resolved_color"] = value
            if not (value.startswith("C") and value[1:].isdigit()):
                result["resolved_color_hex"] = to_hex(value, keep_alpha=to_rgba(value)[3] != 1)
            break
    return result
