"""Flat CSV inventory export."""
import csv
import json

def write_inventory_csv(inventory, stream):
    fields = ["image", "usage", "status", "figure_id", "figure_ids", "figure_statuses", "recovery_candidate", "references"]
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for entry in inventory["images"]:
        writer.writerow({**entry, "references": json.dumps(entry["references"]),
                         "figure_ids": json.dumps(entry.get("figure_ids", [])),
                         "figure_statuses": json.dumps(entry.get("figure_statuses", {}))})
