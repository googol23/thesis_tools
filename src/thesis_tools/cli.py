"""Command-line entry point."""
import argparse
import json
import sys
from .reports import write_inventory_csv
from .references import check_references
from pathlib import Path
from .config import load_project
from .inventory import scan
from .plotting import render
from .preview import copy_inventory_images
from .gallery import relocate_unused
from .rename_figures import rename_figures
from .publish import publish
from .registry import reconcile, discover, write_discovery, classify, select_images, discover_used

def main():
    parser = argparse.ArgumentParser(prog="thesis-tools")
    parser.add_argument("--config", default="configs/project.yaml")
    parser.add_argument("--trust-python-style", action="store_true")
    parser.add_argument("--trust-python-generators", action="store_true", help="Execute trusted local Python figure generators")
    parser.add_argument("--trust-python-extractors", action="store_true", help="Execute trusted local Python dataset extractors")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("scan", "list", "report"):
        p = sub.add_parser(command)
        p.add_argument("--status")
        p.add_argument("--format", choices=("json", "csv"), default="json")
    sub.add_parser("check-refs")
    gallery = sub.add_parser("gallery", help="Relocate unused images into images/gallery (dry run by default)")
    gallery.add_argument("--inventory", help="Optional saved JSON inventory to restrict candidates")
    gallery.add_argument("--apply", action="store_true", help="Move files after safety checks")
    gallery.add_argument("--allow-unresolved", action="store_true", help="Explicitly accept unresolved static references")
    rename = sub.add_parser("rename-figures", help="Normalize image filenames and LaTeX references")
    rename.add_argument("--scope", choices=("used", "all"), default="used")
    rename.add_argument("--plan", help="Reviewed JSON plan (required with --apply)")
    rename.add_argument("--apply", action="store_true")
    rename.add_argument("--destinations", help="JSON mapping of source paths to customized destination paths")
    rename.add_argument("--prefer-output-names", action="store_true", help="Prefer unique configured output basenames")
    rename.add_argument("--allow-unresolved", action="store_true")
    publication = sub.add_parser("publish", help="Publish verified generated figures to the local thesis clone")
    publication.add_argument("--id", action="append", help="Select figure ID; repeat to select multiple")
    publication.add_argument("--include-unreferenced", action="store_true", help="Include alternate/split outputs of referenced originals")
    publish_mode = publication.add_mutually_exclusive_group()
    publish_mode.add_argument("--replace-originals", action="store_true", help="Archive ordinary originals and update literal TeX references; stage split/merge outputs")
    publish_mode.add_argument("--stage-new", action="store_true", help="Copy only verified outputs whose thesis destination does not yet exist; no TeX or registry edits")
    publication.add_argument("--overwrite", action="store_true",
                             help="With --replace-originals, allow overwriting existing verified output destinations; set during planning")
    publication.add_argument("--plan", help="Reviewed JSON publish plan")
    publication.add_argument("--apply", action="store_true")
    publication.add_argument("--allow-unresolved", action="store_true")
    init = sub.add_parser("init-config")
    init.add_argument("--output", required=True)
    init.add_argument("--status", choices=("used",), help="Export only referenced images, preserving their existing definitions")
    init.add_argument("--image", action="append", default=[], help="Select an exact thesis-relative image path; repeat for multiple images")
    preview = sub.add_parser("preview", help="Copy original thesis images for review")
    preview.add_argument("--status", choices=("used", "unused", "all"), default="used")
    preview.add_argument("--output-dir", default="preview", help="Directory relative to project configuration")
    preview.add_argument("--overwrite", action="store_true")
    for command in ("render", "validate"):
        p = sub.add_parser(command)
        p.add_argument("--id")
        p.add_argument("--all", action="store_true")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        project = load_project(args.config, trust_python=args.trust_python_style,
                               trust_generators=args.trust_python_generators,
                               trust_extractors=args.trust_python_extractors,
                               inventory_only=args.command in ("scan", "list", "report", "init-config", "check-refs", "preview", "gallery", "rename-figures"))
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    if args.command == "publish":
        try:
            if args.apply and (args.id or args.include_unreferenced or args.replace_originals or args.stage_new or args.overwrite):
                raise ValueError("Select publish options during planning, not applying")
            if args.overwrite and not args.replace_originals:
                raise ValueError("publish --overwrite requires --replace-originals")
            reviewed = json.loads(Path(args.plan).read_text(encoding="utf-8")) if args.plan else None
            if args.replace_originals or (args.apply and isinstance(reviewed, dict) and reviewed.get("mode") == "replace-originals"):
                from .publish_replace import publish_replacements
                result = publish_replacements(project, ids=args.id, reviewed_plan=reviewed,
                                              apply=args.apply, allow_unresolved=args.allow_unresolved,
                                              overwrite=args.overwrite)
            else:
                result = publish(project, ids=args.id, include_unreferenced=args.include_unreferenced,
                                 stage_new=args.stage_new, reviewed_plan=reviewed, apply=args.apply,
                                 allow_unresolved=args.allow_unresolved)
        except (ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return int(result["blocked"] and not args.allow_unresolved)
    if args.command == "rename-figures":
        try:
            reviewed = json.loads(Path(args.plan).read_text(encoding="utf-8")) if args.plan else None
            destinations = json.loads(Path(args.destinations).read_text(encoding="utf-8")) if args.destinations else None
            if args.apply and (args.destinations or args.prefer_output_names):
                raise ValueError("Set destination options during planning, not applying")
            result = rename_figures(project, scope=args.scope, reviewed_plan=reviewed,
                                    destinations=destinations, prefer_output_names=args.prefer_output_names,
                                    apply=args.apply, allow_unresolved=args.allow_unresolved)
        except (ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return int(result["blocked"] and not args.allow_unresolved)
    if args.command == "gallery":
        try:
            inventory = json.loads(Path(args.inventory).read_text(encoding="utf-8")) if args.inventory else None
            result = relocate_unused(project, inventory=inventory, apply=args.apply,
                                     allow_unresolved=args.allow_unresolved)
        except (ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return int(result["blocked"])
    if args.command == "check-refs":
        result = check_references(project["root"])
        print(json.dumps(result, indent=2))
        return int(bool(result["undefined_references"] or result["duplicate_labels"]))
    if args.command in ("scan", "list", "report", "init-config", "preview"):
        inventory = scan(project["root"], project["project"].get("image_directories", ["images"]), project["project"].get("main_tex"))
        if args.command == "preview":
            selected = [e for e in inventory["images"]
                        if args.status == "all" or e["usage"] == args.status]
            destination = Path(args.config).resolve().parent / args.output_dir
            try:
                result = copy_inventory_images(project["root"], selected, destination,
                                               overwrite=args.overwrite)
            except (ValueError, OSError) as exc:
                parser.error(str(exc))
            result["unresolved_count"] = len(inventory["unresolved"])
            print(json.dumps(result, indent=2))
            return int(bool(result["missing_count"]))
        if args.command == "init-config":
            try:
                selected = select_images(inventory, args.image)
                definitions = (discover_used(selected, project["figures"])
                               if args.status == "used" else discover(selected, project["figures"]))
                write_discovery(args.output, definitions)
            except (ValueError, OSError) as exc:
                parser.error(str(exc))
            print(args.output)
            return 0
        inventory = reconcile(inventory, project)
        if args.status:
            inventory["images"] = [e for e in inventory["images"] if args.status in (e["status"], e["usage"]) or args.status in e.get("figure_statuses", {}).values()]
        if args.format == "csv":
            write_inventory_csv(inventory, sys.stdout)
        else:
            print(json.dumps(inventory, indent=2))
        return 0
    figures = project["figures"]
    if args.id:
        if args.id not in figures:
            parser.error("Unknown figure ID")
        figures = {args.id: figures[args.id]}
    failed = False
    for name, figure in figures.items():
        try:
            status = classify(figure, project, raise_invalid=True)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            print(f"{name}: invalid-config: {exc}")
            failed = True
            continue
        if status == "static":
            continue
        if status != "configured":
            print(f"{name}: {status}")
            failed = True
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
