"""Elden Ring PC BND4 character profiles, inventory and selected world flags."""

import hashlib
import struct

from .bosses import boss_facts, boss_progress
from .npc import read_dialogues

# Layout references:
# https://github.com/ClayAmore/EldenRingSaveTemplate/blob/master/SL2.bt
# https://github.com/soarqin/SoulsSaveManager/blob/master/src/common/ersave.c
_CHARACTER_START = 0x300
_CHARACTER_SIZE = 0x280010
_COMMON_START = _CHARACTER_START + 10 * _CHARACTER_SIZE
_COMMON_SIZE = 0x60010
_OCCUPIED = 0x1964  # Relative to the common block, including its checksum.
_PROFILE_SIZE = 0x24C
_FLAGS_SIZE = 0x1BF99F
_DLC_FORMAT_VERSION = 82
_HELD_CAPACITY = (0xA80, 0x180)
_STORAGE_CAPACITY = (0x780, 0x80)
_ITEM_RECORD = struct.Struct("<III")
_ITEM_ID_MASK = 0x0FFFFFFF
_ITEM_CATEGORIES = {8: 0, 9: 1, 10: 2, 11: 4, 12: 8}
_STATS = ("生命力", "集中力", "耐力", "力气", "灵巧", "智力", "信仰", "感应")
_CLASSES = ("流浪骑士", "剑士", "勇者", "盗贼", "观星者", "预言家", "武士", "囚犯", "密使", "无用之人")


def _number(data, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def _name(data, offset: int) -> str:
    return bytes(data[offset:offset + 32]).decode("utf-16-le").split("\0", 1)[0].strip()


def _valid_block(block: memoryview) -> bool:
    return hashlib.md5(block[16:], usedforsecurity=False).digest() == block[:16]


def _character_layout(block: memoryview) -> tuple[int, dict[int, int]]:
    offset = 0x30
    entries = 0x13FE if _number(block, 16) < _DLC_FORMAT_VERSION else 0x1400
    instances = {}
    for _ in range(entries):
        handle, item_id = struct.unpack_from("<II", block, offset)
        category = handle >> 28
        if category in (8, 9, 12):
            instances[handle] = item_id
        offset += 8
        if category == 8:
            offset += 13
        elif category == 9:
            offset += 8
    return offset, instances


def _inventory_offsets(block: memoryview, character: int) -> tuple[int, int] | None:
    held = character + 0x280 + 0x124
    cursor = held + 16 + _ITEM_RECORD.size * sum(_HELD_CAPACITY) + 116 + 140 + 24
    projectiles = _number(block, cursor)
    if projectiles > (len(block) - cursor - 4) // 8:
        return None
    storage = cursor + 4 + projectiles * 8 + 156 + 12 + 303
    return held, storage


# The container records reference weapon, armor and Ash of War instances.
# Native talisman and goods records encode the parameter ID in the handle itself.
# https://github.com/oisis/EldenRing-SaveForge/blob/main/spec/07-inventory.md
def _owned_items(
    block: memoryview, held: int, storage: int, instances: dict[int, int],
) -> frozenset[tuple[int, int]] | None:
    items = set()
    for header, capacities in ((held, _HELD_CAPACITY), (storage, _STORAGE_CAPACITY)):
        for capacity in capacities:
            start = header + 4
            end = start + capacity * _ITEM_RECORD.size
            if end > len(block):
                return None
            count = 0
            for handle, quantity, _ in _ITEM_RECORD.iter_unpack(block[start:end]):
                if handle in (0, 0xFFFFFFFF):
                    continue
                count += 1
                if not quantity:
                    continue
                handle_type = handle >> 28
                category = _ITEM_CATEGORIES.get(handle_type)
                if category is None:
                    return None
                item_id = handle & _ITEM_ID_MASK
                if handle_type in (8, 9, 12):
                    raw_id = instances.get(handle, 0)
                    if raw_id >> 28 != category or not raw_id:
                        return None
                    item_id = raw_id & _ITEM_ID_MASK
                if category == 0 and item_id % 100 <= 25:
                    item_id -= item_id % 100
                # Spirit Ashes use base IDs spaced 1,000 apart, followed by +1 to +10.
                if category == 4 and (
                    200000 <= item_id <= 263010 or 2200000 <= item_id <= 2220010
                ) and item_id % 1000 <= 10:
                    item_id -= item_id % 1000
                items.add((category, item_id))
            if count != _number(block, header):
                return None
            header = end
    return frozenset(items)


def _world_offsets(block: memoryview, storage: int) -> tuple[int, int] | None:
    cursor = storage + 16 + _ITEM_RECORD.size * sum(_STORAGE_CAPACITY) + 256
    regions = _number(block, cursor)
    if regions > (len(block) - cursor) // 4:
        return None
    regions_end = cursor + 4 + regions * 4
    # ClearCount sits 0x44 bytes after the 0x29-byte mount block.
    # https://github.com/oisis/EldenRing-SaveForge/blob/main/backend/core/offset_defs.go
    clear_count = regions_end + 0x29 + 0x44
    cursor = regions_end + 40 + 77
    menu_size = _number(block, cursor + 4)
    if menu_size > 0x10000:
        return None
    cursor += 8 + menu_size + 52 + 0x1B588
    tutorial_size = _number(block, cursor + 4)
    if tutorial_size > 0x10000:
        return None
    death = cursor + 8 + tutorial_size + 3
    flag_end = death + 26 + _FLAGS_SIZE
    if (flag_end >= len(block) or block[flag_end] != 0 or block[death + 8] not in (0, 1)
            or _number(block, death + 9) not in (0, 8)):
        return None
    return death, clear_count


def _character_facts(
    block: memoryview, name: str, level: int,
) -> tuple[dict, list[dict] | None, frozenset[tuple[int, int]] | None, dict]:
    if not _valid_block(block):
        return {}, None, None, {}
    try:
        character, instances = _character_layout(block)
        if _name(block, character + 0x94) != name or _number(block, character + 0x60) != level:
            return {}, None, None, {}
        facts = {}
        job = block[character + 0xB7]
        if job < len(_CLASSES):
            facts["初始职业"] = _CLASSES[job]
        facts.update(zip(_STATS, struct.unpack_from("<8I", block, character + 0x34)))
        facts["持有卢恩"] = _number(block, character + 0x64)
        facts["累计获得卢恩"] = _number(block, character + 0x68)
    except (IndexError, struct.error, UnicodeError):
        return {}, None, None, {}
    items = None
    try:
        offsets = _inventory_offsets(block, character)
        if offsets is None:
            return facts, None, None, {}
        held, storage = offsets
        items = _owned_items(block, held, storage, instances)
        world = _world_offsets(block, storage)
        if world is not None:
            death, clear_count_offset = world
            clear_count = _number(block, clear_count_offset)
            journey = f"第 {clear_count + 1} 周目"
            facts["当前周目"] = f"{journey}（NG+{clear_count}）" if clear_count else journey
            facts["死亡次数"] = _number(block, death)
            flags = block[death + 26:death + 26 + _FLAGS_SIZE]
            expansion = _number(block, 16) >= _DLC_FORMAT_VERSION
            bosses = boss_progress(flags, expansion=expansion)
            facts.update(boss_facts(bosses, False))
            facts.update(boss_facts(bosses, True))
            return facts, bosses, items, read_dialogues(flags, expansion=expansion)
    except (IndexError, struct.error, UnicodeError):
        pass
    return facts, None, items, {}


def save_account(data: bytes) -> int:
    return struct.unpack_from("<Q", data, _COMMON_START + 20)[0]


def read_save(data: bytes) -> list[dict]:
    view = memoryview(data)
    if len(view) < _COMMON_START + _COMMON_SIZE or view[:4] != b"BND4" or _number(view, 12) != 12:
        raise ValueError("无法识别该 PC 存档。请选择包含 ER0000.sl2 的备份。")
    common = view[_COMMON_START:_COMMON_START + _COMMON_SIZE]
    if not _valid_block(common):
        raise ValueError("《艾尔登法环》角色列表校验失败，请选择另一份备份。")

    slots = []
    for index, occupied in enumerate(common[_OCCUPIED:_OCCUPIED + 10]):
        if occupied != 1:
            continue
        profile = _OCCUPIED + 10 + index * _PROFILE_SIZE
        try:
            name = _name(common, profile)
        except UnicodeError:
            continue
        level, seconds = struct.unpack_from("<II", common, profile + 34)
        if not name or not 1 <= level <= 713:
            continue
        hours, rest = divmod(seconds, 3600)
        minutes, remainder = divmod(rest, 60)
        start = _CHARACTER_START + index * _CHARACTER_SIZE
        facts, progress, items, dialogues = _character_facts(view[start:start + _CHARACTER_SIZE], name, level)
        slots.append({
            "index": index, "label": f"槽 {index + 1} · {name}", "seconds": seconds,
            "play_time": f"{hours}:{minutes:02d}:{remainder:02d}", "facts": {"等级": level, **facts},
            "boss_progress": progress, "owned_items": items, "npc_dialogues": dialogues,
        })
    if not slots:
        raise ValueError("这份《艾尔登法环》备份没有可读取的角色。")
    return slots
