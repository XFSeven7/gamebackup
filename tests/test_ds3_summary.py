import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from app import Api
from backup import add_folder, repo_dir, save_now
from bundled_support.dark_souls_3.items import achievement_collections, spell_collection
from bundled_support.dark_souls_3.npc import npc_quests
from bundled_support.dark_souls_3.progress import npc_rows
from bundled_support.dark_souls_3.quest_routes import quest_routes
from bundled_support.dark_souls_3.route import region_route
from scheduler import Scheduler
from store import graph


class DarkSouls3SummaryTest(unittest.TestCase):
    def test_achievement_items_have_acquisition_hints(self):
        groups = achievement_collections(spell_collection({}, {}), {}, {})
        regions = {node["id"] for node in region_route()["nodes"]}
        self.assertEqual([group["target"] for group in groups], [34, 27, 35, 107])
        for item in (item for group in groups for item in group["items"]):
            with self.subTest(item=item["name"]):
                source = item["acquisition"]
                self.assertTrue(source and source["hint"].strip())
                self.assertTrue(set(source["areas"]))
                self.assertEqual(set(source["areas"]) - regions, set())

    def test_quest_deadline_is_a_reminder_until_completion_is_proven(self):
        guide = {"id": "example", "names": ["示例"], "goal": "目标", "note": "提醒", "steps": [
            {"id": "talk", "area": "shrine", "text": "在祭祀场交谈", "risk": "首领战前交谈",
             "flags": [74000850], "deadline": "Example Boss", "confirm": True},
            {"id": "composite", "area": "shrine", "text": "交谈后继续下一操作", "flags": [74000850]},
        ]}
        defeated = [{"id": "Example Boss", "name": "示例首领", "unlocked": True}]
        with patch("bundled_support.dark_souls_3.quest_routes.guide_routes", return_value=[guide]):
            pending = quest_routes(lambda *_: False, defeated, {}, "wall")[0]["steps"][0]
            done, partial = quest_routes(lambda *_: True, defeated, {}, "wall")[0]["steps"]
        self.assertEqual(pending["area_name"], "传火祭祀场")
        self.assertEqual(pending["past_deadline"], "示例首领")
        self.assertFalse(pending["done"])
        self.assertFalse(pending["missed"])
        self.assertTrue(done["done"])
        self.assertFalse(done["past_deadline"])
        self.assertTrue(partial["recorded"])
        self.assertFalse(partial["done"])

    def test_ds3_regions_and_quest_steps_link_to_known_areas(self):
        nodes = region_route()["nodes"]
        areas = {node["id"] for node in nodes}
        self.assertEqual(len(areas), len(nodes))
        self.assertTrue({"shrine", "archives", "capital", "untended", "filianore"} <= areas)
        for node in nodes:
            self.assertTrue({area for area, _ in node["next"]} <= areas)
        guides = quest_routes(lambda *_: None, [], {}, None)
        self.assertGreaterEqual(len(guides), 15)
        self.assertTrue(all(step["area"] in areas for route in guides for step in route["steps"]))
        names = {npc["name"] for npc in npc_rows(lambda *_: None)}
        self.assertTrue({name for guide in guides for name in guide["names"]} <= names)

    def test_ds3_region_npcs_have_detail_portraits(self):
        portraits = {npc["id"] for npc in npc_rows(lambda *_: None) if npc.get("portrait_url")}
        regional_npcs = {npc_id for node in region_route()["nodes"] for npc_id, _, _ in node["npc_locations"]}
        self.assertEqual(regional_npcs - portraits, set())

    def test_ds3_npc_backgrounds_are_available_without_progress(self):
        rows = npc_rows(lambda *_: None)
        self.assertTrue(rows)
        self.assertTrue(any(npc.get("guide_only") for npc in rows))
        self.assertEqual([npc["name"] for npc in rows if not npc.get("description", "").strip()], [])

    def test_npc_dialogue_needs_direct_evidence_independent_of_rewards(self):
        rows = [("Andre", "铁匠安德烈", False, [(20, 1, "奖励")]), ("Other", "其他 NPC", False, [])]
        rules = {"Andre": {"lines": [[74000200, "传火祭祀场 · 初次交谈", "t400200/20000000"]]}}
        with patch("bundled_support.dark_souls_3.npc._npc_data", return_value=(rules, {})):
            recorded, other = npc_quests(rows, lambda offset, bit: (offset, bit) in {(20, 1), (192137, 7)})
            reward_only, _ = npc_quests(rows, lambda offset, bit: (offset, bit) == (20, 1))
        self.assertEqual(recorded["dialogue"], "传火祭祀场 · 初次交谈")
        self.assertEqual(reward_only["dialogue"], "")
        self.assertEqual(reward_only["status"], "已取得：奖励")
        self.assertIsNone(other["dialogue"])

    def test_boss_index_labels_only_same_journey_new_defeats(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "backup"
            live = Path(directory) / "DarkSoulsIII"
            live.mkdir()
            file = live / "DS30000.sl2"
            file.write_bytes(b"new game")
            item = add_folder(root, live, "黑暗之魂 3", "374320")
            repo = repo_dir(root, item.id)
            for data in (b"boss defeated", b"new journey"):
                file.write_bytes(data)
                self.assertTrue(save_now(root, item)["ok"])
            support = Scheduler(root).support.for_item(item).module

            def decode(data):
                slots = [{"index": 0, "name": "Demo", "play_seconds": 60,
                          "journey": 2 if data == b"new journey" else 1, "flags": data}]
                if data == b"boss defeated":
                    slots.append({"index": 1, "name": "Unknown details", "flags": None})
                return slots, None

            def bosses(flag_at):
                return [{"id": "example", "name": "首领", "unlocked": flag_at(0, 0)}]

            nodes = graph(repo, hide_auto=False, current_line="main")["nodes"]
            with patch.object(support, "read_save", side_effect=decode), patch.object(support, "boss_rows", bosses), \
                    patch.object(support, "event_flag", lambda flags, *_: flags != b"new game"):
                missing = support.annotate_nodes(repo, nodes, {})
                self.assertEqual(len(missing), 3)
                support.save_index(repo, support.scan_index(repo, root / "tools", missing, lambda: False))
            nodes = graph(repo, hide_auto=False, current_line="main")["nodes"]
            self.assertFalse(support.annotate_nodes(repo, nodes, support.load_index(repo)))
            milestones = [node["boss_milestone"]["names"] for node in nodes if "boss_milestone" in node]
            self.assertEqual(milestones, [["首领"]])
            self.assertTrue(next(node for node in nodes if "boss_milestone" in node)["progress_unverified"])

    def test_live_and_historical_summaries_use_the_correct_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "backup"
            live = Path(directory) / "DarkSoulsIII" / "011000010000002a"
            live.mkdir(parents=True)
            file = live / "DS30000.sl2"
            file.write_bytes(b"before")
            item = add_folder(root, live, "黑暗之魂 3")
            repo = repo_dir(root, item.id)
            commit = graph(repo, hide_auto=False, current_line="main")["current_id"]
            file.write_bytes(b"after")
            api = Api(Scheduler(root))
            support = api._scheduler.support.for_item(item)
            self.assertEqual(support.id, "dark_souls_3")

            def decode(data):
                return ([{"index": 0, "name": "Demo", "play_seconds": 60, "journey": 1,
                          "level": 10 if data == b"before" else 11, "flags": None}], None)

            with patch("app.ROOT", root), patch.object(support.module, "read_save", side_effect=decode):
                current = api.live_summary(item.id)
                historical = api.node_summary(item.id, commit)
            self.assertTrue(current["ok"], current)
            self.assertTrue(historical["ok"], historical)
            self.assertEqual(historical["slots"][0]["facts"]["等级"], 10)
            self.assertEqual(current["slots"][0]["facts"]["等级"], 11)
            self.assertIn({"label": "等级", "before": 10, "after": 11}, current["slots"][0]["changes"])
            self.assertEqual(graph(repo, hide_auto=False, current_line="main")["current_id"], commit)
