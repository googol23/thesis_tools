from thesis_tools.registry import discover_used

def test_used_subset_preserves_mapping():
    original = {
        "stable": {"original_image": "images/a.png", "type": "line",
                   "datasets": [{"source": {"file": "data.csv"}}]},
        "unused": {"original_image": "images/b.png", "type": "static"},
        "missing": {"original_image": "images/missing.png"},
    }
    inventory = {"images": [
        {"image": "images/a.png", "usage": "used"},
        {"image": "images/b.png", "usage": "unused"},
        {"image": "images/c.png", "usage": "used"},
    ]}
    result = discover_used(inventory, original)["figures"]
    assert set(result) == {"stable", "images_c"}
    assert result["stable"] == original["stable"]
    assert len(original) == 3

def test_no_used_images():
    assert discover_used({"images": []}, {"old": {"original_image": "a.png"}})["figures"] == {}
