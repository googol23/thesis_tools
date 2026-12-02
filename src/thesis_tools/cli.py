"""Command-line entry point."""
import argparse
import json
from pathlib import Path
from .config import load_project
from .inventory import scan
from .plotting import render

def main():
    parser = argparse.ArgumentParser(prog="thesis-tools")
    parser.add_argument("--config", default="configs/project.yaml")
    parser.add_argument("--trust-python-style", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("scan", "list", "report"):
        p = sub.add_parser(command)
        p.add_argument("--status")
    for command in ("render", "validate"):
        p = sub.add_parser(command)
        p.add_argument("--id")
        p.add_argument("--all", action="store_true")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    project = load_project(args.config, trust_python=args.trust_python_style)
    if args.command in ("scan", "list", "report"):
        inventory = scan(project["root"], project["project"].get("image_directories", ["images"]), project["project"].get("main_tex"))
        configured = {f.get("original_image"): f for f in project["figures"].values()}
        for entry in inventory["images"]:
            figure = configured.get(entry["image"])
            if figure is None:
                entry["status"] = "unconfigured"
            elif figure.get("type") == "static":
                entry["status"] = "static"
            elif not figure.get("datasets") or any(not (project["data"] / d["source"]["file"]).is_file() for d in figure["datasets"]):
                entry["status"] = "extraction-required"
            else:
                entry["status"] = "configured"
        if args.status:
            inventory["images"] = [e for e in inventory["images"] if args.status in (e["status"], e["usage"])]
        print(json.dumps(inventory, indent=2))
        return 0
    figures = project["figures"]
    if args.id:
        if args.id not in figures:
            parser.error("Unknown figure ID")
        figures = {args.id: figures[args.id]}
    failed = False
    for name, figure in figures.items():
        if figure.get("type") == "static":
            continue
        try:
            output = render(figure, project, overwrite=args.overwrite or args.command == "validate", dry_run=args.dry_run or args.command == "validate")
            print(f"{name}: {output}")
        except Exception as exc:
            failed = True
            print(f"{name}: ERROR: {exc}")
    return int(failed)

if __name__ == "__main__":
    raise SystemExit(main())
