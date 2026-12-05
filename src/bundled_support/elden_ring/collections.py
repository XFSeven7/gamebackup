"""Build the four legendary collections from the selected character's items."""

import json
from functools import cache
from pathlib import Path


@cache
def _catalog():
    return json.loads(Path(__file__).with_name("collections.json").read_text(encoding="utf-8"))


def collection_progress(owned_items):
    groups = []
    for group in _catalog():
        items = []
        for source in group["items"]:
            owned = None if owned_items is None else (source["category"], source["id"]) in owned_items
            item = {"name": source["name"], "acquisition": source["acquisition"],
                    "owned": owned, "earliest_journey": 1}
            if note := source.get("journey_note"):
                item["journey_note"] = note
            items.append(item)
        groups.append({"name": group["name"], "achievement_id": group["achievement_id"],
                       "items": items, "target": len(items), "steam_only_unlock": True,
                       "value": None if owned_items is None else sum(item["owned"] for item in items)})
    return groups
