"""Ephemeral cache and JSON metadata scoped to one figure render."""
from copy import deepcopy
from dataclasses import dataclass, field
import json


@dataclass
class ExtractionContext:
    cache: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    shared_metadata: dict = field(default_factory=dict)
    _current: str | None = None

    def begin_dataset(self, index, dataset_id):
        self._current = str(index)
        self.metadata[self._current] = {"id": dataset_id, "values": {}}

    def select_dataset(self, index):
        key = str(index)
        if key not in self.metadata:
            raise ValueError("Unknown dataset")
        self._current = key

    def get_or_compute(self, key, factory):
        if key not in self.cache:
            self.cache[key] = factory()
        return self.cache[key]

    def record_metadata(self, name, value):
        if self._current is None:
            raise ValueError("No active dataset")
        json.dumps(value, allow_nan=False)
        self.metadata[self._current]["values"][name] = deepcopy(value)

    def record_shared(self, name, value):
        json.dumps(value, allow_nan=False)
        self.shared_metadata[name] = deepcopy(value)

    def snapshot(self):
        return deepcopy({"datasets": list(self.metadata.values()),
                         "shared": self.shared_metadata})
