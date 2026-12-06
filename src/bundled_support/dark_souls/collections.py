"""Count the items required for the four collection achievements."""

import json
import struct
from collections import Counter
from pathlib import Path

# Entry fields: https://github.com/Piroshkiv/DSRSave/blob/master/ds1-save-editor/src/apps/ds1/lib/Inventory.ts
# The offsets below are relative to the Steam slot payload (after its decoded length).
# Requirements: https://www.goldphantom.com/tools/ds1/achievement-tracker/
# IDs: https://github.com/darthdemono/sl2-analyzer/tree/main/db_ds1
# Chinese names: https://github.com/Piroshkiv/DSRSave/blob/master/ds1-save-editor/public/json/item_names_zh.json
_CATALOG = json.loads(Path(__file__).with_name("collections.json").read_text(encoding="utf-8"))
# These weapon IDs encode the forging material in the hundreds and the
# reinforcement level in the last two digits.
# https://gist.github.com/Meowmaritus/50311377844f79fb00aab9a8d9bf0d37
_BOSS_WEAPON_VARIANTS = {
    variant: (name, 0 if item_id == 1304000 else 5)
    for group in _CATALOG if group["category"] == 0
    for name, item_id, *aliases in group["items"] if aliases
    for variant in (item_id, *aliases)
}
# Acquisition references: https://www.goldphantom.com/tools/ds1/achievement-tracker/
# Forging and drop details: https://darksouls.wikidot.com/rare-weapons
_ACHIEVEMENT_SOURCES = json.loads(Path(__file__).with_name("achievement_sources.json").read_text(encoding="utf-8"))
_ITEM_GROUPS = json.loads(Path(__file__).with_name("inventory_names.json").read_text(encoding="utf-8"))["groups"]
_ITEMS = {(group["type"], int(item_id)): (group["name"], name)
          for group in _ITEM_GROUPS for item_id, name in group["items"].items()}
_SPELL_TYPES = ((3, "魔法"), (4, "咒术"), (5, "奇迹"))
# Escape Death exists in the item data but has no normal acquisition route.
_OBTAINABLE_SPELLS = {
    kind: [(item_id, name) for (category, item_id), (group, name) in sorted(_ITEMS.items())
           if category == 4 and group == "法术" and item_id // 1000 == kind and item_id != 5200]
    for kind, _ in _SPELL_TYPES
}
_POUCH_START, _POUCH_STRIDE = 0x378, 28
_BOX_START, _BOX_STRIDE = 0xE490, 32
_SLOT_COUNT = 2048
# Each item can be chosen first within its group. The full-set requirement is
# tracked separately in the catalogue.
_JOURNEY_NOTES = {
    **dict.fromkeys(((0, 307000), (0, 311000), (0, 1507000)), "与另外两件亚尔特留斯装备共用希夫的灵魂，每周目可做一件。"),
    **dict.fromkeys(((0, 1411000), (0, 1052000)), "两件装备共用月光蝶的灵魂，每周目可做一件。"),
    **dict.fromkeys(((0, 503000), (0, 406000)), "两件装备共用克拉格的灵魂，每周目可做一件。"),
    **dict.fromkeys(((0, 903000), (0, 704000)), "两件装备共用钢铁巨偶的核心，每周目可做一件。"),
    **dict.fromkeys(((0, 1205000), (0, 1304000)), "两件装备共用葛温德林的灵魂，每周目可做一件。"),
    **dict.fromkeys(((0, 1051000), (0, 856000)), "每周目只会取得最后击败的翁斯坦或斯摩的灵魂。"),
    (0, 314000): "消耗通关继承的葛温灵魂。若先换阳光之枪，最早第三周目取得。",
    (4, 5520): "消耗通关继承的葛温灵魂，需满足太阳战士誓约条件。若先做大王大剑，最早第三周目取得。",
}
_NG_PLUS_ITEMS = {(0, 314000), (4, 5520)}
_ITEM_TYPES = (0, 1, 2, 4)
_EMPTY_EQUIPMENT = {(0, 900000), *((1, item_id) for item_id in range(900000, 904000, 1000))}
_UPGRADE_PATHS = ("", "结晶", "雷电", "粗制", "魔法", "魔力", "神圣", "邪教", "火焰", "混沌")
# Artorias of the Abyss exclusives, by item type and base ID. Shared drops
# and merchant stock are excluded, even when they are available in Oolacile.
# https://github.com/tathxo/DSAP/blob/main/apworld/dsr/Locations.py
_DLC_ITEMS = {
    0: {2008000, 9010000, 9011000, 9012000, *range(9014000, 9022000, 1000)},
    1: {*range(660000, 664000, 1000), *range(670000, 674000, 1000),
        *range(680000, 684000, 1000), *range(690000, 694000, 1000),
        *range(700000, 704000, 1000), 710000, 720000},
    2: {150},  # Calamity Ring
    4: {118, 220, 230, *range(510, 515), 709, 710, 711, 2022, 2520,
        3710, 3720, 3730, 3740, 4530, 2008000},
}


def dlc_item(category, item_id):
    items = _DLC_ITEMS.get(category, ())
    if item_id in items:
        return {"dlc": True}
    if category in (0, 1):
        base = item_id // 1000 * 1000
        path, level = divmod(item_id - base, 100)
        if base in items and level <= 15 and (category == 0 or path == 0):
            return {"dlc": True}
    return {}


def _pouch(data):
    for offset in range(_POUCH_START, _POUCH_START + _SLOT_COUNT * _POUCH_STRIDE, _POUCH_STRIDE):
        kind, item_id, count, _, exists = struct.unpack_from("<IIiII", data, offset)
        if exists == 1 and count > 0 and kind in (0, 0x10000000, 0x20000000, 0x40000000):
            yield kind >> 28, item_id, count


def _box(data):
    for offset in range(_BOX_START, _BOX_START + _SLOT_COUNT * _BOX_STRIDE, _BOX_STRIDE):
        key, _, count, flags = struct.unpack_from("<IIHB", data, offset)
        category = key >> 28
        if flags & 1 and count and category in _ITEM_TYPES:
            yield category, key & 0x0FFFFFFF, count


def _weapon_base_for_collection(item_id):
    base = item_id // 100 * 100
    _, max_level = _BOSS_WEAPON_VARIANTS.get(base, ("", 15))
    return base if item_id - base <= max_level else None


def _item_label(category, item_id):
    if category == 0 and (base := _weapon_base_for_collection(item_id)) in _BOSS_WEAPON_VARIANTS:
        name, _ = _BOSS_WEAPON_VARIANTS[base]
        level = item_id - base
        return "武器与盾牌", f"{name} +{level}" if level else name
    if entry := _ITEMS.get((category, item_id)):
        return entry
    if category in (0, 1):
        base = item_id // 1000 * 1000
        path, level = divmod(item_id - base, 100)
        if category == 0 and 1330000 <= item_id <= 1332500 and item_id % 100 == 0:
            base = 1332000 if item_id >= 1332000 else 1330000
            path, level = 0, (item_id - base) // 100
        if (entry := _ITEMS.get((category, base))) and level <= 15 and (category == 0 or path == 0):
            group, name = entry
            suffix = f" +{level}" if level else ""
            return group, f"{_UPGRADE_PATHS[path]}{name}{suffix}"
    return "其他", f"未知物品 #{item_id}"


def inventory_sections(data):
    if len(data) < _BOX_START + _SLOT_COUNT * _BOX_STRIDE:
        return None
    inventory = {}
    for place, entries in (("pouch", _pouch(data)), ("box", _box(data))):
        quantities = Counter()
        for kind, item_id, quantity in entries:
            if (kind, item_id) not in _EMPTY_EQUIPMENT:
                quantities[kind, item_id] += quantity
        groups = {group["name"]: [] for group in _ITEM_GROUPS}
        groups["其他"] = []
        for (kind, item_id), quantity in sorted(quantities.items()):
            group, name = _item_label(kind, item_id)
            groups[group].append({"name": name, "quantity": quantity, **dlc_item(kind, item_id)})
        inventory[place] = [{"name": name, "items": rows} for name, rows in groups.items() if rows]
    return inventory


def spell_collection(inventory):
    if inventory is None:
        return None
    owned = {item["name"] for groups in inventory.values() for group in groups if group["name"] == "法术"
             for item in group["items"]}
    progress = []
    for kind, name in _SPELL_TYPES:
        items = [{"name": spell, "owned": spell in owned, **dlc_item(4, item_id)}
                 for item_id, spell in _OBTAINABLE_SPELLS[kind]]
        progress.append({"name": name, "items": items, "target": len(items),
                         "value": sum(item["owned"] for item in items)})
    return progress


def collection_progress(data):
    if len(data) < _BOX_START + _SLOT_COUNT * _BOX_STRIDE:
        return []
    owned = {(kind, item_id) for entries in (_pouch(data), _box(data)) for kind, item_id, _ in entries}
    weapons = {_weapon_base_for_collection(item_id) for category, item_id in owned if category == 0}
    spells = {item_id for category, item_id in owned if category == 4}
    progress = []
    for group in _CATALOG:
        category = group["category"]
        ids = weapons if category == 0 else spells
        items = []
        for name, item_id, *aliases in group["items"]:
            key = (category, item_id)
            items.append({
                "name": name,
                "owned": not ids.isdisjoint((item_id, *aliases)),
                "earliest_journey": 2 if key in _NG_PLUS_ITEMS else 1,
                "journey_note": _JOURNEY_NOTES.get(key, ""),
                "acquisition": _ACHIEVEMENT_SOURCES.get(str(item_id)),
                **dlc_item(category, item_id),
            })
        progress.append({"name": group["name"], "achievement_id": group["achievement_id"],
                         "value": sum(item["owned"] for item in items),
                         "target": len(items), "completion_journey": group["completion_journey"],
                         "items": items})
    return progress
