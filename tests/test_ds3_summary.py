import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from app import Api
from backup import add_folder, repo_dir, save_now
from bundled_support.dark_souls_3.npc import npc_quests
from scheduler import Scheduler
from store import graph


class DarkSouls3SummaryTest(unittest.TestCase):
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
