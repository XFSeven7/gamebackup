import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from recap import build_recap, history_stats, recap_html


def node(day, auto=True, **extra):
    return {"id": str(day), "time": int(datetime(2026, 1, day, 12).timestamp()), "auto": auto, "message": "", **extra}


class RecapTests(unittest.TestCase):
    def test_history_stats(self):
        stats = history_stats([node(1), node(1), node(5, False, tags=["通关"], note="打败最终 Boss")])
        self.assertEqual((stats["backups"], stats["active_days"], stats["span_days"]), (3, 2, 5))
        self.assertEqual(stats["busiest_day"], {"date": "2026-01-01", "backups": 2})
        self.assertEqual(stats["milestones"][0]["title"], "通关")

    def test_empty_history_and_html_escaping(self):
        recap = build_recap("<b>游戏</b>", [], 0, 0, lambda n: f"{n} B", None, "", datetime(2026, 12, 8))
        page = recap_html(recap)
        self.assertIn("&lt;b&gt;游戏", page)
        self.assertIn("暂无专用解析", page)

    def test_game_section(self):
        summary = {"slots": [{"label": "槽 1", "play_time": "12h", "boss_progress": [{"unlocked": True}, {"unlocked": None}]}],
                   "achievements": [{"unlocked": True}, {"unlocked": False}]}
        page = recap_html(build_recap("游戏", [node(1)], 1, 1, str, summary, "游戏当前存档", datetime(2026, 12, 8)))
        self.assertIn("1 / 2", page)
        self.assertIn("12h", page)
