"""Export stored ROOT canvas primitives without modifying the source."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import math
import numpy as np

SUPPORTED = {"TH" + dim + suffix for dim in "12" for suffix in "CSIFD"}


def constant_function_metadata(obj):
    """Describe a formula-backed constant TF1 without evaluating arbitrary code."""
    formula = str(obj.GetExpFormula()).strip() if obj.GetFormula() else ""
    if obj.GetNpar() != 1 or formula not in ("[0]", "[p0]", f"[{obj.GetParName(0)}]"):
        return {"formula": formula, "supported": False}
    xmin, xmax, value = float(obj.GetXmin()), float(obj.GetXmax()), float(obj.GetParameter(0))
    if not all(map(math.isfinite, (xmin, xmax, value))) or xmin >= xmax:
        return {"formula": formula, "supported": False}
    return {"formula": formula, "supported": True, "xmin": xmin, "xmax": xmax,
            "parameters": [value]}


def iter_primitives(pad):
    """Yield non-pad primitives in depth-first drawing order."""
    for obj in pad.GetListOfPrimitives():
        if obj.InheritsFrom("TPad"):
            yield from iter_primitives(obj)
        else:
            yield obj


def export_canvas(path, canvas_name, output):
    """Write TH1/TH2/TF1 primitives from a canvas and its pads, preserving names."""
    if not isinstance(canvas_name, str) or not canvas_name.strip():
        raise ValueError("ROOT source.canvas must be a nonempty string")
    path, output = Path(path).resolve(), Path(output).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    if output == path or output.exists():
        raise FileExistsError(output)
    try:
        import ROOT
    except ImportError as exc:
        raise ValueError("ROOT canvas export requires PyROOT (import ROOT); initialize CERN ROOT in this Python environment") from exc
    ROOT.gROOT.SetBatch(True)
    source = ROOT.TFile.Open(str(path), "READ")
    if not source or source.IsZombie():
        if source:
            source.Close()
        raise OSError(f"Cannot open ROOT file: {path}")
    destination = None
    created = False
    try:
        canvas = source.Get(canvas_name)
        if not canvas or not canvas.InheritsFrom("TCanvas"):
            raise ValueError(f"ROOT canvas not found: {canvas_name}")
        objects = {}
        functions = {}
        for obj in iter_primitives(canvas):
            if obj.ClassName() not in SUPPORTED and obj.ClassName() != "TF1":
                continue
            name = str(obj.GetName())
            if not name or "/" in name or ";" in name:
                raise ValueError(f"Unsupported canvas primitive name: {name!r}")
            if name in objects:
                raise ValueError(f"Duplicate primitive name in canvas: {name}")
            objects[name] = obj
            if obj.ClassName() == "TF1":
                functions[name] = constant_function_metadata(obj)
        if not objects:
            raise ValueError(f"No supported TH1/TH2/TF1 primitives in canvas or nested pads: {canvas_name}")
        destination = ROOT.TFile.Open(str(output), "CREATE")
        if not destination or destination.IsZombie():
            raise OSError(f"Cannot create ROOT export: {output}")
        created = True
        destination.cd()
        for name, obj in objects.items():
            if obj.Write(name) <= 0:
                raise OSError(f"Cannot export ROOT canvas object: {name}")
        destination.Close()
        destination = None
        return {"canvas": canvas_name, "objects": list(objects),
                "root_version": str(ROOT.gROOT.GetVersion()), "functions": functions}
    except Exception:
        if destination:
            destination.Close()
            destination = None
        if created:
            output.unlink(missing_ok=True)
        raise
    finally:
        if destination:
            destination.Close()
        source.Close()


def load_canvas_histograms(path, canvas_name):
    """Export once and materialize numerical arrays before deleting the temporary file."""
    import uproot
    from .histograms import load_root_histogram
    with TemporaryDirectory(prefix="thesis-tools-root-canvas-") as directory:
        output = Path(directory) / "canvas.root"
        info = export_canvas(path, canvas_name, output)
        with uproot.open(output) as raw:
            data = {name: load_root_histogram(raw[name]) for name in info["objects"]
                    if name not in info["functions"]}
        for name, function in info["functions"].items():
            if function["supported"]:
                data[name] = {"x": np.array([function["xmin"], function["xmax"]]),
                              "y": np.full(2, function["parameters"][0])}
    return data, info


def main():
    parser = argparse.ArgumentParser(description="Export TH1/TH2/TF1 primitives from a stored ROOT canvas and nested pads")
    parser.add_argument("file")
    parser.add_argument("--canvas", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        info = export_canvas(args.file, args.canvas, args.output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    for name in info["objects"]:
        print(f"Exported: {name}")
    print(args.output)


if __name__ == "__main__":
    main()
