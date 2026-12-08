import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import recap_generic
from recap_story import story_html
from store import commit_manual, graph, init_repo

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
