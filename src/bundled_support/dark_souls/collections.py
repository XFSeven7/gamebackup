"""Count the items required for the four collection achievements."""

import json
import struct
from pathlib import Path

# Entry fields: https://github.com/Piroshkiv/DSRSave/blob/master/ds1-save-editor/src/apps/ds1/lib/Inventory.ts
# The offsets below are relative to the Steam slot payload (after its decoded length).
# Requirements: https://www.goldphantom.com/tools/ds1/achievement-tracker/
# IDs: https://github.com/darthdemono/sl2-analyzer/tree/main/db_ds1
# Chinese names: https://github.com/Piroshkiv/DSRSave/blob/master/ds1-save-editor/public/json/item_names_zh.json
_CATALOG = json.loads(Path(__file__).with_name("collections.json").read_text(encoding="utf-8"))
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


def _pouch(data):
    for offset in range(_POUCH_START, _POUCH_START + _SLOT_COUNT * _POUCH_STRIDE, _POUCH_STRIDE):
        kind, item_id, count, _, exists = struct.unpack_from("<5I", data, offset)
        if exists == 1 and count and kind in (0, 0x40000000):
            yield kind >> 28, item_id


def _box(data):
    for offset in range(_BOX_START, _BOX_START + _SLOT_COUNT * _BOX_STRIDE, _BOX_STRIDE):
        key, _, count, flags = struct.unpack_from("<IIHB", data, offset)
        category = key >> 28
        if flags & 1 and count and category in (0, 4):
            yield category, key & 0x0FFFFFFF


def collection_progress(data):
    if len(data) < _BOX_START + _SLOT_COUNT * _BOX_STRIDE:
        return []
    owned = set(_pouch(data)) | set(_box(data))
    weapons = {item_id // 100 * 100 for category, item_id in owned
               if category == 0 and item_id % 100 <= 15}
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
            })
        progress.append({"name": group["name"], "achievement_id": group["achievement_id"],
                         "value": sum(item["owned"] for item in items),
                         "target": len(items), "completion_journey": group["completion_journey"],
                         "items": items})
    return progress
