import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bundled_support.dark_souls import recap
from recap_story import story_html


def slot(seconds, deaths, journey, defeated, level=10, label="存档槽 1 · 测试"):
    names = ("不死院恶魔", "牛头恶魔", "钟之石像鬼")
    return {"label": label, "seconds": seconds, "facts": {"死亡次数": deaths, "当前周目": journey, "等级": level},
            "boss_progress": [{"name": n, "group": "区域", "unlocked": n in defeated} for n in names]}


class DarkSoulsStoryTests(unittest.TestCase):
    def story(self, points):
        with mock.patch.object(recap, "_points", return_value=points),                 mock.patch.object(recap, "_achievements", return_value=None):
            return recap.build_story(Path("."), [], {})

    def test_boss_events_carry_deaths_and_time_between_victories(self):
        story = self.story([
            (1_000, 1, [slot(0, 0, 1, [])]),
            (2_000, 1, [slot(3600, 10, 1, ["不死院恶魔"])]),
            (3_000, 1, [slot(7200, 14, 1, ["不死院恶魔", "牛头恶魔"], level=20)]),
            (4_000, 1, [slot(100, 2, 1, [])]),  # 回档得到的旧进度
        ])
        bosses = [e for e in story["events"] if e["kind"] == "boss"]
        self.assertEqual([(e["name"], e["deaths"], e["took"]) for e in bosses],
                         [("不死院恶魔", 10, 3600), ("牛头恶魔", 4, 3600)])
        self.assertEqual(story["hardest"]["name"], "不死院恶魔")
        self.assertEqual((story["deaths"], story["level_end"]), (14, 20))

    def test_records_started_late_are_not_given_a_victory_time(self):
        story = self.story([(1_000, 1, [slot(5000, 30, 1, ["不死院恶魔"])]),
                            (2_000, 1, [slot(5600, 31, 1, ["不死院恶魔"])])])
        self.assertEqual(story["bosses_recorded"], 0)
        self.assertEqual(story["deaths_before_record"], 30)

    def test_selected_snapshot_supplies_character_and_final_progress(self):
        points = [
            (1_000, 1, [slot(5000, 30, 1, ["不死院恶魔"]), slot(8000, 42, 1, [], label="另一位角色")]),
            (2_000, 1, [slot(90, 2, 1, [])]),
        ]
        with mock.patch.object(recap, "_points", return_value=points), mock.patch.object(
            recap, "_achievements", return_value=None,
        ):
            story = recap.build_story(Path("."), [], endpoint="selected")
        self.assertEqual((story["character"], story["seconds"], story["deaths"], story["bosses_done"]),
                         ("测试", 90, 2, 0))

    def test_specialized_story_uses_selected_slot(self):
        points = [(1_000, 1, [
            {**slot(5000, 30, 1, ["不死院恶魔"]), "index": 0},
            {**slot(90, 2, 1, [], label="存档槽 2 · 第二位"), "index": 1},
        ])]
        with mock.patch.object(recap, "_points", return_value=points), mock.patch.object(
            recap, "_achievements", return_value=None,
        ):
            story = recap.build_story(Path("."), [], endpoint="selected", slot_index=1)
            self.assertIsNone(recap.build_story(Path("."), [], endpoint="selected", slot_index=2))
        self.assertEqual((story["character"], story["seconds"], story["deaths"], story["bosses_done"]),
                         ("第二位", 90, 2, 0))

    def test_new_journey_is_an_event_and_html_escapes(self):
        story = self.story([(1_000, 1, [slot(0, 0, 1, [], label="槽 · <b>")]),
                            (2_000, 1, [slot(60, 3, 2, [], label="槽 · <b>")])])
        self.assertEqual(story["events"][0]["kind"], "journey")
        page = story_html(story, {"backups": 2, "repo_size": "1 KB", "generated_at": "2026-12-08"})
        self.assertIn("&lt;b&gt;", page)
        self.assertNotIn("<b>击败", page)

    def test_flawless_victories_latest_night_and_covenant_verbs(self):
        from datetime import datetime
        night = int(datetime(2026, 12, 3, 5, 21).timestamp())
        evening = int(datetime(2026, 12, 2, 21, 0).timestamp())

        def with_covenant(row, covenant, hands=()):
            row["covenants"] = [{"name": covenant, "active": True, "joined": True, "rank": None}]
            row["loadout"] = {"equipment": [{"slot": "右手武器 1", "name": name} for name in hands]}
            return row

        story = self.story([
            (evening, 1, [with_covenant(slot(0, 0, 1, []), "白教", ("黑骑士戟 +3",))]),
            (evening + 600, 1, [with_covenant(slot(600, 0, 1, ["不死院恶魔"]), "太阳战士", ("黑骑士戟 +5",))]),
            (night, 1, [with_covenant(slot(900, 4, 1, ["不死院恶魔"]), "白教")]),
            (night + 600, 1, [with_covenant(slot(1500, 9, 1, ["不死院恶魔"]), "太阳战士")]),
        ])
        self.assertEqual([f["name"] for f in story["flawless"]], ["不死院恶魔"])
        self.assertEqual((story["latest_night"]["start"], story["latest_night"]["end"]), ("05:21", "05:31"))
        self.assertEqual(story["latest_night"]["deaths"], 5)
        self.assertEqual([e["text"] for e in story["covenants"]], ["加入 太阳战士", "回到 白教", "回到 太阳战士"])
        self.assertEqual(story["weapons"]["top"][0]["name"], "黑骑士戟")
        self.assertEqual(story["weapons"]["top"][0]["plus"], 5)
        page = story_html(story, {"backups": 4, "repo_size": "1 KB", "generated_at": "2026-12-08"})
        self.assertIn("一战成名", page)
        self.assertIn("最晚的一夜", page)

    def test_platinum_page_only_when_every_achievement_is_unlocked(self):
        base = self.story([(1_000, 1, [slot(0, 0, 1, [])]), (2_000, 1, [slot(60, 1, 1, [])])])
        receipt = {"backups": 2, "repo_size": "1 KB", "generated_at": "2026-12-08"}
        row = lambda name, at: {"id": name, "name": name, "description": "", "unlocked": True, "unlocked_at": at}
        full = {"total": 2, "unlocked": 2, "dated": 2, "recent": [{"time": "2026-12-07 23:06", "name": "B", "description": ""}],
                "first": None, "busiest_day": None,
                "platinum": {"name": "B", "time": "2026-12-07 23:06", "dated": True, "first": "2026-12-01 10:00"}}
        self.assertIn("白金达成", story_html({**base, "achievements": full}, receipt))
        partial = {**full, "unlocked": 1, "platinum": None}
        self.assertNotIn("白金", story_html({**base, "achievements": partial}, receipt))
        self.assertNotIn("白金", story_html({**base, "achievements": None}, receipt))

    def test_achievement_rows_report_platinum_only_when_complete(self):
        rows = [{"id": "a", "name": "A", "description": "", "unlocked": True, "unlocked_at": "2026-12-01 10:00"},
                {"id": "b", "name": "B", "description": "", "unlocked": True, "unlocked_at": "2026-12-07 23:06"}]
        with mock.patch.object(recap, "steam_achievements", return_value=rows),                 mock.patch.object(recap, "_steam_root", return_value=None):
            result = recap._achievements(Path("."), [(1, 7, [])])
            self.assertEqual(result["platinum"]["name"], "B")
            rows[0]["unlocked"] = False
            self.assertIsNone(recap._achievements(Path("."), [(1, 7, [])])["platinum"])


if __name__ == "__main__":
    unittest.main()
