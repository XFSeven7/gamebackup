"""Decode the Scholar character's items, equipment, spells and covenants."""

import json
import math
import struct
from collections import Counter
from functools import lru_cache
from pathlib import Path

_GROUPS = ("武器与盾牌", "箭与弩箭", "防具", "戒指", "消耗品", "强化材料", "关键道具", "Boss 灵魂",
           "魔法", "奇迹", "咒术", "暗术", "肢体动作", "联机道具", "其他")
_DURABLE = {0, 2, 3}
_SPELLS = {8, 9, 10, 11}
_GESTURE = 12
_UNKNOWN = 14
_INDIVIDUAL_ITEMS = _DURABLE | _SPELLS | {_GESTURE, _UNKNOWN}
_INFUSIONS = ("", "火", "魔力", "雷", "暗", "毒", "出血", "粗制", "魔法", "无明")
_COVENANTS = ("太阳继承者", "青之守护者", "血之同胞", "青教", "鼠王", "钟卫",
              "古龙鳞片", "霸者", "暗之朝圣者")
_ESTUS = {60155000, 60156000}
_EMPTY = {0, 0xFFFFFFFF}
_INVENTORY = slice(0x1E2C, 0x10E1C)
_KEY_ITEMS = slice(0x10E30, 0x11DF0)
_EQUIPMENT = 0x188
_EQUIPMENT_INDICES = 0x11E30
_TORCH = 0x11E94
_PROFILE_SIZE = 111292


@lru_cache(maxsize=1)
def _items():
    table = json.loads(Path(__file__).with_name("character_items.json").read_text(encoding="utf-8"))
    return {int(code): (kind, name) for code, (kind, name) in table.items()}


def _item(item_id):
    return _items().get(item_id, (_UNKNOWN, f"未知物品（{item_id}）"))


def item_label(item_id):
    """Return the localized label used by inventory, exploration and achievements."""
    return {"id": item_id, "name": _item(item_id)[1]}


def _record_name(item_id, kind, name, variant):
    level = variant & 0xFF
    infusion = (variant >> 8) & 0xFF
    if (kind in (0, 2) or item_id in _ESTUS) and 1 <= level <= 10:
        name += f" +{level}"
    if kind == 0 and 0 < infusion < len(_INFUSIONS):
        name = f"{_INFUSIONS[infusion]}质变 · {name}"
    return name


def _inventory(player):
    counts = (Counter(), Counter())
    carried = {}
    owned = set()
    for region in (_INVENTORY, _KEY_ITEMS):
        for position, (item, flags, amount, variant) in enumerate(struct.iter_unpack("<IIII", player[region])):
            if item in _EMPTY:
                continue
            kind, name = _item(item)
            stack = 1 if kind in _INDIVIDUAL_ITEMS else amount & 0xFFFF
            if not stack:
                continue
            owned.add(item)
            in_box = region == _INVENTORY and bool(flags & 0x100)
            if region == _INVENTORY and not in_box:
                carried[position] = (item, amount, variant)
            if kind != _GESTURE:
                counts[in_box][kind, item, _record_name(item, kind, name, variant)] += stack
    pouch, box = (_inventory_groups(count) for count in counts)
    return {"pouch": pouch, "box": box}, carried, owned


def _inventory_groups(counts):
    groups = {}
    for (kind, item, name), quantity in sorted(counts.items(), key=lambda entry: (entry[0][0], entry[0][2])):
        groups.setdefault(kind, []).append({"id": item, "name": name, "quantity": quantity})
    return [{"name": _GROUPS[kind], "items": rows} for kind, rows in groups.items()]


def _equipment(player, carried):
    # The slot IDs and the inventory-index table are separate. Check both
    # before using per-copy stats, such as the reinforcement and durability.
    if struct.unpack_from("<I", player, _EQUIPMENT)[0] != 30:
        return None
    indices = struct.unpack_from("<42H", player, _EQUIPMENT_INDICES)

    def row(slot, offset, index, *, armor=False, weapon=False, spell=False):
        item = struct.unpack_from("<I", player, _EQUIPMENT + offset)[0]
        if item in _EMPTY or (weapon and item == 3400000) or (armor and 11001100 <= item <= 11001103):
            return {"slot": slot}
        if armor:
            item += 10000000
        kind, name = _item(item)
        result = {"id": item, "name": name, "slot": slot}
        record = carried.get(indices[index])
        if record is not None and record[0] == item:
            _, amount, variant = record
            result["name"] = _record_name(item, kind, name, variant)
            if spell:
                result["uses"] = amount & 0xFFFF
            elif kind in _DURABLE:
                durability = struct.unpack("<f", struct.pack("<I", amount))[0]
                if 0 <= durability < 10000:
                    result["durability"] = round(durability, 1)
        return result

    equipment = []
    for hand, paired in (("右手", 0), ("左手", 1)):
        for n in range(3):
            index = 2 * n + paired
            equipment.append(row(f"{hand}武器 {n + 1}", 4 + 4 * (index ^ 1), index, weapon=True))
    for n, slot in enumerate(("头部", "胸部", "手部", "腿部")):
        equipment.append(row(slot, 0x1C + 4 * n, 6 + n, armor=True))
    for n in range(4):
        equipment.append(row(f"戒指 {n + 1}", 0x44 + 4 * n, 10 + n))
    for n, slot in enumerate(("箭 1", "箭 2", "弩箭 1", "弩箭 2")):
        equipment.append(row(slot, 0x34 + 4 * n, 14 + n))
    for n in range(10):
        equipment.append(row(f"快捷道具 {n + 1}", 0x54 + 4 * n, 18 + n))
    spells = [row(f"记忆栏 {n + 1}", 0x7C + 4 * n, 28 + n, spell=True) for n in range(14)]
    return {"equipment": equipment, "spells": [spell for spell in spells if "id" in spell]}


def _covenants(player):
    current = player[189]
    known, ranks = player[191:200], player[201:210]
    if current > len(_COVENANTS) or any(seen not in (0, 1) or rank > 3 for seen, rank in zip(known, ranks)):
        return None
    rows = []
    for number, (name, seen, rank) in enumerate(zip(_COVENANTS, known, ranks), 1):
        active = number == current
        joined = bool(seen) or active
        rows.append({"name": name, "active": active, "joined": None if rank and not joined else joined,
                     "rank": rank if joined else None})
    return rows


def character_details(player, *, prologue):
    """Return details for a validated character payload and its owned item IDs."""
    if len(player) != _PROFILE_SIZE:
        return {}
    inventory, carried, owned = _inventory(player)
    torch = struct.unpack_from("<f", player, _TORCH)[0]
    hp = struct.unpack_from("<I", player, 72)[0]
    facts = {}
    if hp <= 65535:
        facts["生命值（存档）"] = hp
    if math.isfinite(torch) and 0 <= torch < 10_000_000:
        minutes, seconds = divmod(int(torch), 60)
        facts["火把剩余"] = f"{minutes}:{seconds:02d}"
    if not prologue:
        gender, hollow = player[378:380]
        if gender in (0, 1):
            facts["性别"] = ("男", "女")[gender]
        if hollow <= 10:
            facts["活尸化等级"] = hollow
    gestures = [{"name": name, "unlocked": item in owned} for item, (kind, name) in _items().items()
                if kind == _GESTURE]
    return {"facts": facts, "inventory": inventory, "loadout": _equipment(player, carried),
            "gestures": gestures, "covenants": _covenants(player), "_owned_item_ids": owned}
