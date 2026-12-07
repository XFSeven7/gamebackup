import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bundled_support.dark_souls_2.character import character_details, item_label


class DarkSouls2CharacterTest(unittest.TestCase):
    def setUp(self):
        self.player = bytearray(111292)
        struct.pack_into("<I", self.player, 0x188, 30)
        struct.pack_into("<42I", self.player, 0x18C, *([0xFFFFFFFF] * 42))
        struct.pack_into("<42H", self.player, 0x11E30, *([0xFFFF] * 42))
        self.player[378:380] = b"\x01\x02"
        struct.pack_into("<I", self.player, 0x48, 785)
        struct.pack_into("<f", self.player, 0x11E94, 300.5)

    def add(self, slot, item, *, stored=False, quantity=1, upgrade=0, infusion=0, key=False):
        start = 0x10E30 if key else 0x1E2C
        struct.pack_into("<4I", self.player, start + 16 * slot, item, 0x100 if stored else 0,
                         quantity, upgrade | infusion << 8)

    def test_splits_box_and_carried_copies_and_identifies_the_equipped_instance(self):
        self.add(3, 1200000, quantity=0x41B00000, upgrade=5, infusion=3)
        self.add(4, 1200000, stored=True, upgrade=2)
        self.add(5, 1200000, quantity=0x41D80000, upgrade=7)
        self.add(6, 21100100, quantity=0x41A00000)
        struct.pack_into("<I", self.player, 0x190, 1200000)  # Right hand ID.
        struct.pack_into("<H", self.player, 0x11E30, 3)
        struct.pack_into("<I", self.player, 0x1A4, 11100100)  # Armor param ID.
        struct.pack_into("<H", self.player, 0x11E3C, 6)
        result = character_details(self.player, prologue=False)
        pouch = {row["name"] for group in result["inventory"]["pouch"] for row in group["items"]}
        box = {row["name"] for group in result["inventory"]["box"] for row in group["items"]}
        self.assertIn("已折断的直剑 +7", pouch)
        self.assertEqual(box, {"已折断的直剑 +2"})
        equipped = {row["slot"]: row for row in result["loadout"]["equipment"]}
        self.assertEqual(equipped["右手武器 1"]["name"], "雷质变 · 已折断的直剑 +5")
        self.assertEqual(equipped["右手武器 1"]["durability"], 22)
        self.assertEqual(equipped["头部"]["name"], "异邦风帽")

    def test_exhausted_spell_is_still_owned_and_uses_its_attuned_copy(self):
        self.add(7, 31010000, quantity=0)
        self.add(8, 31010000, quantity=12, stored=True)
        self.add(9, 35010000, quantity=2)
        struct.pack_into("<I", self.player, 0x204, 31010000)
        struct.pack_into("<H", self.player, 0x11E68, 7)
        struct.pack_into("<I", self.player, 0x208, 35010000)
        struct.pack_into("<H", self.player, 0x11E6A, 9)
        result = character_details(self.player, prologue=False)
        self.assertEqual(result["_owned_item_ids"], {31010000, 35010000})
        self.assertEqual(result["loadout"]["spells"], [
            {"id": 31010000, "name": "灵魂箭", "slot": "记忆栏 1", "uses": 0},
            {"id": 35010000, "name": "生命残渣", "slot": "记忆栏 2", "uses": 2},
        ])
        self.assertEqual(result["inventory"]["pouch"][0]["items"][0]["quantity"], 1)
        self.assertEqual(result["inventory"]["box"][0]["items"][0]["quantity"], 1)

    def test_stale_equipment_reference_does_not_lend_durability_or_infusion(self):
        self.add(3, 1500000, quantity=0x41B00000, upgrade=9, infusion=3)
        struct.pack_into("<I", self.player, 0x190, 1200000)
        struct.pack_into("<H", self.player, 0x11E30, 3)
        result = character_details(self.player, prologue=False)
        right = next(row for row in result["loadout"]["equipment"] if row["slot"] == "右手武器 1")
        self.assertEqual(right["name"], "已折断的直剑")
        self.assertNotIn("durability", right)

    def test_gestures_and_covenants_use_separate_evidence(self):
        self.add(3, 63000000, key=True)
        self.player[189] = 4
        self.player[194] = 1
        self.player[204] = 2
        result = character_details(self.player, prologue=False)
        gestures = result["gestures"]
        self.assertEqual([row["name"] for row in gestures if row["unlocked"]], ["用手指人"])
        self.assertEqual(len(gestures), 21)
        active = next(row for row in result["covenants"] if row["active"])
        self.assertEqual((active["name"], active["joined"], active["rank"]), ("青教", True, 2))
        self.assertEqual(result["facts"]["火把剩余"], "5:00")
        self.assertEqual(result["facts"]["生命值（存档）"], 785)
        self.assertNotIn("性别", character_details(self.player, prologue=True)["facts"])

    def test_truncated_payload_has_no_character_details(self):
        self.assertEqual(character_details(self.player[:200], prologue=False), {})
        self.assertEqual(item_label(31010000), {"id": 31010000, "name": "灵魂箭"})
