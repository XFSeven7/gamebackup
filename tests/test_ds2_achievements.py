import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import vdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bundled_support.dark_souls_2.achievements import spell_progress, steam_achievements


class DarkSouls2AchievementTest(unittest.TestCase):
    def test_reads_both_groups_for_the_save_owner_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stats = root / "appcache" / "stats"
            stats.mkdir(parents=True)
            (stats / "UserGameStats_7_335300.bin").write_bytes(vdf.binary_dumps({"cache": {
                "1": {"data": -2147483646},
                "2": {"data": 32, "AchievementTimes": {"5": 1_700_000_000}},
            }}))
            with patch("bundled_support.dark_souls_2.achievements._steam_root", return_value=root):
                rows = steam_achievements(0x0110000100000007)
                other = steam_achievements(0x0110000100000008)
        self.assertEqual(len(rows), 38)
        self.assertEqual([row["id"] for row in rows if row["unlocked"]],
                         ["ACHIEVEMENT_01", "ACHIEVEMENT_31", "ACHIEVEMENT_37"])
        self.assertTrue(rows[-1]["unlocked_at"])
        self.assertTrue(all(row["unlocked"] is None and row["value"] is None for row in other))

    def test_missing_or_partial_cache_keeps_unknown_states(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stats = root / "appcache" / "stats"
            stats.mkdir(parents=True)
            (stats / "UserGameStats_7_335300.bin").write_bytes(vdf.binary_dumps({
                "cache": {"1": {"data": 0}, "2": {"data": "invalid"}}}))
            with patch("bundled_support.dark_souls_2.achievements._steam_root", return_value=root):
                rows = steam_achievements(0x0110000100000007)
                unknown = steam_achievements(None)
        self.assertTrue(all(row["unlocked"] is False for row in rows[:32]))
        self.assertTrue(all(row["unlocked"] is None for row in rows[32:]))
        self.assertEqual(len(unknown), 38)
        self.assertTrue(all(row["id"] and row["name"] and row["description"] for row in unknown))

    def test_scholar_collections_include_dlc_and_do_not_unlock_steam_achievements(self):
        self.assertEqual(spell_progress(None), {})
        held = {31_010_000}
        result = spell_progress(held, label=lambda item: {"name": "灵魂箭"} if item in held else {})
        groups = result["spell_collection"]
        collections = result["achievement_collections"]
        self.assertEqual([row["target"] for row in groups], [31, 28, 24, 23])
        self.assertEqual([sum(item["dlc"] for item in row["items"]) for row in groups], [2, 2, 3, 4])
        self.assertEqual([row["value"] for row in groups], [1, 0, 0, 0])
        self.assertEqual(next(item["name"] for item in groups[0]["items"] if item["owned"]), "灵魂箭")
        self.assertEqual([row["achievement_id"] for row in collections], [f"ACHIEVEMENT_{i}" for i in range(14, 18)])
        self.assertTrue(all(row["steam_only_unlock"] for row in collections))
        self.assertTrue(all(item["acquisition"]["hint"] and item["acquisition"]["areas"]
                            for group in groups for item in group["items"]))
