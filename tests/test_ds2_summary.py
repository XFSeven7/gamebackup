import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from dulwich.repo import Repo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from app import Api
from backup import add_folder, repo_dir, save_now
from bundled_support.dark_souls_2 import _death_timeline, _new_bosses
from scheduler import Scheduler
from store import graph


def _save(*, name="", seconds=12, deaths=0, journey=1, victory=False, lit=False, bad_world=False):
    key = bytes.fromhex("599F9B699640A55236EE2D70835EC744")

    def block(size, data=b""):
        iv = bytes(range(16))
        payload = struct.pack("<I", len(data)) + data
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        body = iv + cipher.update(payload.ljust(size - 32, b"\0")) + cipher.finalize()
        return hashlib.md5(body, usedforsecurity=False).digest() + body

    roster = bytearray(0x1a84)
    encoded = name.encode("utf-16-le")
    roster[1286:1286 + len(encoded)] = encoded
    struct.pack_into("<I4xHH", roster, 1286 + 66, seconds, 10 if name else 1, 10)
    player = bytearray(111292)
    player[960:960 + len(encoded)] = encoded
    struct.pack_into("<9H", player, 32, *((7,) * 9 if name else (1,) * 9))
    struct.pack_into("<H", player, 56, 10 if name else 1)
    struct.pack_into("<I", player, 104, deaths)
    struct.pack_into("<I", player, 184, deaths)
    struct.pack_into("<I", player, 7272, min(deaths, 255))
    player[1024] = 10
    struct.pack_into("<H", player, 1028, journey)
    world = bytearray(501928)
    data = Path(__file__).resolve().parents[1] / "src/bundled_support/dark_souls_2/bonfires.json"
    ids = [int(row[0], 16) for row in json.loads(data.read_text(encoding="utf-8"))]
    struct.pack_into(f"<{len(ids)}H", world, 0x282C8, *ids)
    world[0x282C8 + 0x200] = lit
    if victory:
        world[0x185E] = 1
    # An occupied-looking body in a slot whose title entry has been deleted.
    deleted = bytearray(player)
    deleted[960:992] = "遗留角色".encode("utf-16-le").ljust(32, b"\0")
    world_block = block(0x7A8D0, world)
    if bad_world:
        world_block = b"\xff" + world_block[1:]
    blocks = [block(0x1AB0, roster), block(0x1B2E0, player)] + [block(0x1B2E0, deleted)] * 9
    blocks += [world_block] + [block(0x7A8D0)] * 9 + [block(0x200030), block(0x33E0)]
    raw = bytearray(64 + 32 * len(blocks))
    raw[:4] = b"BND4"
    struct.pack_into("<I", raw, 12, len(blocks))
    for i, payload in enumerate(blocks):
        struct.pack_into("<QI", raw, 72 + i * 32, len(payload), len(raw))
        raw.extend(payload)
    return raw


class DarkSouls2SummaryTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory) / "backup"
        live = Path(directory) / "DarkSoulsII" / "0110000100000001"
        live.mkdir(parents=True)
        self.file = live / "DS2SOFS0000.sl2"
        self.file.write_bytes(_save(seconds=0))
        self.item = add_folder(self.root, live, "黑暗之魂 2：原罪学者", "335300")
        self.scheduler = Scheduler(self.root)
        self.api = Api(self.scheduler)
        self.enterContext(patch("app.ROOT", self.root))

    def test_unnamed_live_and_archived_slot_is_visible_and_deleted_slots_are_hidden(self):
        for response in (self.api.live_summary(self.item.id), self.api.node_summary(self.item.id, self.head())):
            self.assertTrue(response["ok"], response)
            self.assertEqual(len(response["slots"]), 1)
            slot = response["slots"][0]
            self.assertEqual(slot["label"], "存档槽 1 · 尚未命名")
            self.assertEqual(slot["facts"]["角色"], "尚未命名")
            self.assertEqual(slot["facts"]["等级"], 1)
            self.assertEqual(slot["facts"]["死亡次数"], 0)
            self.assertIsNone(next(row for row in slot["boss_progress"] if row["id"] == "pursuer")["unlocked"])

    def test_named_transition_and_verified_death_intervals(self):
        for data in (_save(name="角色", seconds=17, deaths=1),
                     _save(name="角色", seconds=23, deaths=3, victory=True, lit=True)):
            self.file.write_bytes(data)
            self.assertTrue(save_now(self.root, self.item)["ok"])
        slot = self.api.node_summary(self.item.id, self.head())["slots"][0]
        self.assertTrue(slot["has_previous"])
        self.assertTrue(next(row for row in slot["boss_progress"] if row["id"] == "last_giant")["unlocked"])
        self.assertEqual([fire["id"] for fire in slot["world_progress"]["bonfires"] if fire["discovered"]], ["0A5A"])
        self.assertIn({"label": "新点燃篝火", "before": "无", "after": "防火女的住处"}, slot["changes"])
        self.assertEqual(slot["boss_death_timeline"]["total"], 3)
        self.assertEqual(sum(row["count"] for row in slot["boss_death_timeline"]["intervals"]), 3)

    def test_corrupt_world_leaves_character_readable(self):
        self.file.write_bytes(_save(name="角色", bad_world=True))
        response = self.api.live_summary(self.item.id)
        self.assertTrue(response["ok"], response)
        slot = response["slots"][0]
        self.assertIsNone(slot["world_progress"]["bonfires"])
        self.assertTrue(all(row["unlocked"] is None for row in slot["boss_progress"]))

    def test_death_counter_keeps_full_total_after_the_third_copy_saturates(self):
        self.file.write_bytes(_save(name="角色", seconds=60, deaths=361))
        response = self.api.live_summary(self.item.id)
        self.assertTrue(response["ok"], response)
        self.assertEqual(response["slots"][0]["facts"]["死亡次数"], 361)

    def test_detailed_summary_uses_the_same_slots_on_live_and_historical_nodes(self):
        for response in (self.api.live_summary(self.item.id), self.api.node_summary(self.item.id, self.head())):
            self.assertTrue(response["ok"], response)
            self.assertEqual(set(response["support_layout"]["tabs"]),
                             {"boss", "exploration", "quests", "route", "achievements", "inventory", "character"})
            self.assertEqual(len(response["achievements"]), 38)
            self.assertTrue(all(row["unlocked"] is None for row in response["achievements"]))
            self.assertGreaterEqual(len(response["region_route"]["nodes"]), 40)
            slot, = response["slots"]
            self.assertEqual(slot["inventory"], {"pouch": [], "box": []})
            self.assertEqual([group["target"] for group in slot["spell_collection"]], [31, 28, 24, 23])
            self.assertTrue(slot["npc_quest_routes"])

    def test_branch_index_marks_new_boss_on_named_slot_after_prologue(self):
        self.file.write_bytes(_save(name="角色", seconds=25, victory=True))
        self.assertTrue(save_now(self.root, self.item)["ok"])
        repository = repo_dir(self.root, self.item.id)
        support = self.scheduler.support.for_item(self.item)
        module = support.module
        nodes = graph(repository, hide_auto=False, current_line="main")["nodes"]
        missing = module.annotate_nodes(repository, nodes, {})
        self.assertEqual(len(missing), 2)
        index = module.scan_index(repository, self.root / "tools", missing, lambda: False)
        module.save_index(repository, index, cache_version=support.version)
        self.assertFalse(module.annotate_nodes(repository, nodes, module.load_index(repository, cache_version=support.version)))
        node = next(node for node in nodes if node["id"] == self.head())
        self.assertEqual(node["boss_milestone"]["defeated"], ["最后的巨人"])

    def test_lifetime_count_detects_victory_between_undefeated_snapshots(self):
        def snapshot(defeats, current):
            return {"facts": {"当前周目": 1},
                    "boss_progress": [{"id": "giant", "name": "最后的巨人", "unlocked": current, "defeats": defeats}]}

        self.assertEqual(_new_bosses(snapshot(0, None), snapshot(1, False)), ["最后的巨人"])
        self.assertEqual(_new_bosses(snapshot(1, True), snapshot(2, True)), ["最后的巨人"])

    def test_unreadable_snapshot_before_counter_reset_does_not_inflate_total(self):
        def checkpoint(deaths, defeated=False):
            facts = {"当前周目": 1}
            if deaths is not None:
                facts["死亡次数"] = deaths
            return {"facts": facts, "boss_progress": [{"id": "giant", "name": "巨人", "unlocked": defeated}]}

        timeline = _death_timeline([checkpoint(0), checkpoint(50, True), checkpoint(None),
                                    checkpoint(2), checkpoint(4, True)], True)
        self.assertEqual(timeline["total"], 4)
        self.assertEqual([row["count"] for row in timeline["intervals"]], [2, 2])

    def test_same_journey_boss_reset_does_not_repeat_first_victory(self):
        def checkpoint(deaths, defeated):
            return {"facts": {"当前周目": 1, "死亡次数": deaths},
                    "boss_progress": [{"id": "giant", "name": "巨人", "unlocked": defeated}]}

        timeline = _death_timeline([checkpoint(0, False), checkpoint(2, True), checkpoint(3, False),
                                    checkpoint(4, True)], True)
        self.assertEqual([row["end"] for row in timeline["intervals"]], ["第 1 周目首次确认击败巨人", "所选存档"])

    def head(self):
        with Repo(str(repo_dir(self.root, self.item.id))) as repository:
            return repository.head().decode("ascii")
