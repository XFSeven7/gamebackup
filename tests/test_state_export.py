import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from state_export import format_game_state


class GameStateExportTests(unittest.TestCase):
    def test_exports_selected_character_and_distinguishes_unknown_progress(self):
        summary = {
            "source_path": r"C:\Users\Player\save.sl2",
            "slots": [
                {"index": 0, "label": "其他角色"},
                {
                    "index": 2,
                    "label": "存档槽 3 · 测试角色",
                    "facts": {"当前周目": 3, "持有灵魂": 0},
                    "location": "王城",
                    "boss_progress": [
                        {"name": "希夫", "unlocked": True},
                        {"name": "双基", "unlocked": False},
                        {"name": "葛温", "unlocked": None},
                    ],
                    "inventory": {
                        "pouch": [{"name": "武器", "items": [{"name": "长剑 +10", "quantity": 1}]}],
                        "box": [{"name": "盾牌", "items": [{"name": "骑士盾 +10", "quantity": 1}]}],
                    },
                    "achievement_collections": [{
                        "name": "骑士的荣誉", "value": 46, "target": 47,
                        "items": [{"name": "亚尔特留斯大盾", "owned": False}],
                    }],
                    "npc_quests": [{"name": "索拉尔", "status": "已交谈", "dialogue_url": "https://example.com"}],
                },
            ],
            "achievements": [{"name": "骑士的荣誉", "unlocked": None}],
            "support_layout": {"labels": {"achievementScope": "Steam 成就"}},
        }
        text = format_game_state("黑暗之魂：重制版", summary, 2, "2026-12-07T22:49:19+04:00")
        for expected in ("存档槽 3 · 测试角色", "当前周目：3", "持有灵魂：0", "重生点：王城", "希夫",
                         "双基", "未确认：葛温", "长剑 +10 ×1", "木箱", "骑士盾 +10 ×1", "46/47",
                         "亚尔特留斯大盾", "Steam 成就", "状态未读取：骑士的荣誉", "索拉尔", "已交谈"):
            self.assertIn(expected, text)
        for unrelated in ("其他角色", "save.sl2", "https://example.com"):
            self.assertNotIn(unrelated, text)

    def test_missing_selected_slot_requires_refresh(self):
        with self.assertRaisesRegex(ValueError, "存档槽"):
            format_game_state("游戏", {"slots": [{"index": 0}]}, 2, "2026-12-07")
