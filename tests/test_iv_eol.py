import json
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest
import yaml

from thesis_tools.data import load_dataset
from thesis_tools.plotting import render
from thesis_tools.registry import classify

EXAMPLES = Path(__file__).resolve().parents[1] / "examples/extractors"


@pytest.fixture
def mock_db(monkeypatch):
    connections = []
    db = ModuleType("sts_db_api.db_api")
    package = ModuleType("sts_db_api")
    package.__path__ = []
    monkeypatch.setitem(sys.modules, "sts_db_api", package)
    monkeypatch.setitem(sys.modules, "sts_db_api.db_api", db)
    inventory = {"L1": ["MODT0012", "MODT0021", "MODT0031", "MODT0041"],
                 "L2": ["MODT0051"], "EMPTY": []}
    sensors = {"MODT0012": "10000", "MODT0021": "10001",
               "MODT0031": "10002", "MODT0041": "10003", "MODT0051": "10001"}

    class Connection:
        closed = False

        def close(self):
            self.closed = True

    setattr(db, "get_conn", lambda: connections.append(Connection()) or connections[-1])
    setattr(db, "list_ladder_names", lambda conn: list(inventory))
    def latest_modules(ladder, conn):
        if not inventory[ladder]:
            raise ValueError(f"No modules found for ladder {ladder}.")
        return inventory[ladder]

    setattr(db, "get_latest_modules_for_ladder", latest_modules)
    setattr(db, "get_module_sensor", lambda module, conn: sensors.get(module))
    return db, connections


def make_iv(root, sensor, day, voltage, current):
    folder = root / sensor
    folder.mkdir(exist_ok=True)
    (folder / f"{sensor}_QCM_IV_Bulk_{day}_12-00-00.txt").write_text(
        f"V X T X I\n150 0 20 0 9e-6\n{voltage} 0 20 0 {current}\n")


def test_eol_overlay(tmp_path, monkeypatch, mock_db):
    from matplotlib.figure import Figure
    root = tmp_path / "iv"
    root.mkdir()
    for i, voltage in enumerate((200, 250, 350, 500)):
        make_iv(root, f"1000{i}", "240101", voltage, 62e-9)
    make_iv(root, "10000", "240102", 200, 124e-9)
    make_iv(root, "99999", "240102", 200, 999e-9)  # unrelated sensor
    project = {"data": tmp_path, "extractors": EXAMPLES, "output": tmp_path / "out",
               "style": {}, "trust_extractors": True}
    figure = next(iter(yaml.safe_load((EXAMPLES / "iv_eol_figure.yaml").read_text())["figures"].values()))
    figure["source_defaults"]["file"] = "iv"
    assert classify(figure, project) == "configured"
    source = dict(figure["source_defaults"], parameters={"voltage": 200})
    np.testing.assert_allclose(load_dataset(source, tmp_path, project=project)["x"], [2/22])
    original = Figure.savefig
    def inspect(fig, *args, **kwargs):
        ax = fig.axes[0]
        labels = [t.get_text() for t in ax.get_legend().get_texts()]
        assert len(labels) == 4 and all("N=1" in label for label in labels)
        assert len(ax.patches) == 4
        for patch in ax.patches[1:]:
            np.testing.assert_allclose(patch.get_xy()[:, 0], ax.patches[0].get_xy()[:, 0])
        return original(fig, *args, **kwargs)
    monkeypatch.setattr(Figure, "savefig", inspect)
    output = render(figure, project)
    record = json.loads(output.with_name(output.name+".json").read_text())
    directories = [s for s in record["sources"] if s.get("input_kind") == "directory"]
    assert len(directories) == 4 and all(len(s["files"]) == 6 for s in directories)
    assert all(conn.closed for conn in mock_db[1])
    assert len(mock_db[1]) == 2  # one direct load, one entire render
    shared = list(record["extraction_metadata"]["shared"].values())
    assert len(shared) == 1
    assert shared[0]["selected_sensor_ids"] == ["10000", "10001", "10002", "10003"]
    assert len(shared[0]["consumed_files"]) == 4
    assert len(shared[0]["module_sensor_associations"]) == 5
    assert shared[0]["entries_by_voltage"] == {"200": 1, "250": 1, "350": 1, "500": 1}
    from hashlib import sha256
    for entry in shared[0]["consumed_files"]:
        assert entry["sha256"] == sha256(Path(entry["path"]).read_bytes()).hexdigest()
    render(figure, project, overwrite=True)
    assert len(mock_db[1]) == 3  # new render, new collection


def test_empty_voltage(tmp_path, mock_db):
    source = {"format": "python", "file": ".", "input_kind": "directory",
              "script": "chapter_02/iv_histogram_eol.py", "parameters": {"voltage": 500}}
    with pytest.warns(UserWarning, match="IV directory does not exist"), pytest.raises(ValueError, match="No valid IV"):
        load_dataset(source, tmp_path, project={"extractors": EXAMPLES, "trust_extractors": True})
    assert mock_db[1][0].closed


def test_latest_modules_and_files_only(tmp_path, mock_db):
    db, connections = mock_db
    setattr(db, "get_latest_modules_for_ladder", lambda ladder, conn: (
        ["MODT0012"] if ladder == "L1" else []))
    def sensor_for_latest(module, conn):
        assert module == "MODT0012"  # never inspect a superseded revision
        return "10000"

    setattr(db, "get_module_sensor", sensor_for_latest)
    root = tmp_path / "iv"
    root.mkdir()
    make_iv(root, "10000", "240101", 200, 62e-9)
    make_iv(root, "10000", "240102", 250, 124e-9)
    make_iv(root, "10001", "240103", 200, 62e-9)
    source = {"format": "python", "file": "iv", "input_kind": "directory",
              "script": "chapter_02/iv_histogram_eol.py", "parameters": {"voltage": 250}}
    result = load_dataset(source, tmp_path, project={"extractors": EXAMPLES, "trust_extractors": True})
    np.testing.assert_allclose(result["x"], [2 / 22])
    source["parameters"]["voltage"] = 200
    with pytest.raises(ValueError, match="No valid IV"):
        load_dataset(source, tmp_path, project={"extractors": EXAMPLES, "trust_extractors": True})
    make_iv(root, "10000", "240103", 300, 62e-9)
    source["parameters"]["voltage"] = 250
    with pytest.warns(UserWarning, match="Unsupported final voltage"), pytest.raises(ValueError, match="No valid IV"):
        load_dataset(source, tmp_path, project={"extractors": EXAMPLES, "trust_extractors": True})
    assert all(conn.closed for conn in connections)


def test_missing_sensor_and_db_error(tmp_path, mock_db):
    db, connections = mock_db
    setattr(db, "get_module_sensor", lambda module, conn: None)
    root = tmp_path / "iv"
    root.mkdir()
    with pytest.warns(UserWarning, match="no associated sensor"), pytest.raises(ValueError, match="No valid sensors"):
        load_dataset({"format": "python", "file": "iv", "input_kind": "directory",
                      "script": "chapter_02/iv_histogram_eol.py",
                      "parameters": {"voltage": 200}}, tmp_path,
                     project={"extractors": EXAMPLES, "trust_extractors": True})
    assert connections[-1].closed
    setattr(db, "list_ladder_names", lambda conn: (_ for _ in ()).throw(RuntimeError("DB unavailable")))
    with pytest.raises(RuntimeError, match="DB unavailable"):
        load_dataset({"format": "python", "file": "iv", "input_kind": "directory",
                      "script": "chapter_02/iv_histogram_eol.py",
                      "parameters": {"voltage": 200}}, tmp_path,
                     project={"extractors": EXAMPLES, "trust_extractors": True})
    assert connections[-1].closed


def test_iv_at_voltage(tmp_path, mock_db):
    root = tmp_path / "iv"
    root.mkdir()
    for i, voltage in enumerate((200, 250, 350, 500)):
        make_iv(root, f"1000{i}", "240101", voltage, 62e-9)
    make_iv(root, "99999", "240101", 200, 99e-6)
    # Latest matching row is used; final voltage need not be an EOL target.
    (root / "10000" / "10000_QCM_IV_Bulk_240102_12-00-00.txt").write_text(
        "V X T X I\n150 0 20 0 1e-6\n150 0 20 0 2e-6\n180 0 20 0 99e-6\n")
    project = {"data": tmp_path, "extractors": EXAMPLES, "output": tmp_path / "out",
               "style": {}, "trust_extractors": True}
    figure = next(iter(yaml.safe_load((EXAMPLES / "iv_150v_figure.yaml").read_text())["figures"].values()))
    figure["source_defaults"]["file"] = "iv"
    assert classify(figure, project) == "configured"
    output = render(figure, project)
    record = json.loads(output.with_name(output.name + ".json").read_text())
    shared = next(iter(record["extraction_metadata"]["shared"].values()))
    assert shared["entries_by_voltage"] == {"150": 4}
    assert shared["measurement"] == "at_voltage"
    assert shared["consumed_files"][0]["row_index"] == 1
    assert shared["consumed_files"][0]["measured_voltage"] == 150
    stats = record["extraction_metadata"]["datasets"][0]["values"]
    expected = [2000/(62*22), 9000/(62*22), 9000/(62*42), 9000/(62*62)]
    assert stats["mean"] == pytest.approx(np.mean(expected))
    assert stats["sigma"] == pytest.approx(np.std(expected, ddof=1))
    assert len(mock_db[1]) == 1 and mock_db[1][0].closed


def test_eol_projection(tmp_path, mock_db):
    from hashlib import sha256
    root = tmp_path / "iv"
    root.mkdir()
    for i, voltage in enumerate((200, 250, 350, 500)):
        make_iv(root, f"1000{i}", "240101", voltage, 62e-9)
    # Distinct measurement temperature from the damage reference temperature.
    (root / "10000" / "10000_QCM_IV_Bulk_240102_12-00-00.txt").write_text(
        "V X T X I\n150 0 20 0 9e-6\n200 0 10 0 124e-9\n")
    library = EXAMPLES.parent / "generators" / "chapter_02"
    project = {"data": tmp_path, "extractors": EXAMPLES, "library": library,
               "output": tmp_path / "out", "style": {}, "trust_extractors": True}
    figure = next(iter(yaml.safe_load((EXAMPLES / "iv_projected_eol_figure.yaml").read_text())["figures"].values()))
    figure["source_defaults"]["file"] = "iv"
    assert classify(figure, project) == "configured"
    output = render(figure, project)
    record = json.loads(output.with_name(output.name + ".json").read_text())
    shared = next(iter(record["extraction_metadata"]["shared"].values()))
    assert len(record["extraction_metadata"]["shared"]) == 1
    assert len(mock_db[1]) == 1 and mock_db[1][0].closed
    constants = shared["projection"]["constants"]
    assert constants["fluence_neq_cm2"] == 1e13
    config_path = EXAMPLES / "chapter_02" / "iv_physics.yaml"
    assert shared["projection"]["sha256"] == sha256(config_path.read_bytes()).hexdigest()
    assert shared["consumed_files"][0]["measured_temperature_c"] == 10.
    def scale(source, target):
        a, b = source + 273.15, target + 273.15
        return (b/a)**2 * np.exp(-1.21/(2*8.617333262e-5)*(1/b-1/a))
    radiation_density = 128. * scale(20, -10)
    expected = radiation_density + (2/22) * scale(10, -10)
    stats = record["extraction_metadata"]["datasets"][0]["values"]
    assert stats["mean"] == pytest.approx(expected)
    assert stats["entries"] == 1
    assert any(s.get("role") == "extractor_dependency" and
               s["path"].endswith("iv_physics.yaml") for s in record["sources"])


def test_projection_configuration_is_editable(tmp_path, mock_db):
    from shutil import copyfile
    local = tmp_path / "extractors"
    local.mkdir()
    for name in ("iv_helpers.py", "iv_histogram_eol.py"):
        copyfile(EXAMPLES / "chapter_02" / name, local / name)
    constants = yaml.safe_load((EXAMPLES / "chapter_02" / "iv_physics.yaml").read_text())
    constants["eol_projection"]["fluence_neq_cm2"] = 0.
    (local / "iv_physics.yaml").write_text(yaml.safe_dump(constants))
    root = tmp_path / "iv"
    root.mkdir()
    for i in range(4):
        make_iv(root, f"1000{i}", "240101", 200, 62e-9)
    project = {"extractors": local, "library": EXAMPLES.parent / "generators" / "chapter_02",
               "trust_extractors": True}
    source = {"format": "python", "file": "iv", "input_kind": "directory",
              "script": "iv_histogram_eol.py", "parameters": {"voltage": 200, "projection": "eol"}}
    corrected = load_dataset(source, tmp_path, project=project)["x"]
    source["parameters"]["projection"] = "none"
    raw = load_dataset(source, tmp_path, project=project)["x"]
    scale = (263.15/293.15)**2 * np.exp(-1.21/(2*8.617333262e-5)*(1/263.15-1/293.15))
    np.testing.assert_allclose(corrected, raw * scale)
    constants["eol_projection"]["sensor_thickness_mm"] = -1
    (local / "iv_physics.yaml").write_text(yaml.safe_dump(constants))
    source["parameters"]["projection"] = "eol"
    with pytest.raises(ValueError, match="Invalid EOL projection constants"):
        load_dataset(source, tmp_path, project=project)


def test_iv_availability_report(tmp_path, mock_db, monkeypatch, capsys):
    from thesis_tools.script_loader import script_namespace
    root = tmp_path / "iv"
    root.mkdir()
    make_iv(root, "10000", "240101", 200, 62e-9)
    make_iv(root, "10000", "240102", 499, 124e-9)
    make_iv(root, "10001", "240101", 250, 62e-9)
    (root / "10002").mkdir()  # missing file
    make_iv(root, "99999", "240101", 500, 62e-9)  # unrelated
    script = EXAMPLES / "chapter_02" / "iv_report.py"
    with script_namespace(script, {}, []) as ns:
        report = ns["build_report"](root)
        summary = report["summary"]
        assert summary["unique_selected_sensors"] == 4
        assert summary["module_associations"] == 5
        assert summary["matching_files"] == 2
        assert summary["eligible_150v"] == 2
        assert summary["eligible_eol"] == 1
        assert summary["status_counts"] == {"missing_directory": 1, "missing_file": 1,
                                             "unsupported_final_voltage": 1, "valid_eol": 1}
        assert summary["unsupported_final_voltages"] == {"499": 1}
        details = summary["unsupported_final_voltage_details"]
        assert len(details) == 1
        assert details[0]["sensor_uid"] == "10000"
        assert details[0]["module_names"] == ["MODT0012"]
        assert details[0]["final_voltage_v"] == 499
        assert details[0]["has_150v"] is True
        assert report["sensors"][0]["final_voltage_v"] == 499
        assert report["sensors"][0]["eligible_150v"]
        assert len(mock_db[1]) == 1 and mock_db[1][0].closed
        output = tmp_path / "report"
        monkeypatch.setattr(sys, "argv", [str(script), "--iv-root", str(root),
                                         "--output-dir", str(output)])
        assert ns["main"]() == 0
        terminal = capsys.readouterr().out
        line = next(line for line in terminal.splitlines() if line.startswith("10000 "))
        assert "499" in line and "MODT0012" in line
        assert (output / "iv_sensors.csv").is_file()
        assert json.loads((output / "iv_report.json").read_text())["summary"] == summary
        with pytest.raises(SystemExit):
            ns["main"]()


def test_iv_current_ratio_overlay(tmp_path, mock_db):
    root = tmp_path / "iv"
    root.mkdir()
    for i, voltage in enumerate((200, 250, 350, 500)):
        make_iv(root, f"1000{i}", "240101", voltage, (i+1)*9e-6)
    # Last matching reference row, not first, and no temperature correction.
    (root / "10000" / "10000_QCM_IV_Bulk_240102_12-00-00.txt").write_text(
        "V X T X I\n150 0 20 0 1e-6\n150 0 10 0 2e-6\n200 0 30 0 3e-6\n")
    project = {"data": tmp_path, "extractors": EXAMPLES, "output": tmp_path / "out",
               "style": {}, "trust_extractors": True}
    figure = next(iter(yaml.safe_load((EXAMPLES / "iv_ratio_figure.yaml").read_text())["figures"].values()))
    figure["source_defaults"]["file"] = "iv"
    assert classify(figure, project) == "configured"
    output = render(figure, project)
    record = json.loads(output.with_name(output.name + ".json").read_text())
    shared = next(iter(record["extraction_metadata"]["shared"].values()))
    assert len(record["extraction_metadata"]["shared"]) == 1
    assert len(mock_db[1]) == 1 and mock_db[1][0].closed
    assert shared["quantity"] == "current_ratio"
    assert shared["reference_voltage"] == 150
    assert shared["consumed_files"][0]["reference_row_index"] == 1
    assert shared["entries_by_voltage"] == {"200": 1, "250": 1, "350": 1, "500": 1}
    stats = [d["values"] for d in record["extraction_metadata"]["datasets"]]
    np.testing.assert_allclose([d["mean"] for d in stats], [1.5, 2., 3., 4.])
    assert [d["entries"] for d in stats] == [1, 1, 1, 1]  # includes values outside visible range


def test_iv_current_ratio_rejections(tmp_path, mock_db):
    from thesis_tools.script_loader import script_namespace
    root = tmp_path / "iv"
    root.mkdir()
    for i, rows in enumerate(("200 0 20 0 2e-6",
                              "150 0 20 0 0\n200 0 20 0 2e-6",
                              "150 0 20 0 nan\n200 0 20 0 2e-6",
                              "150 0 20 0 1e-6\n200 0 20 0 2e-6")):
        folder = root / f"1000{i}"
        folder.mkdir()
        (folder / f"{folder.name}_QCM_IV_Bulk_240101_12-00-00.txt").write_text("V X T X I\n" + rows + "\n")
    with script_namespace(EXAMPLES / "chapter_02" / "iv_helpers.py", {}, []) as ns:
        metadata = {}
        with pytest.warns(UserWarning) as warnings_seen:
            groups = ns["collect_values"](root, quantity="current_ratio", reference_voltage=150,
                                          metadata=metadata)
        assert len(warnings_seen) == 3
        assert groups[200] == [2.]
        assert [r["sensor"] for r in metadata["rejected_measurements"]] == ["10000", "10001", "10002"]
        assert "No reference measurement" in metadata["rejected_measurements"][0]["reason"]
        assert all("reference current" in r["reason"] for r in metadata["rejected_measurements"][1:])
        with pytest.raises(ValueError, match="reference_voltage"):
            ns["collect_values"](root, quantity="current_ratio")
        with pytest.raises(ValueError, match="without projection"):
            ns["collect_values"](root, quantity="current_ratio", reference_voltage=150, projection={})
