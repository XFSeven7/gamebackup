import hashlib
import struct
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import vdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bundled_support.elden_ring import annotate_nodes, load_index, read_save, save_index, scan_index, steam_achievements, summarize
from bundled_support.elden_ring.bosses import boss_progress
from bundled_support.elden_ring.collections import collection_progress
from bundled_support.elden_ring.npc import read_dialogues
from bundled_support.elden_ring.route import region_route
from store import commit_manual, graph, init_repo


def example_save(level=42, seconds=3723, body=False, clear_count=0, boss=False, *,
                 format_version=252, items=False, dialogue=False):
    data = bytearray(0x19603B0)
    data[:4] = b"BND4"
    struct.pack_into("<I", data, 12, 12)
    data[0x1901D05] = 1
    profile = 0x1901D0E + 0x24C
    name = "褪色".encode("utf-16-le")
    data[profile:profile + len(name)] = name
    struct.pack_into("<II", data, profile + 34, level, seconds)
    data[0x19003A0:0x19003B0] = hashlib.md5(data[0x19003B0:], usedforsecurity=False).digest()
    if body:
        slot = 0x300 + 0x280010
        stats = slot + (0xA020 if format_version < 82 else 0xA030)
        struct.pack_into("<I", data, slot + 16, format_version)
        if items:
            struct.pack_into("<II", data, slot + 0x30, 0x80000001, 16090010)
            stats += 13
        struct.pack_into("<8I", data, stats + 0x34, 30, 10, 10, 12, 10, 10, 10, 10)
        struct.pack_into("<3I", data, stats + 0x60, level, 500, 4000)
        data[stats + 0x94:stats + 0x94 + len(name)] = name
        data[stats + 0xB7] = 9
        held = stats + 0x280 + 0x124
        storage = held + 16 + 12 * (0xA80 + 0x180) + 116 + 140 + 24 + 4 + 156 + 12 + 303
        if items:
            struct.pack_into("<I3I3I", data, held, 2, 0x80000001, 1, 0, 0xB0000000 | 4200, 1, 1)
            struct.pack_into("<I3I3I", data, storage, 2, 0xA0000000 | 1051, 1, 0, 0xB0000000 | 258007, 1, 1)
        deaths = storage + 16 + 12 * (0x780 + 0x80) + 256
        regions_end = deaths + 4
        struct.pack_into("<I", data, regions_end + 0x6D, clear_count)
        deaths = regions_end + 40 + 77 + 8 + 52 + 0x1B588 + 8 + 3
        struct.pack_into("<I", data, deaths, 7)
        if boss:
            data[deaths + 26 + 11067 * 125 + 800 // 8] = 0x80
        if dialogue:
            # Conversation with miniature Ranni, flag 1034509407 in block 3121.
            data[deaths + 26 + 3121 * 125 + 407 // 8] |= 0x80 >> (407 % 8)
        save_body = memoryview(data)[slot + 16:slot + 0x280010]
        data[slot:slot + 16] = hashlib.md5(save_body, usedforsecurity=False).digest()
    return data


class EldenRingSummaryTest(unittest.TestCase):
    def test_npc_dialogue_requires_a_readable_and_enabled_interaction_flag(self):
        evidence = {
            "ranni": [{"flag": 7011, "block": 7, "text": "已确认的交谈"}],
            "leda": [{"flag": 7012, "block": 7, "text": "DLC 交谈", "dlc": True}],
            "unknown": [{"flag": 7013, "block": 900, "text": "超出可读范围"}],
        }
        flags = bytearray(900)
        flags[7 * 125 + 1] = 0x08
        with patch("bundled_support.elden_ring.npc._evidence", return_value=evidence):
            self.assertEqual(read_dialogues(flags, expansion=False), {"ranni": ""})
            self.assertEqual(read_dialogues(flags, expansion=True), {"ranni": "", "leda": "DLC 交谈"})
            flags[7 * 125 + 1] |= 0x10
            self.assertEqual(read_dialogues(flags, expansion=True)["ranni"], "已确认的交谈")

    def test_legendary_collections_read_equipment_upgrades_and_both_containers(self):
        route_areas = {node["id"] for node in region_route()["nodes"]}
        for version in (81, 252):
            with self.subTest(format_version=version):
                slot, = read_save(example_save(body=True, format_version=version, items=True))
                groups = collection_progress(slot["owned_items"])
                self.assertEqual([(group["value"], group["target"]) for group in groups],
                                 [(1, 9), (1, 6), (1, 7), (1, 8)])
                self.assertEqual([group["achievement_id"] for group in groups], ["ACH14", "ACH15", "ACH16", "ACH17"])
                for group in groups:
                    for item in group["items"]:
                        self.assertTrue(item["acquisition"]["hint"])
                        self.assertTrue(set(item["acquisition"]["areas"]) <= route_areas)
        unknown = collection_progress(read_save(example_save())[0]["owned_items"])
        self.assertTrue(all(group["value"] is None and all(item["owned"] is None for item in group["items"])
                            for group in unknown))

    def test_full_boss_roster_uses_defeat_flags_and_keeps_unknown_entries(self):
        flags = bytearray(0x1BF99F)
        for block in (13983, 3962, 11967, 12417):
            flags[block * 125 + 100] = 0x80
        flags[7 * 125 + 78] = 0x40
        full = boss_progress(flags, expansion=True)
        by_id = {row["id"]: row for row in full}
        self.assertEqual((len(by_id), sum(row["dlc"] for row in full)), (208, 43))
        self.assertEqual({row["id"] for row in full if row["unlocked"]},
                         {1252520800, 1041520800, 30200800, 20000800, 7625})
        self.assertEqual(by_id[1042360800]["name"], "大树守卫")
        self.assertIn("艾雷教堂", by_id[1042360800]["display_name"])
        base = boss_progress(flags, expansion=False)
        self.assertTrue(all(row["unlocked"] is None for row in base if row["dlc"]))
        self.assertTrue(all(row["unlocked"] is None for row in boss_progress()))
        self.assertTrue({row["route_area"] for row in full} <= {node["id"] for node in region_route()["nodes"]})

    def test_reads_active_character_profile_and_rejects_bad_checksum(self):
        data = example_save()
        slots = read_save(data)
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["index"], 1)
        self.assertEqual(slots[0]["label"], "槽 2 · 褪色")
        self.assertEqual(slots[0]["facts"], {"等级": 42})
        self.assertEqual(slots[0]["play_time"], "1:02:03")
        data[0x1901D0E + 0x24C] ^= 1
        with self.assertRaises(ValueError):
            read_save(data)

    def test_reads_world_flags_and_compares_the_selected_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "repo"
            init_repo(repo)
            live = repo / "ER0000.sl2"
            live.write_bytes(example_save(body=True))
            commit_manual(repo, "before")
            live.write_bytes(example_save(43, 3783, body=True, clear_count=7, boss=True, dialogue=True))
            selected = commit_manual(repo, "after")
            live.write_bytes(b"uncommitted")

            result = summarize(repo, selected, repo / "tools")
            slot = result["slots"][0]
            self.assertEqual(slot["facts"]["死亡次数"], 7)
            self.assertEqual(slot["facts"]["当前周目"], "第 8 周目（NG+7）")
            self.assertEqual(slot["facts"]["生命力"], 30)
            self.assertEqual(slot["facts"]["持有卢恩"], 500)
            self.assertEqual(slot["facts"]["本体已击败"], "接肢葛瑞克")
            godrick = next(boss for boss in slot["boss_progress"] if boss["id"] == 10000800)
            self.assertTrue(godrick["unlocked"])
            self.assertEqual(godrick["route_area"], "stormveil")
            self.assertFalse(slot["boss_unlocked"])  # Different journeys are separate.
            self.assertIn({"label": "等级", "before": 42, "after": 43}, slot["changes"])
            self.assertIn({"label": "当前周目", "before": "第 1 周目", "after": "第 8 周目（NG+7）"}, slot["changes"])
            self.assertIn({"label": "游玩时长", "before": "1:02:03", "after": "1:03:03"}, slot["changes"])
            self.assertEqual(slot["region_route_progress"]["stormveil"], ["已击败接肢葛瑞克"])
            self.assertEqual(slot["region_route_next"], "liurnia")
            self.assertIn("liurnia", {node["id"] for node in result["region_route"]["nodes"]})
            self.assertEqual(len(slot["npc_quests"]), 43)
            self.assertTrue(all(npc.get("portrait_url", "").startswith("https://") and npc["description"].strip()
                                for npc in slot["npc_quests"]))
            ranni = next(npc for npc in slot["npc_quests"] if npc["id"] == "ranni")
            self.assertTrue(ranni["dialogue_reference"])
            self.assertIn("娇小菈妮", ranni["dialogue"])
            self.assertIn("moonlight", {row["area"] for row in ranni["guide_locations"]})
            self.assertTrue(any(ranni["name"] in route["names"] for route in slot["npc_quest_routes"]))
            self.assertEqual(live.read_bytes(), b"uncommitted")

    def test_indexes_boss_defeat_between_commits_on_same_journey(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "repo"
            init_repo(repo)
            live = repo / "ER0000.sl2"
            live.write_bytes(example_save(body=True))
            commit_manual(repo, "before")
            live.write_bytes(example_save(seconds=3783, body=True, boss=True))
            selected = commit_manual(repo, "after")
            nodes = graph(repo, False, "main")["nodes"]
            needed = annotate_nodes(repo, nodes, {})
            index = scan_index(repo, repo / "tools", needed, lambda: False)
            save_index(repo, index, cache_version="1.0.0")
            self.assertFalse(annotate_nodes(repo, nodes, load_index(repo, cache_version="1.0.0")))
            newest = next(node for node in nodes if node["id"] == selected)
            self.assertEqual(newest["boss_milestone"]["defeated"], ["接肢葛瑞克"])

    def test_steam_cache_matches_the_owning_account_and_preserves_unlock_time(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            trophy = {"name": "ACH00", "display": {"name": {"schinese": "艾尔登法环"}}}
            schema = {"1245620": {"stats": {"1": {"bits": {"0": trophy, "3": {"name": "ACH01"}}}}}}
            (folder / "UserGameStatsSchema_1245620.bin").write_bytes(vdf.binary_dumps(schema))
            cache = {"cache": {"1": {"data": 1, "AchievementTimes": {"0": 1700000000}}}}
            (folder / "UserGameStats_12345_1245620.bin").write_bytes(vdf.binary_dumps(cache))
            with patch("bundled_support.elden_ring.achievements._stats_dirs", return_value=[folder]):
                rows = steam_achievements((0x01100001 << 32) | 12345)
                self.assertFalse(steam_achievements((0x01100001 << 32) | 54321))
            self.assertEqual(rows[0]["name"], "艾尔登法环")
            self.assertTrue(rows[0]["unlocked"])
            self.assertEqual(rows[0]["unlocked_at"], datetime.fromtimestamp(1700000000).strftime("%Y-%m-%d %H:%M"))
            self.assertIn(rows[0]["unlocked_at"], rows[0]["description"])
            self.assertFalse(rows[1]["unlocked"])
            self.assertEqual(rows[1]["unlocked_at"], "")
