import json
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bundled_support.dark_souls_2 import world


class DS2WorldProgressTest(unittest.TestCase):
    boss_rows = (("last_giant", "最后的巨人", "巨人陨落之森", 0x185E),)
    fire_id = "0A5A"
    fire_rows = [{"id": fire_id, "name": "防火女的住处", "area": "一线天森林", "discovered": True}]

    def setUp(self):
        self.anchor = 0x282C8
        self.data = bytearray(501928)
        struct.pack_into("<I", self.data, 0x20, 0x0A0A0000)
        source = Path(world.__file__).with_name("bonfires.json")
        fires = json.loads(source.read_text(encoding="utf-8"))
        ids = tuple(int(row[0], 16) for row in fires)
        struct.pack_into(f"<{len(ids)}H", self.data, self.anchor, *ids)

    def progress(self):
        return world.world_progress(bytes(self.data), self.boss_rows, self.fire_rows, journey=1)

    def seed_victory(self):
        for copy in (0, 0x604C):
            struct.pack_into("<I", self.data, self.anchor - 0x7B4 + 4 * 31 + copy, 2)
            self.data[self.anchor - 0x1598 + 971 // 8 + copy] |= 0x80 >> (971 % 8)
        self.data[self.anchor - 0xBD0 + 81 // 8] |= 0x80 >> (81 % 8)

    def test_victory_and_ascetic_respawn_are_distinguished(self):
        self.assertIs(self.progress()["boss_progress"][0]["unlocked"], False)
        self.seed_victory()
        self.assertIs(self.progress()["boss_progress"][0]["unlocked"], True)
        self.data[self.anchor - 0xBD0 + 81 // 8] = 0
        state = self.progress()["boss_progress"][0]
        self.assertIs(state["unlocked"], False)
        self.assertIs(state["ever_defeated"], True)
        self.assertEqual(state["defeats"], 2)

    def test_disagreeing_copies_leave_unknown(self):
        self.seed_victory()
        self.data[self.anchor - 0x7B4 + 4 * 31 + 0x604C] = 0
        self.assertIsNone(self.progress()["boss_progress"][0]["unlocked"])

    def test_compact_progress_keeps_lifetime_victories(self):
        self.seed_victory()
        result = world.world_progress(bytes(self.data), self.boss_rows, self.fire_rows, journey=1, details=False)
        self.assertEqual(result["boss_progress"], self.progress()["boss_progress"])
        self.assertEqual(result["boss_history"], self.progress()["boss_history"])
        self.assertEqual(result["world_progress"], {"bonfires": self.fire_rows})
        self.assertFalse(result["exploration_collections"])

    def test_event_flag_reads_stored_world_bits_and_unknown_values(self):
        self.seed_victory()
        self.assertIs(world.event_flag(self.data, 100971), True)
        self.assertIs(world.event_flag(self.data, 110000081), True)
        self.assertIs(world.event_flag(self.data, 110000086), False)
        self.assertIsNone(world.event_flag(self.data, 199000081))

    def test_bonfire_intensity_and_last_rested(self):
        self.data[self.anchor + 0x300] = 2
        struct.pack_into("<II", self.data, self.anchor + 0xC00, 0x0A020000, 2650)
        result = self.progress()["world_progress"]
        self.assertEqual(result["bonfires"][0]["intensity"], 3)
        self.assertEqual(result["last_rested"]["id"], self.fire_id)

    def test_bonfire_intensity_can_exceed_eight_and_caps_at_ninety_nine(self):
        self.data[self.anchor + 0x300] = 9
        self.assertEqual(self.progress()["world_progress"]["bonfires"][0]["intensity"], 10)
        result = world.world_progress(bytes(self.data), self.boss_rows, self.fire_rows, journey=95)
        self.assertEqual(result["world_progress"]["bonfires"][0]["intensity"], 99)

    def test_exploration_only_counts_map_records_and_taken_bits(self):
        struct.pack_into("<I", self.data, 0x20 + 0xB10, 0x0A020000)
        struct.pack_into("<I", self.data, self.anchor + 0x6C5C, 1)
        struct.pack_into("<2I", self.data, self.anchor + 0x6C60, 0x0A020000, 2)
        struct.pack_into("<2I", self.data, self.anchor + 0x7268, 10026000, 10026100)
        struct.pack_into("<2I", self.data, self.anchor + 0x7268 + 768, 0x1100001, 0x100401)
        row, = self.progress()["exploration_collections"]
        self.assertEqual((row["id"], row["value"], row["target"]), ("betwixt", 1, 2))
        self.assertEqual([item["owned"] for item in row["items"]], [True, False])

    def test_active_map_update_before_persistent_objects_does_not_hide_exploration(self):
        struct.pack_into("<I", self.data, 0x20 + 0xB10, 0x0A020000)
        struct.pack_into("<2I", self.data, self.anchor + 0x6C5C, 0x0A020000, 151)
        block = self.anchor + 0xCC68
        struct.pack_into("<3I", self.data, block - 4, 42, 0x0A020000, 35)
        for index in range(1, 42):
            struct.pack_into("<I", self.data, block + index * 0xC08, 0xFFFFFFFF)
        struct.pack_into("<I", self.data, block + 0x608, 10026000)
        struct.pack_into("<I", self.data, block + 0x908, 0x1100001)
        row, = self.progress()["exploration_collections"]
        self.assertEqual((row["id"], row["value"], row["target"]), ("betwixt", 1, 1))
