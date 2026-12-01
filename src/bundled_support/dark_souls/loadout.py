"""Read equipment and attunement from a decoded DSR Steam character slot."""

import struct

from .collections import _EMPTY_EQUIPMENT, _item_label, dlc_item

# Hapfel1's format uses a different origin. In the Steam payload passed by
# save.py, the equipment, inventory and attunement fields are 0x14 bytes earlier.
# https://github.com/Hapfel1/er-save-manager/blob/main/src/er_save_manager/games/DSR/save.py
_EQUIP_INDICES = 0x294
_EQUIP_IDS = 0x300
_INVENTORY_CAPACITY = 0x358
_INVENTORY_START = 0x35C
_INVENTORY_SIZE = 2048
# Stored slot indices count from the first entry at 0x35C.
# https://github.com/Piroshkiv/DSRSave/blob/master/ds1-save-editor/src/apps/ds1/lib/Inventory.ts
_INVENTORY_ITEM = struct.Struct("<IIiIIi4x")
_ATTUNEMENT_START = _INVENTORY_START + _INVENTORY_SIZE * _INVENTORY_ITEM.size + 4
_ATTUNEMENT_SIZE = 12
_SPELL_RECORD = struct.Struct("<II")
_CASTS_PER_USE = 3
_EMPTY = 0xFFFFFFFF

# The game's table interleaves hands and ammo types. The hair entry has no
# equipped item, so it is skipped.
_EQUIPMENT_SLOTS = (
    ("左手武器 1", 0), ("右手武器 1", 0), ("左手武器 2", 0), ("右手武器 2", 0),
    ("箭 1", 0), ("弩箭 1", 0), ("箭 2", 0), ("弩箭 2", 0),
    ("头部", 1), ("胸部", 1), ("手部", 1), ("腿部", 1),
    None,
    ("戒指 1", 2), ("戒指 2", 2),
    *((f"快捷道具 {index}", 4) for index in range(1, 6)),
)


def _durability(data, index, category, item_id):
    if index >= _INVENTORY_SIZE:
        return None
    offset = _INVENTORY_START + index * _INVENTORY_ITEM.size
    if len(data) < offset + _INVENTORY_ITEM.size:
        return None
    kind, held_id, quantity, _, exists, durability = _INVENTORY_ITEM.unpack_from(data, offset)
    if (kind, held_id) == (category << 28, item_id) and exists == 1 and quantity > 0 and durability >= 0:
        return durability
    return None


def _equipment(data):
    rows = []
    for position, slot in enumerate(_EQUIPMENT_SLOTS):
        if slot is None:
            continue
        label, category = slot
        index, = struct.unpack_from("<I", data, _EQUIP_INDICES + position * 4)
        item_id, = struct.unpack_from("<I", data, _EQUIP_IDS + position * 4)
        row = {"slot": label, "name": None, "durability": None}
        if index != _EMPTY and item_id != _EMPTY and (category, item_id) not in _EMPTY_EQUIPMENT:
            row["name"] = _item_label(category, item_id)[1]
            row.update(dlc_item(category, item_id))
            if position < 4 or 8 <= position < 12:
                row["durability"] = _durability(data, index, category, item_id)
        rows.append(row)
    return rows


def _spells(data):
    end = _ATTUNEMENT_START + _ATTUNEMENT_SIZE * _SPELL_RECORD.size
    if len(data) < end:
        return None
    rows = []
    for index, (item_id, casts) in enumerate(_SPELL_RECORD.iter_unpack(data[_ATTUNEMENT_START:end]), 1):
        if item_id == _EMPTY and casts == 0:
            continue
        group, name = _item_label(4, item_id)
        if group != "法术":
            return None
        row = {"slot": f"记忆槽 {index}", "name": name, **dlc_item(4, item_id)}
        uses, remainder = divmod(casts, _CASTS_PER_USE)
        if not remainder:
            row["uses"] = uses
        rows.append(row)
    return rows


def read_loadout(data: bytes) -> dict:
    """Return equipment and memorized spells, with None for unavailable sections."""
    if len(data) < _INVENTORY_START:
        return {"equipment": None, "spells": None}
    capacity, = struct.unpack_from("<I", data, _INVENTORY_CAPACITY)
    if capacity != _INVENTORY_SIZE:
        return {"equipment": None, "spells": None}
    return {"equipment": _equipment(data), "spells": _spells(data)}
