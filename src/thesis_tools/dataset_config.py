"""Resolved, independent configuration for one numerical dataset."""
from dataclasses import dataclass, field, replace
from string import Formatter
from copy import deepcopy
from .config import merge

PLOT_TYPES = frozenset({"line", "scatter", "errorbar", "histogram_1d", "histogram_2d", "heatmap"})


@dataclass(frozen=True)
class DatasetConfig:
    """Resolved data source and drawing options for one standard plot dataset.

    Use from_mapping for file-backed data or from_arrays for in-memory data.
    Options are Matplotlib keyword arguments specific to kind; see
    docs/plotting-api.md for the supported data and option contracts.
    """
    id: str
    kind: str
    source: dict
    label: str | None = None
    axes: dict = field(default_factory=dict)
    options: dict = field(default_factory=dict)
    statistics: bool = False
    label_template: str | None = None
    fit: dict | None = None
    fit_result: dict | None = None
    fit_draw_options: dict | None = None
    color_role: str | None = None
    color_source: str | None = None

    @classmethod
    def from_mapping(cls, dataset, figure, style):
        if not isinstance(dataset, dict):
            raise ValueError("Dataset must be a mapping")
        kind = dataset.get("type", figure["type"])
        if kind not in PLOT_TYPES:
            raise ValueError(f"Unsupported dataset plot type: {kind}")
        source = dataset.get("source")
        if not isinstance(source, dict):
            raise ValueError("Dataset requires a source mapping")
        # Shared extraction parameters are independent of artist options.
        source = merge(figure.get("source_defaults", {}), source)
        defaults = style.get("plot_types", {}).get(kind, {})
        parameters = figure.get("parameters", {})
        options = merge(defaults, parameters)
        local_style = dataset.get("style", {})
        if not isinstance(local_style, dict):
            raise ValueError("Dataset style must be a mapping")
        local_style = dict(local_style)
        # These are configuration sections, never Matplotlib artist kwargs.
        # Fail at the source rather than silently dropping a misplaced style.
        for location, mapping in ((f"plot_types.{kind}", defaults),
                                  ("parameters", parameters),
                                  ("dataset.style", local_style)):
            for key in ("image_annotations", "overlay_styles"):
                if key in mapping:
                    raise ValueError(f"{dataset.get('id', kind)}: {key} is not an artist option in "
                                     f"{location}; place it at the root of style.yaml "
                                     "or under figure.style")
        # Keep semantic controls separate from Matplotlib artist kwargs.
        role = local_style.pop("color_role", dataset.get("color_role"))
        options = merge(options, local_style)
        if role is not None:
            if not isinstance(role, str) or not role.strip():
                raise ValueError("color_role must be a nonempty string")
            if kind not in ("line", "scatter", "errorbar", "histogram_1d"):
                raise ValueError("color_role requires a single-color dataset")
        # A semantic role overrides inherited generic colors but never a
        # dataset's explicit color (including scatter face/edge controls).
        from .palette import has_explicit_color
        if has_explicit_color(kind, local_style):
            color_source = "explicit"
        elif role is not None:
            color_source = "semantic"
        elif has_explicit_color(kind, options):
            color_source = "inherited"
        else:
            color_source = None
        label = dataset.get("label", options.get("label"))
        if label is not None:
            options["label"] = label
        statistics = dataset.get("statistics", figure.get("statistics", False))
        if not isinstance(statistics, bool) or (statistics and kind != "histogram_1d"):
            raise ValueError("statistics must be boolean and is supported for histogram_1d")
        template = dataset.get("label_template", figure.get("label_template"))
        if template is not None and not isinstance(template, str):
            raise ValueError("label_template must be a string")
        fit = dataset.get("fit", figure.get("fit"))
        if fit is not None:
            if kind != "histogram_1d":
                raise ValueError("fit is supported only for histogram_1d")
            from .fitting import validate_fit_config
            fit = validate_fit_config(fit)
        return cls(str(dataset.get("id", "")), kind, deepcopy(source), label,
                   deepcopy(dataset.get("axes", {})), deepcopy(options), statistics, template, deepcopy(fit),
                   color_role=role, color_source=color_source)

    @classmethod
    def from_arrays(cls, kind, *, id="", label=None, style=None, parameters=None,
                    axes=None, statistics=False, label_template=None, fit=None,
                    color_role=None, global_style=None):
        """Resolve configuration for arrays supplied by a Python caller.

        No file, extractor or project configuration is required. The same
        precedence and validation as from_mapping apply. Pass the same global
        style to draw_figure to apply the figure settings and palette.
        """
        local = dict(style or {})
        if color_role is not None:
            local["color_role"] = color_role
        dataset = {"id": id, "source": {}, "style": local,
                   "axes": dict(axes or {}), "statistics": statistics,
                   "label_template": label_template, "fit": fit}
        if label is not None:
            dataset["label"] = label
        return cls.from_mapping(dataset,
                                {"type": kind, "parameters": dict(parameters or {})},
                                global_style or {})

    def artist_options(self):
        return deepcopy(self.options)

    def resolve_label(self, metadata):
        if self.label_template is None:
            return self
        for _, name, spec, conversion in Formatter().parse(self.label_template):
            if name is not None and (not name.isidentifier() or name not in metadata or conversion or "{" in spec or "}" in spec):
                raise ValueError(f"{self.id}: invalid or missing label metadata {name!r}")
            if name is not None and not isinstance(metadata[name], (str, int, float, bool)):
                raise ValueError(f"{self.id}: label metadata must be scalar")
        label = self.label_template.format_map(metadata)
        return replace(self, label=label, options={**self.options, "label": label})
