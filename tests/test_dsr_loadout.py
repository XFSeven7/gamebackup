import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bundled_support.dark_souls.loadout import read_loadout


def character_slot():
    data = bytearray(0x60000)
    for offset in (0x294, 0x300):
        struct.pack_into("<20I", data, offset, *([0xFFFFFFFF] * 20))
    struct.pack_into("<I", data, 0x358, 2048)
    for index in range(12):
        struct.pack_into("<II", data, 0xE360 + index * 8, 0xFFFFFFFF, 0)
    return data


def equip(data, position, index, category, item_id, durability, *, cached_id=None):
    struct.pack_into("<I", data, 0x294 + position * 4, index)
    struct.pack_into("<I", data, 0x300 + position * 4, item_id if cached_id is None else cached_id)
    struct.pack_into("<IIiIIi", data, 0x35C + index * 28,
                     category << 28, item_id, 1, index, 1, durability)


class DarkSoulsLoadoutTests(unittest.TestCase):
    def test_equipment_uses_the_referenced_copy_and_preserves_zero_durability(self):
        data = character_slot()
        equip(data, 0, 75, 0, 1450000, 227)
        equip(data, 1, 108, 0, 301003, 160)
        equip(data, 2, 66, 0, 900000, 5)
        equip(data, 3, 112, 0, 301003, 0)
        equip(data, 5, 80, 0, 2100000, 0)
        equip(data, 8, 68, 1, 210000, 150)
        equip(data, 9, 69, 1, 901000, 150)
        equip(data, 11, 71, 1, 213000, -1)
        equip(data, 13, 74, 2, 137, 0)
        equip(data, 15, 77, 4, 201, 0)
        original = bytes(data)

        result = read_loadout(data)
        equipment = {row["slot"]: (row["name"], row["durability"]) for row in result["equipment"]}
        self.assertEqual(len(equipment), 19)
        self.assertEqual(equipment["左手武器 1"], ("熨斗形盾", 227))
        self.assertEqual(equipment["右手武器 1"], ("大剑 +3", 160))
        self.assertEqual(equipment["左手武器 2"], (None, None))
        self.assertEqual(equipment["右手武器 2"], ("大剑 +3", 0))
        self.assertEqual(equipment["箭 1"], (None, None))
        self.assertEqual(equipment["弩箭 1"], ("普通弩箭", None))
        self.assertEqual(equipment["头部"], ("铁制头盔", 150))
        self.assertEqual(equipment["胸部"], (None, None))
        self.assertEqual(equipment["腿部"], ("硬皮靴子", None))
        self.assertEqual(equipment["戒指 1"], ("老魔女戒指", None))
        self.assertEqual(equipment["快捷道具 1"], ("原素瓶", None))
        self.assertEqual(result["spells"], [])
        self.assertEqual(data, original)

    def test_unavailable_durability_does_not_discard_the_cached_name(self):
        data = character_slot()
        equip(data, 0, 75, 0, 301003, 160, cached_id=1450000)
        expected = {"slot": "左手武器 1", "name": "熨斗形盾", "durability": None}
        self.assertEqual(read_loadout(data)["equipment"][0], expected)
        truncated = read_loadout(data[:0x35C])
        self.assertEqual(truncated["equipment"][0], expected)
        self.assertIsNone(truncated["spells"])

    def test_spell_records_and_unknown_format(self):
        data = character_slot()
        struct.pack_into("<6I", data, 0xE360, 3000, 90, 3010, 0, 3020, 2)
        self.assertEqual(read_loadout(data)["spells"], [
            {"slot": "记忆槽 1", "name": "灵魂箭", "uses": 30},
            {"slot": "记忆槽 2", "name": "强力灵魂箭", "uses": 0},
            {"slot": "记忆槽 3", "name": "灵魂巨箭"},
        ])
        struct.pack_into("<I", data, 0xE360, 201)
        result = read_loadout(data)
        self.assertIsNone(result["spells"])
        self.assertIsNotNone(result["equipment"])
        self.assertEqual(read_loadout(bytes(len(data))), {"equipment": None, "spells": None})
