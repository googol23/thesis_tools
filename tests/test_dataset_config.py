from pathlib import Path
import shutil
import json
import numpy as np
import yaml
from thesis_tools.dataset_config import DatasetConfig
from thesis_tools.plotting import render
from thesis_tools.registry import classify

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_resolved_configuration():
    figure = {"type": "line", "source_defaults": {"format": "python", "parameters": {"a": 1, "b": 2}},
              "parameters": {"linewidth": 2}}
    style = {"plot_types": {"line": {"linewidth": 1, "marker": "o"}}}
    ds = {"id": "a", "source": {"file": "a.txt", "parameters": {"b": 3}},
          "style": {"marker": "s"}, "label": "A"}
    config = DatasetConfig.from_mapping(ds, figure, style)
    assert config.source["parameters"] == {"a": 1, "b": 3}
    assert config.artist_options() == {"linewidth": 2, "marker": "s", "label": "A"}
    config.artist_options()["marker"] = "x"
    assert config.options["marker"] == "s"
    assert style["plot_types"]["line"]["marker"] == "o"


def test_enc_line_example(tmp_path, monkeypatch):
    from matplotlib.figure import Figure
    scripts = tmp_path / "extractors/chapter_02"
    scripts.mkdir(parents=True)
    for name in ("enc_model.py", "enc_extract.py"):
        shutil.copyfile(EXAMPLES / "generators/chapter_02" / name, scripts / name)
    (tmp_path / "M1UL1B2010092A2.txt").write_text("V X T X I\n150 0 -10 0 1e-7\n250 0 -10 0 2e-6\n")
    figure = next(iter(yaml.safe_load((EXAMPLES / "extractors/enc_4stages_figure.yaml").read_text())["figures"].values()))
    project = {"data": tmp_path, "extractors": scripts.parent, "output": tmp_path / "out",
               "style": {"plot_types": {"line": {"linewidth": 1.7}}}, "trust_extractors": True}
    assert classify(figure, project) == "configured"
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        ax = fig.axes[0]
        assert len(ax.lines) == 19
        assert ax.get_xscale() == ax.get_yscale() == "log"
        for i in range(4):
            total, current, marker, guide = ax.lines[3+4*i:7+4*i]
            assert total.get_color() == current.get_color() == marker.get_color()
            assert marker.get_xdata()[0] == 90
            np.testing.assert_allclose(marker.get_ydata()[0], guide.get_ydata()[-1])
            assert total.get_linewidth() == 1.7
            assert f"={marker.get_ydata()[0]:.0f} e" in total.get_label()
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, project)
    manifest = json.loads(output.with_name(output.name+".json").read_text())
    assert len([s for s in manifest["sources"] if s.get("role") == "extractor"]) == 19


def test_label_template_is_opt_in():
    import pytest
    figure = {"type": "line"}
    base = {"source": {"file": "a.txt"}, "label": r"$\\mu_{x}$"}
    cfg = DatasetConfig.from_mapping(base, figure, {})
    assert cfg.resolve_label({}).label == base["label"]
    cfg = DatasetConfig.from_mapping(dict(base, label_template="ENC={enc90:.0f} e"), figure, {})
    assert cfg.resolve_label({"enc90": 859.2}).label == "ENC=859 e"
    with pytest.raises(ValueError, match="missing label metadata"):
        cfg.resolve_label({})


def test_annotation_styles_are_not_artist_options():
    import pytest
    for kind in ("line", "errorbar"):
        for key in ("image_annotations", "overlay_styles"):
            for location in ("plot_types", "parameters", "dataset.style"):
                figure = {"type": kind}
                dataset = {"id": "test", "source": {}}
                style = {}
                if location == "plot_types":
                    style["plot_types"] = {kind: {key: {}}}
                elif location == "parameters":
                    figure["parameters"] = {key: {}}
                else:
                    dataset["style"] = {key: {}}
                with pytest.raises(ValueError, match=key + " is not an artist option"):
                    DatasetConfig.from_mapping(dataset, figure, style)


def test_global_annotation_styles_do_not_leak():
    style = {"image_annotations": {"dpi": 100},
             "overlay_styles": {"text": {"fontsize": 13}},
             "plot_types": {"errorbar": {"linewidth": 2}}}
    cfg = DatasetConfig.from_arrays("errorbar", global_style=style)
    assert cfg.artist_options() == {"linewidth": 2}
