from thesis_tools.extraction_context import ExtractionContext


def test_context_scope_and_metadata():
    calls = []
    def factory():
        calls.append(1)
        return [1, 2]
    first = ExtractionContext()
    first.begin_dataset(0, "a")
    assert first.get_or_compute("key", factory) == [1, 2]
    first.record_metadata("n", 2)
    first.begin_dataset(1, "a")
    assert first.get_or_compute("key", factory) == [1, 2]
    assert first.snapshot()["datasets"][1]["values"] == {}
    assert len(calls) == 1
    ExtractionContext().get_or_compute("key", factory)
    assert len(calls) == 2
