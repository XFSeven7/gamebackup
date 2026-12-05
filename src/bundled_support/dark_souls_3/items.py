"""Resolve DS3 item IDs to short, localized display labels."""

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path


_GROUPS = ("武器与盾牌", "箭与弩箭", "防具", "戒指", "誓约", "道具", "魔法", "咒术", "奇迹")
_TYPES = {0: 0, 1: 2, 2: 3, 4: 5}
# Combat-only Combustion, unused Dark Orb, Morbid Temptation and Dorris Swarm.
# Collectible roster checked against https://zkjellberg.github.io/dark-souls-3-cheat-sheet/
_NON_COLLECTIBLE_SPELLS = {0x4024C610, 0x4027AC40, 0x40359AA8, 0x40393870}


@lru_cache(maxsize=1)
def _tables():
    data = json.loads(Path(__file__).with_name("items.json").read_text(encoding="utf-8"))
    return ({int(key): row for key, row in data["items"].items()},
            {int(key): journey for key, journey in data["ring_journeys"].items()})


@lru_cache(maxsize=1)
def _achievement_sources():
    return {int(item_id): source
            for filename in ("achievement_spell_sources.json", "achievement_ring_sources.json")
            for item_id, source in json.loads(Path(__file__).with_name(filename).read_text(encoding="utf-8")).items()}


def _item(item_id):
    names, _ = _tables()
    entry = names.get(item_id)
    if entry is None and item_id >> 28 == 0:
        base, reinforcement = divmod(item_id, 100)
        if 1 <= reinforcement <= 10 and (base_entry := names.get(base * 100)):
            return base_entry[0], f"{base_entry[1]} +{reinforcement}", bool(base_entry[2:])
    if entry is not None:
        return entry[0], entry[1], bool(entry[2:])
    return _TYPES.get(item_id >> 28, 5), f"未知物品（0x{item_id:08X}）", False


def item_label(item_id):
    if item_id is None:
        return {}
    _, name, dlc = _item(item_id)
    return {"name": name, "dlc": dlc}


def grouped_items(counts):
    if counts is None:
        return None
    groups = defaultdict(list)
    for item_id, quantity in counts.items():
        kind, name, dlc = _item(item_id)
        groups[kind].append({"name": name, "quantity": quantity, "dlc": dlc})
    return [{"name": _GROUPS[kind], "items": sorted(rows, key=lambda row: row["name"])}
            for kind, rows in sorted(groups.items())]


def spell_collection(inventory, storage):
    if inventory is None or storage is None:
        return None
    held = inventory.keys() | storage.keys()
    groups = defaultdict(list)
    names, _ = _tables()
    sources = _achievement_sources()
    for item_id, (kind, name, *dlc) in names.items():
        if kind in (6, 7, 8) and item_id not in _NON_COLLECTIBLE_SPELLS:
            groups[kind].append({"name": name, "dlc": bool(dlc), "owned": item_id in held,
                                 "acquisition": sources.get(item_id)})
    return [{"name": _GROUPS[kind], "items": items, "target": len(items),
             "value": sum(item["owned"] for item in items)} for kind, items in sorted(groups.items())]


def achievement_collections(spells, inventory, storage):
    held = inventory.keys() | storage.keys()
    _, ring_journeys = _tables()
    sources = _achievement_sources()
    rings = [{**item_label(item_id), "owned": item_id in held, "earliest_journey": journey,
              "acquisition": sources.get(item_id)}
             for item_id, journey in ring_journeys.items()]
    rings.sort(key=lambda row: (row["earliest_journey"], row["name"]))
    collections = [("ACH10", "所有的魔法"), ("ACH11", "所有的咒术"), ("ACH12", "所有的奇迹")]
    rows = [(key, name, [item for item in group["items"] if not item["dlc"]], None)
            for (key, name), group in zip(collections, spells)]
    rows.append(("ACH13", "所有的戒指", rings, 3))
    return [{"achievement_id": key, "name": name, "items": items,
             "target": len(items), "value": sum(item["owned"] for item in items),
             "completion_journey": journey, "steam_only_unlock": True}
            for key, name, items, journey in rows]
