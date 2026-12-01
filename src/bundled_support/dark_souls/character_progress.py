"""Read covenant and gesture progress from a decrypted DSR character block."""

import re
import struct

# Character.ts documents these fields with the 20-byte slot header included.
# https://github.com/Piroshkiv/DSRSave/blob/master/ds1-save-editor/src/apps/ds1/lib/Character.ts
_OFFERINGS_OFFSET = 0x139
_COVENANT_OFFSET = 0x15F
_BONFIRE_COVENANTS_OFFSET = 0x16C
_COVENANT_NAMES = (
    "白教", "公主的守护者", "太阳战士", "吸魂鬼", "古龙之路", "墓王的手下",
    "森林的狩猎者", "暗月之剑", "混沌的仆人",
)
_WAY_OF_WHITE = 1
_FIRST_OFFERING_ID = 3
_FOREST_HUNTER = 7
# https://github.com/Hapfel1/er-save-manager/blob/main/src/er_save_manager/games/DSR/save.py
_RANK_THRESHOLDS = (10, 30, 80)

# Each gesture record is <HH>: encoded gesture ID with its unlocked bit, then index.
_GESTURE_TABLE = re.compile(b"".join(b"[" + bytes((2 * i + 2, 2 * i + 3)) + b"]" + struct.pack("<BH", 0, i)
                                    for i in range(15)) + b"\xfe\xff\xff\xff")
_GESTURE_NAMES = (
    "指向前方", "指向上方", "指向下方", "招手", "挥手", "鞠躬", "正式鞠躬", "欢呼",
    "喜悦", "耸肩", "仰望天空", "这是什么！", "五体投地", "祈祷", "赞美太阳",
)


def read_covenants(data):
    """Return current membership, bonfire unlocks and saved offering progress.

    The `joined` field uses current membership or the bonfire unlock bit.
    Way of White can be unlocked by default, so only active membership confirms
    it. Offering counts are the saved counters and may decrease during play.
    Forest Hunter has a saved counter and no numbered rank.
    """
    if len(data) < _BONFIRE_COVENANTS_OFFSET + 2:
        return None
    current = data[_COVENANT_OFFSET]
    if current > len(_COVENANT_NAMES):
        return None

    available = struct.unpack_from("<H", data, _BONFIRE_COVENANTS_OFFSET)[0]
    rows = []
    for covenant, name in enumerate(_COVENANT_NAMES, 1):
        active = covenant == current
        joined = active or bool(available & (1 << covenant))
        if covenant == _WAY_OF_WHITE and not active:
            joined = None

        offerings = rank = None
        if covenant >= _FIRST_OFFERING_ID:
            offerings = data[_OFFERINGS_OFFSET + covenant - _FIRST_OFFERING_ID]
            if covenant != _FOREST_HUNTER:
                rank = sum(offerings >= threshold for threshold in _RANK_THRESHOLDS)
        rows.append({"name": name, "active": active, "joined": joined,
                     "offerings": offerings, "rank": rank})
    return rows


def read_gestures(data):
    """Return unlock states in native order, or None if the table is absent."""
    match = _GESTURE_TABLE.search(data)
    if match is None:
        return None
    table = match[0]
    return [{"name": name, "unlocked": bool(table[index * 4] & 1)}
            for index, name in enumerate(_GESTURE_NAMES)]
