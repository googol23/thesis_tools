"""Resolved, independent configuration for one numerical dataset."""
from dataclasses import dataclass, field
from copy import deepcopy
from .config import merge

PLOT_TYPES = frozenset({"line", "scatter", "errorbar", "histogram_1d", "histogram_2d", "heatmap"})


@dataclass(frozen=True)
class DatasetConfig:
    id: str
    kind: str
    source: dict
    label: str | None = None
    axes: dict = field(default_factory=dict)
    options: dict = field(default_factory=dict)
    statistics: bool = False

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
        options = merge(style.get("plot_types", {}).get(kind, {}),
                        figure.get("parameters", {}))
        options = merge(options, dataset.get("style", {}))
        label = dataset.get("label", options.get("label"))
        if label is not None:
            options["label"] = label
        statistics = dataset.get("statistics", figure.get("statistics", False))
        if not isinstance(statistics, bool) or (statistics and kind != "histogram_1d"):
            raise ValueError("statistics must be boolean and is supported for histogram_1d")
        return cls(str(dataset.get("id", "")), kind, deepcopy(source), label,
                   deepcopy(dataset.get("axes", {})), deepcopy(options), statistics)

    def artist_options(self):
        return deepcopy(self.options)
