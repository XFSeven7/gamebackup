import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bundled_support.dark_souls.world_progress import read_world_progress


def area_data(offset, *codes):
    data = bytearray(offset + 12 + 4 * len(codes))
    struct.pack_into(f"<{3 + len(codes)}I", data, offset - 4, 0xFFFFFFFE, len(codes), 0, *codes)
    return data


def bonfire_record(entity, value):
    return struct.pack("<5I", 11, entity, value, 0, 0)


class DarkSoulsWorldProgressTests(unittest.TestCase):
    def test_area_layouts_and_unknown_names_preserve_visit_order(self):
        for offset in (0x1E4D4, 0x1E4E8):
            with self.subTest(offset=offset):
                areas = read_world_progress(area_data(offset, 101000, 101000, 140012, 199001), None)["areas"]
                self.assertEqual(areas, [
                    {"id": 101000, "name": "城外不死镇（上层） · 入口"},
                    {"id": 140012, "name": "病村、克拉格的住处 · 140012"},
                    {"id": 199001, "name": "未知区域 · 199001"},
                ])

    def test_empty_areas_are_distinct_from_unsupported_or_truncated_data(self):
        data = area_data(0x1E4D4)
        self.assertEqual(read_world_progress(data, None)["areas"], [])
        self.assertIsNone(read_world_progress(data[:-1], None)["areas"])
        self.assertIsNone(read_world_progress(area_data(0x1E4D4, 0), None)["areas"])
        self.assertEqual(read_world_progress(b"", None), {
            "areas": None, "bonfires": None, "warp_available": None,
        })

    def test_kindling_discovery_and_destination_flags_are_independent(self):
        data = bytearray(b"".join(bonfire_record(entity, value) for entity, value in (
            (1021960, 20), (1001960, 0), (1011962, 10), (1011961, 30), (1211964, 40),
        )))
        original = bytes(data)
        result = read_world_progress(data, {200, 215, 710}.__contains__)
        rows = {row["name"]: row for row in result["bonfires"]}
        states = {name: (row["discovered"], row["warp_unlocked"], row["kindling"]) for name, row in rows.items()}
        self.assertEqual(states["传火祭祀场"], (True, True, 1))
        self.assertEqual(states["底层篝火"], (False, False, 0))
        self.assertEqual(states["不死镇篝火"], (True, None, 0))
        self.assertEqual(states["铁匠安德烈附近"], (True, True, None))
        self.assertEqual(states["太阳祭坛"], (True, False, 2))
        self.assertEqual(states["市镇监牢"], (True, False, 3))
        self.assertEqual(states["公主的房间"], (None, False, None))
        self.assertFalse(result["warp_available"])
        self.assertFalse(read_world_progress(data, {706}.__contains__)["warp_available"])
        self.assertTrue(read_world_progress(data, {706, 710}.__contains__)["warp_available"])
        self.assertEqual(bytes(data), original)

    def test_kindling_can_be_read_without_event_flags(self):
        data = bonfire_record(1021960, 40)
        result = read_world_progress(data, None)
        firelink = next(row for row in result["bonfires"] if row["name"] == "传火祭祀场")
        self.assertEqual(firelink, {
            "name": "传火祭祀场", "area": "传火祭祀场", "discovered": True,
            "warp_unlocked": None, "kindling": 3,
        })
        self.assertIsNone(result["warp_available"])

    def test_unrecognized_duplicate_and_truncated_bonfire_records_are_unknown(self):
        for data in (
            bonfire_record(1021960, 0x1000A),
            bonfire_record(1021960, 10) * 2,
            bonfire_record(1021960, 10)[:-1],
        ):
            with self.subTest(data=data):
                self.assertIsNone(read_world_progress(data, None)["bonfires"])
                rows = read_world_progress(data, {200}.__contains__)["bonfires"]
                firelink = next(row for row in rows if row["name"] == "传火祭祀场")
                self.assertTrue(firelink["discovered"])
                self.assertIsNone(firelink["kindling"])
