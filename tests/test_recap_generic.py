import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import recap_generic
import app
from backup import repo_dir
from config import AppConfig, ManagedFolder, save
from recap_story import story_html
from store import commit_manual, fork_node, graph, init_repo, put_note

RECEIPT = {"backups": 1, "repo_size": "1 KB", "generated_at": "2026-12-08"}


def make_repo(root, count, same=False):
    repo = Path(root)
    init_repo(repo)
    for index in range(count):
        (repo / "save.dat").write_text("same" if same else str(index))
        commit_manual(repo, f"备份 {index}")
    return repo


def support(frames, seen=None):
    """frames[i] 是第 i 份备份（按时间）对应的槽位列表。"""
    def summarize(repo, commit_id, tools):
        parents = {n["id"]: n["parents"] for n in graph(repo, False, "main")["nodes"]}

        def depth(node_id):
            return 0 if not parents[node_id] else 1 + depth(parents[node_id][0])

        order = sorted(parents, key=depth)
        if seen is not None:
            seen.append(commit_id)
        return {"slots": frames[order.index(commit_id)], "achievements": []}
    return SimpleNamespace(id="elden_ring", module=SimpleNamespace(summarize=summarize))


def slot(seconds, deaths=None, bosses=(), level=None, label="槽 1 · 测试者", facts=None):
    rows = [{"name": name, "unlocked": done, "group": "区域"} for name, done in bosses]
    return {"label": label, "seconds": seconds, "play_time": "x",
            "facts": {**({"死亡次数": deaths} if deaths is not None else {}),
                      **({"等级": level} if level else {}), **(facts or {})},
            "boss_progress": rows or None}


class GenericRecapTests(unittest.TestCase):
    def build(self, frames, **kwargs):
        with tempfile.TemporaryDirectory() as directory:
            repo = make_repo(directory, len(frames))
            nodes = graph(repo, False, "main")["nodes"]
            return recap_generic.build_story(support(frames), repo, nodes, Path("."), "测试游戏", **kwargs)

    def test_single_backup_has_no_timeline_but_still_tells_the_story(self):
        story = self.build([[slot(7200, 30, [("甲", True), ("乙", False)], level=40,
                                  facts={"生命力": 30, "游戏难度": "普通"})]])
        self.assertEqual((story["points"], story["events"], story["deaths"], story["bosses_done"]), (1, [], 30, 1))
        self.assertEqual(story["character"], "测试者")
        page = story_html(story, RECEIPT)
        self.assertIn("目前只有这一份备份", page)
        self.assertIn("你击败过的对手", page)
        self.assertIn("游戏难度", page)
        self.assertNotIn("每月", page)
        self.assertNotIn("你的节奏", page)

    def test_joining_midway_keeps_earlier_progress_out_of_the_timeline(self):
        story = self.build([[slot(36000, 100, [("甲", True), ("乙", False)])],
                            [slot(39600, 130, [("甲", True), ("乙", True)])]])
        self.assertEqual([(e["name"], e["deaths"]) for e in story["events"]], [("乙", 30)])
        self.assertEqual((story["seconds_before_record"], story["bosses_recorded"]), (36000, 1))
        self.assertIn("发生在存档助手开始备份之前", story_html(story, RECEIPT))

    def test_games_without_deaths_levels_or_boss_lists_still_render(self):
        story = self.build([[slot(3000)], [slot(3600)]])
        page = story_html(story, RECEIPT)
        self.assertIn("你投入的时间", page)
        self.assertNotIn("那些倒下的瞬间", page)

    def test_no_death_count_means_no_death_content_anywhere(self):
        story = self.build([[slot(36000, None, [("甲", True), ("乙", False)])],
                            [slot(39600, None, [("甲", True), ("乙", True)])]])
        page = story_html(story, RECEIPT)
        self.assertNotIn("死亡", page)
        self.assertNotIn("倒下", page)
        self.assertIn("击败", page)

    def test_progress_is_reported_in_order_while_parsing(self):
        reports = []
        self.build([[slot(600 * (i + 1), i)] for i in range(5)], progress=lambda f, p: reports.append((f, p)))
        fractions = [f for f, _ in reports]
        self.assertEqual(fractions, sorted(fractions))
        self.assertTrue(all(0 <= f <= 1 for f in fractions))
        self.assertTrue(reports[0][1].startswith("解析存档"))
        self.assertEqual(reports[-1][1], "整理时间线")

    def test_restored_older_progress_is_ignored(self):
        story = self.build([[slot(5000, 10)], [slot(100, 1)], [slot(6000, 12)]])
        self.assertEqual((story["seconds"], story["deaths"]), (6000, 12))

    def test_selected_endpoint_wins_over_an_older_snapshot_with_more_progress(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = make_repo(directory, 2)
            history = graph(repo, False, "main")
            story = recap_generic.build_story(
                support([[slot(5000, 10), slot(7000, 20, label="另一位角色")], [slot(100, 1)]]),
                repo, history["nodes"], Path("."), "测试游戏", endpoint=history["current_id"],
            )
        self.assertEqual((story["seconds"], story["deaths"], story["character"]), (100, 1, "测试者"))

    def test_selected_slot_drives_the_whole_story(self):
        frames = [
            [{**slot(7000, 40, [("甲", True)]), "index": 0}, {**slot(100, 1), "index": 1}],
            [{**slot(8000, 50, [("甲", True)]), "index": 0}, {**slot(200, 2), "index": 1}],
        ]
        with tempfile.TemporaryDirectory() as directory:
            repo = make_repo(directory, 2)
            history = graph(repo, False, "main")
            args = (support(frames), repo, history["nodes"], Path("."), "测试游戏")
            options = {"endpoint": history["current_id"]}
            story = recap_generic.build_story(*args, **options, slot_index=1)
            self.assertIsNone(recap_generic.build_story(*args, **options, slot_index=2))
        self.assertEqual((story["seconds"], story["deaths"], story["points"], story["bosses_done"]), (200, 2, 2, 0))

    def test_api_reports_selected_branch_and_live_file(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root, live = base / "backups", base / "live"
            live.mkdir()
            (live / "save.dat").write_text("new unsaved progress")
            item = ManagedFolder("demo", "Demo", str(live))
            save(root, AppConfig(items=[item]))
            repo = repo_dir(root, item.id)
            init_repo(repo)
            (repo / "save.dat").write_text("old")
            old = commit_manual(repo, "Old")
            put_note(repo, old, "OLD_MILESTONE")
            (repo / "save.dat").write_text("main progress")
            main = commit_manual(repo, "Main")
            put_note(repo, main, "MAIN_MILESTONE")
            _, line = fork_node(repo, old, "other")
            (repo / "save.dat").write_text("branch progress")
            other = commit_manual(repo, "Branch")
            put_note(repo, other, "BRANCH_MILESTONE")

            scheduler = SimpleNamespace(data_lock=threading.RLock(), support=SimpleNamespace(for_item=lambda _: None))
            with patch.object(app, "ROOT", root):
                api = app.Api(scheduler)
                history_report = api.game_recap(item.id, main)
                live_report = api.game_recap(item.id, "live")
                self.assertTrue(history_report["ok"], history_report)
                self.assertTrue(live_report["ok"], live_report)
                history_report, live_report = history_report["html"], live_report["html"]
                self.assertFalse(api.game_recap(item.id, "missing")["ok"])
            self.assertIn("历史备份", history_report)
            self.assertIn("OLD_MILESTONE", history_report)
            self.assertIn("MAIN_MILESTONE", history_report)
            self.assertNotIn("BRANCH_MILESTONE", history_report)
            self.assertIn("所选存档 13 B", history_report)
            self.assertIn("游戏当前存档", live_report)
            self.assertIn("所选存档 20 B", live_report)
            self.assertIn("BRANCH_MILESTONE", live_report)
            self.assertNotIn("MAIN_MILESTONE", live_report)
            self.assertEqual(graph(repo, False, line)["current_id"], other)

    def test_time_budget_still_covers_both_ends_of_the_history(self):
        frames = [[slot(600 * (i + 1), i)] for i in range(9)]
        clock = iter(range(0, 1000, 100))
        seen = []
        with tempfile.TemporaryDirectory() as directory:
            repo = make_repo(directory, 9)
            nodes = graph(repo, False, "main")["nodes"]
            story = recap_generic.build_story(support(frames, seen), repo, nodes, Path("."), "测试游戏",
                                              budget=250, now=lambda: next(clock))
        self.assertFalse(story["coverage"]["complete"])
        self.assertGreaterEqual(story["seconds"], 5400)
        self.assertLess(story["coverage"]["snapshots"], 9)
        self.assertIn("抽取", story_html(story, RECEIPT))

    def test_bisect_order_visits_ends_first_and_each_index_once(self):
        order = recap_generic._bisect_order(10)
        self.assertEqual(order[:2], [0, 9])
        self.assertEqual(sorted(order), list(range(10)))


if __name__ == "__main__":
    unittest.main()
