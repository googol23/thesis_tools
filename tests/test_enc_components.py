"""Regression tests for the two ENC baseline conventions."""
from pathlib import Path
import runpy
import numpy as np
from thesis_tools.plotting import render

EXAMPLES = Path(__file__).resolve().parents[1] / "examples/generators"


def test_final_baseline(tmp_path):
    model = runpy.run_path(str(EXAMPLES / "chapter_02/enc_model.py"))
    iv = tmp_path / "iv.txt"
    iv.write_text("V X T X I\n150 0 -10 0 1e-7\n250 0 -10 0 2e-6\n")
    a, b = model["read_iv"](iv)
    assert model["read_final_iv"](iv) == b
    stage = model["components"](90, 42, 25, a, b, 1e13)
    final = model["components"](90, 42, 25, a, b, 1e13, baseline_mode="final")
    assert final[0] > stage[0]
    np.testing.assert_allclose(final[1:3], stage[1:3])
    q, k = 1.602176634e-19, 1.380649e-23
    scale = (263.15/293.15)**2*np.exp(-1.21/(2*8.617333262e-5)*(1/263.15-1/293.15))
    leak = (b + 4e-17*1e13*4.2*6.2*.032*scale)/1024
    expected = np.sqrt(.64*(4*k*263.15/1.5e6 + 4*k*263.15/20e6 + 2*q*(leak+18e-9))*90e-9)/q
    np.testing.assert_allclose(final[0], expected)
    np.testing.assert_allclose(final[3], np.sqrt(sum(x*x for x in final[:3])))


def test_components_render(tmp_path):
    for name in ("short", "long"):
        (tmp_path / (name+".txt")).write_text("V X T X I\n250 0 -10 0 2e-6\n")
    project = {"generators": EXAMPLES, "data": tmp_path, "output": tmp_path / "out",
               "style": {}, "trust_generators": True}
    figure = {"type": "python", "output": "components.pdf", "generator": {
        "script": "chapter_02/enc_components_90ns.py",
        "dependencies": ["chapter_02/enc_model.py"],
        "inputs": {"short": "short.txt", "long": "long.txt"},
        "parameters": {"modules": [
            {"name": "A", "iv": "short", "sensor_length_mm": 22, "cable_length_cm": 20},
            {"name": "B", "iv": "long", "sensor_length_mm": 124, "cable_length_cm": 40}]}}}
    assert render(figure, project).is_file()
