"""Flat CSV inventory export."""
import csv
import json

def write_inventory_csv(inventory, stream):
    fields = ["image", "usage", "status", "figure_id", "recovery_candidate", "references"]
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for entry in inventory["images"]:
        writer.writerow({**entry, "references": json.dumps(entry["references"])})
