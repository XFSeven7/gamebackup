import sys
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bundled_support.dark_souls import _changes, annotate_nodes, attach_boss_journeys, load_index, save_index, scan_index
from bundled_support.dark_souls.collections import collection_progress, inventory_sections
from bundled_support.dark_souls.save import _ANCHOR, _STATS, _bosses, _character, read_save
from bundled_support.dark_souls.steam_stats import achievement_rows
from game_support import GameSupportRegistry
from store import commit_auto, filter_auto_nodes, graph, init_repo


def character_bytes():
    data = bytearray(0x60000)
    anchor = 0x203
    data[anchor:anchor + len(_ANCHOR)] = _ANCHOR
    data[anchor - 271:anchor - 269] = "A".encode("utf-16-le")
    struct.pack_into("<H", data, anchor - 295, 1)
    for offset_from_anchor in _STATS.values():
        data[anchor + offset_from_anchor] = 10
    return data


class DarkSoulsSummaryTests(unittest.TestCase):
    def test_region_route_contains_first_playthrough_preparation_for_combat_areas(self):
        from bundled_support.dark_souls.region_route import REGION_ROUTE

        nodes = {node["id"]: node for node in REGION_ROUTE["nodes"]}
        for region, level, weapon in (
            ("asylum", [1, 6], [0, 0]),
            ("blight", [25, 40], [5, 5]),
            ("anor", [45, 60], [10, 10]),
            ("chasm", [60, 80], [12, 15]),
        ):
            with self.subTest(region=region):
                self.assertEqual(nodes[region]["preparation"], {"level": level, "weapon": weapon})
        self.assertEqual(nodes["kingsearly"]["preparation"], nodes["newlondo"]["preparation"])
        for node in nodes.values():
            if node["id"] in {"firelink", "vessel", "kaathe", "altar", "dlcgate", "souls", "linkfire", "darklord"}:
                self.assertNotIn("preparation", node)
                continue
            preparation = node["preparation"]
            level_min, level_max = preparation["level"]
            weapon_min, weapon_max = preparation["weapon"]
            self.assertTrue(1 <= level_min <= level_max, node["id"])
            self.assertTrue(0 <= weapon_min <= weapon_max <= 15, node["id"])

    def test_region_route_recommends_verified_milestones_and_links_each_node(self):
        from bundled_support.dark_souls.region_route import REGION_ROUTE, recommended_region, region_progress

        nodes = {node["id"]: node for node in REGION_ROUTE["nodes"]}
        self.assertEqual(len(nodes), 40)
        self.assertTrue(all(next_id in nodes for node in nodes.values() for next_id, _ in node["next"]))
        self.assertIsNone(recommended_region(None))
        self.assertEqual(region_progress(None), {})
        self.assertEqual(region_progress({51000500, 1251}.__contains__),
                         {"depths": ["已拾取大块余烬", "劳伦迪斯已有获救记录"]})
        for flags, expected in (
            ({16, 3}, "parish"),
            ({16, 3, 11010902}, "depths"),
            ({16, 9, 11400200, 11010902}, "parish"),
            ({16, 11010700, 11400200}, "sens"),
            ({710}, "vessel"),
            ({710, 11800100}, "souls"),
            ({710, 11800100, 13, 14, 7, 10}, "kiln"),
        ):
            with self.subTest(expected=expected):
                self.assertEqual(recommended_region(flags.__contains__), expected)

    def test_region_route_contains_boss_assistance_for_both_four_kings_routes(self):
        from bundled_support.dark_souls.region_route import REGION_ROUTE

        nodes = {node["id"]: node for node in REGION_ROUTE["nodes"]}
        assistance = REGION_ROUTE["boss_assistance"]
        self.assertEqual(len(assistance), 12)
        self.assertEqual(nodes["newlondo"]["assistance"], nodes["kingsearly"]["assistance"])
        self.assertEqual({node["assistance"] for node in nodes.values() if "assistance" in node},
                         set(assistance))
        four_kings = assistance[nodes["newlondo"]["assistance"]]
        self.assertIn("月光蝶", four_kings["helpers"][0]["condition"])
        manus = assistance[nodes["chasm"]["assistance"]]
        self.assertIn("救出幼年希夫", manus["helpers"][0]["condition"])
        self.assertIn("场内", manus["helpers"][0]["location"])
        self.assertTrue(assistance[nodes["dragon"]["assistance"]]["cutscene"])

    def test_region_route_npc_aliases_target_the_npc_quest_roster(self):
        from bundled_support.dark_souls.quests import quest_progress
        from bundled_support.dark_souls.region_route import REGION_ROUTE

        names = {quest["name"] for quest in quest_progress(None)}
        aliases = REGION_ROUTE["npc_aliases"]
        self.assertLessEqual(set(aliases.values()), names)
        self.assertEqual(aliases["安德烈"], "铁匠安德烈")
        self.assertEqual(aliases["幼年希夫"], "巨狼希夫")

    def test_journey_follows_the_event_flags_instead_of_a_fixed_byte(self):
        for offset, clears, ending in ((0x1F1AC, 0, 0), (0x1F1B8, 2, 1), (0x1F2D8, 258, 2)):
            with self.subTest(offset=hex(offset), clears=clears):
                data = character_bytes()
                data[0x203 + 0x1E3A7] = 0xFF
                self.assertNotIn("当前周目", _character(data, 0)["facts"])
                struct.pack_into("<4I", data, offset, 12, 0xFFFFFFFF, 1012962, 2048)
                struct.pack_into("<2I", data, offset + 17 - 0xC13, clears, ending)
                facts = _character(data, 0)["facts"]
                self.assertEqual(facts["当前周目"], clears + 1)
                self.assertEqual(facts.get("上一周目结局"), (None, "传火", "黑暗之王")[ending])
                struct.pack_into("<I", data, offset + 17 - 0xC13 + 4, 0xFFFFFFFF)
                self.assertNotIn("当前周目", _character(data, 0)["facts"])

    def test_compare_character_and_world_progress_between_backups(self):
        def snapshot(journey, advanced):
            return {
                "facts": {"当前周目": journey}, "play_time": "0:02:00", "boss_progress": [],
                "loadout": {"equipment": [{"slot": "右手武器 1", "name": "大剑" if advanced else "长剑"}],
                            "spells": [{"slot": "记忆槽 2", "name": "治疗"}] if advanced
                            else [{"slot": "记忆槽 1", "name": "火球"}]},
                "covenants": [{"name": "太阳战士", "active": advanced, "offerings": 10 if advanced else 0,
                               "rank": 1 if advanced else 0}],
                "gestures": [{"name": "欢呼", "unlocked": advanced}],
                "world_progress": {
                    "areas": [{"id": 101000, "name": "城外不死镇"}] if advanced else [],
                    "bonfires": [{"name": "不死镇篝火", "area": "城外不死镇", "discovered": advanced,
                                  "warp_unlocked": advanced, "kindling": int(advanced)}],
                },
                "npc_quests": [{"name": "铁匠安德烈", "supported": True,
                                "dialogue": "交出了余烬" if advanced else None}],
            }

        old = snapshot(1, False)
        changes = {row["label"]: row["after"] for row in _changes(snapshot(1, True), old)}
        self.assertEqual(changes, {
            "装备 · 右手武器 1": "大剑", "法术记忆 · 记忆槽 1": "无", "法术记忆 · 记忆槽 2": "治疗",
            "当前誓约": "太阳战士", "献祭 · 太阳战士": 10, "誓约阶级 · 太阳战士": 1, "新学动作": "欢呼",
            "新增到访区域": "城外不死镇", "点燃 · 不死镇篝火": "已点燃", "传送 · 不死镇篝火": "已解锁",
            "注火 · 不死镇篝火": 1, "对话 · 铁匠安德烈": "交出了余烬",
        })
        new_journey = snapshot(2, True)
        new_journey["facts"]["上一周目结局"] = "传火"
        changes = {row["label"]: row["after"] for row in _changes(new_journey, old)}
        self.assertEqual(changes["本次结局"], "传火")
        self.assertNotIn("新增到访区域", changes)
        self.assertNotIn("对话 · 铁匠安德烈", changes)
        self.assertIn("新学动作", changes)

    def test_character_reads_deaths_as_the_record_moves(self):
        for offset, deaths in ((0x1F1AC, 0), (0x1F1AC, 3), (0x1F1B8, 12), (0x1F2D8, 39)):
            with self.subTest(offset=hex(offset), deaths=deaths):
                data = character_bytes()
                self.assertNotIn("死亡次数", _character(data, 0)["facts"])
                struct.pack_into("<4I", data, offset, deaths, 0xFFFFFFFF, 1812960, 2048)
                self.assertEqual(_character(data, 0)["facts"]["死亡次数"], deaths)
                second_offset = 0x1F300
                struct.pack_into("<4I", data, second_offset, 7, 0xFFFFFFFF, 1812960, 2048)
                self.assertNotIn("死亡次数", _character(data, 0)["facts"])
                struct.pack_into("<I", data, second_offset + 12, 0)
                self.assertEqual(_character(data, 0)["facts"]["死亡次数"], deaths)

    def test_boss_index_reads_playthrough_and_deaths_independently_of_unknown_ending(self):
        data = character_bytes()
        offset = 0x1F2B8
        struct.pack_into("<4I", data, offset, 512, 0xFFFFFFFF, 1512961, 2048)
        cycle = offset + 17 - 0xC13
        data[cycle - 16:cycle - 4] = b"\xff" * 12
        struct.pack_into("<II", data, cycle, 2, 0xFFFFFFFF)
        facts = _character(data, 0, boss_only=True)["facts"]
        self.assertEqual(facts["当前周目"], 3)
        self.assertEqual(facts["死亡次数"], 512)
        self.assertNotIn("上一周目结局", facts)

    def test_journey_stats_use_arrival_or_single_victory_intervals_without_crossing_gaps(self):
        from bundled_support.dark_souls.journeys import boss_arrival_message, build_journeys

        names = ("不死院恶魔", "牛头恶魔", "钟之石像鬼", "贪食魔龙", "巨狼希夫")

        def sample(journey, deaths, *victories, message=""):
            slot = {"index": 0, "facts": {"当前周目": journey, "死亡次数": deaths},
                    "boss_progress": [{"name": name, "unlocked": name in victories} for name in names]}
            return slot, message

        a, b, c, d, e = names
        journeys = build_journeys([
            sample(1, 3), sample(1, 7, a),
            sample(1, 9, a, message=boss_arrival_message(0, 1, b)),
            sample(1, 12, a, b), sample(1, 14, a, b, c),
            (None, ""), sample(1, 20, a, b, c, d), sample(1, 21, a, b, c, d, e),
            sample(2, 22), sample(2, 24, a),
        ])
        self.assertEqual([row["journey"] for row in journeys], [2, 1])
        first, second = journeys[1], journeys[0]
        self.assertEqual(first["deaths"], {
            b: {"count": 3, "from": "arrival", "total": 5, "challenge": 3},
            c: {"count": 2, "from": "previous_victory", "total": 2, "challenge": None},
        })
        self.assertEqual(second["deaths"], {})
        self.assertEqual(sum(boss["unlocked"] for boss in first["bosses"]), 5)
        self.assertEqual(sum(boss["unlocked"] for boss in second["bosses"]), 1)
        self.assertEqual(first["death_totals"], {"observed": 21, "covered": 7, "unassigned": 14})
        self.assertEqual(second["death_totals"], {"observed": 2, "covered": 0, "unassigned": 2,
                                                 "gap": {"from_journey": 1, "count": 1}})

    def test_death_totals_merge_overlapping_challenges_and_leave_earlier_deaths_unallocated(self):
        from bundled_support.dark_souls.journeys import boss_arrival_message, build_journeys

        def sample(deaths, first=False, second=False, message=""):
            return {"index": 0, "facts": {"当前周目": 3, "死亡次数": deaths}, "boss_progress": [
                {"name": "牛头恶魔", "unlocked": first}, {"name": "钟之石像鬼", "unlocked": second},
            ]}, message

        samples = [sample(100, message=boss_arrival_message(0, 3, "牛头恶魔")),
                   sample(102, message=boss_arrival_message(0, 3, "钟之石像鬼")),
                   sample(104, first=True), sample(106, first=True, second=True)]
        row, = build_journeys(samples)
        self.assertEqual(sum(record["count"] for record in row["deaths"].values()), 8)
        self.assertEqual(row["deaths"]["牛头恶魔"]["total"], None)
        self.assertEqual(row["deaths"]["钟之石像鬼"]["total"], 2)
        self.assertEqual(row["deaths"]["钟之石像鬼"]["challenge"], 4)
        self.assertEqual(row["death_totals"], {"observed": 6, "covered": 6, "unassigned": 0,
                                               "gap": {"from_journey": None, "count": 100}})

        reset, = build_journeys([*samples, sample(101)])
        self.assertNotIn("death_totals", reset)

    def test_death_timeline_partitions_the_entire_counter_into_observed_intervals(self):
        from bundled_support.dark_souls.journeys import build_death_timeline

        def sample(journey, deaths, *wins):
            return {"facts": {"当前周目": journey, "死亡次数": deaths}, "boss_progress": [
                {"name": name, "unlocked": name in wins} for name in ("不死院恶魔", "牛头恶魔", "钟之石像鬼")
            ]}

        a, b, c = "不死院恶魔", "牛头恶魔", "钟之石像鬼"
        samples = [sample(1, 3), sample(1, 7, a), None, sample(1, 12, a, b, c),
                   sample(1, 14, a, b, c), sample(2, 16), sample(2, 18, a), sample(2, 20, a)]
        result = build_death_timeline(samples)
        intervals = result["intervals"]
        self.assertEqual([row["count"] for row in intervals], [7, 5, 2, 2, 2, 2])
        self.assertEqual(result["total"], 20)
        self.assertTrue(result["current"])
        self.assertEqual(intervals[0]["start"], "角色开始")
        self.assertIn(f"{b}、{c}", intervals[1]["end"])
        self.assertIn("第 1 周目", intervals[3]["start"])
        self.assertIn("第 2 周目", intervals[3]["end"])
        self.assertEqual(intervals[-1]["end"], "所选存档")
        self.assertFalse(build_death_timeline([*samples, sample(2, None, a)])["current"])

        reset = build_death_timeline([*samples, sample(2, 10, a), sample(2, 13, a, b)])
        self.assertEqual([row["count"] for row in reset["intervals"]], [10, 3])
        self.assertEqual(reset["total"], 13)

    def test_world_progress_and_pickups_follow_the_moving_flag_region(self):
        data = character_bytes()
        unrecognized = _character(data, 0)
        self.assertIsNone(unrecognized["boss_progress"])
        self.assertNotIn("觉醒之钟", unrecognized["facts"])
        self.assertIsNone(unrecognized["exploration_collections"])
        for offset in (0x1F1AC, 0x1F1B8, 0x1F2D8):
            with self.subTest(offset=hex(offset)):
                data = character_bytes()
                struct.pack_into("<4I", data, offset, 12, 0xFFFFFFFF, 1012962, 2048)
                base = offset + 17
                struct.pack_into("<I", data, base, 0x80008000)
                struct.pack_into("<I", data, base + 3924, 8)
                struct.pack_into("<I", data, base + 14104, 0x800000)
                struct.pack_into("<I", data, base + 24328, 0x20)
                struct.pack_into("<I", data, base + 28160, 0x80000000)
                slot = _character(data, 0)
                self.assertEqual([b["name"] for b in slot["boss_progress"] if b["unlocked"]], ["不死院恶魔"])
                self.assertEqual(slot["facts"]["觉醒之钟"], "2/2")
                self.assertEqual(slot["facts"]["王器"], "已取得")
                areas = slot["exploration_collections"]
                self.assertEqual(len(areas), 19)
                self.assertEqual(sum(area["target"] for area in areas), 375)
                self.assertEqual([(area["name"], area["value"]) for area in areas if area["value"]],
                                 [("传火祭祀场", 1)])
                self.assertEqual(areas[1]["items"][0], {"name": "人性（祭祀场水井）", "owned": True})
                marked = {item["name"]: item["achievement"] for area in areas for item in area["items"]
                          if item.get("achievement")}
                self.assertEqual(len(marked), 21)
                self.assertEqual(marked["龙纹盾（飞龙之谷）"], "骑士的荣誉")
                self.assertEqual(marked["魔法：疗愈（宝箱）"], "贤者的智慧")
                self.assertEqual(marked["咒术：混沌火焰鞭（宝箱）"], "咒术师的连结")
                self.assertEqual(marked["奇迹：阳光之剑（葛温德林区域）"], "圣女的祈祷")
                self.assertNotIn("魔法：黑暗雾", marked)
                for area in areas:
                    for item in area["items"]:
                        self.assertNotRegex(item["name"], r"[A-Za-z]")

    def test_npc_quests_follow_the_character_flags(self):
        data = character_bytes()
        roster = {row["name"]: row for row in _character(data, 0)["npc_quests"]}
        self.assertTrue(roster["索拉尔"]["supported"])
        self.assertTrue(roster["巨人铁匠"]["supported"])
        self.assertFalse(roster["黑铁的塔尔卡斯"]["supported"])
        for name in ("灵庙看守者伊丽莎白", "鹰眼戈夫", "黑铁的塔尔卡斯", "黄王杰雷麦亚"):
            self.assertIn(name, roster)
        self.assertTrue(all(row["status"] is None for row in roster.values()))
        for offset in (0x1F1AC, 0x1F2D8):
            with self.subTest(offset=hex(offset)):
                data = character_bytes()
                struct.pack_into("<4I", data, offset, 12, 0xFFFFFFFF, 1012962, 2048)
                base = offset + 17
                struct.pack_into("<I", data, base + 140, 0x8000)  # Griggs is a merchant (1112)
                struct.pack_into("<I", data, base + 164, 0x20000000)  # Quelana has not appeared (1290)
                struct.pack_into("<I", data, base + 148, 0x00020000)  # Rhea rescued (1174)
                struct.pack_into("<I", data, base + 192, 0x00000002)  # Sieglinde rescued (1542)
                struct.pack_into("<I", data, base + 232, 0x00000002)  # Ciaran received the soul (1862)
                struct.pack_into("<I", data, base + 204, 0x8000)  # Patches has pushed the player (1624)
                struct.pack_into("<I", data, base + 2660, 0x00200000)  # Kirk defeated in the Depths (11000810)
                rows = {row["name"]: row for row in _character(data, 0)["npc_quests"]}
                self.assertEqual(rows.keys(), roster.keys())
                self.assertEqual(rows["彼海姆的格里格斯"]["location"], "传火祭祀场")
                self.assertEqual(rows["克拉娜"]["status"], "尚未出现")
                self.assertEqual(rows["帕奇"]["status"], "已把玩家推下坑")
                self.assertEqual(rows["索尔隆德的圣女蕾亚"]["status"], "已获救")
                self.assertEqual(rows["卡塔利纳的吉克琳德"]["location"], "公爵书库")
                self.assertEqual(rows["王的先锋基亚蓝"]["status"], "已收到亚尔特留斯的灵魂")
                self.assertEqual(rows["刺针骑士寇克"]["status"], "已击败底层的入侵暗灵")
                self.assertIsNone(rows["索拉尔"]["status"])
                self.assertIsNone(rows["索拉尔"]["location"])

    def test_npc_encounters_follow_the_recommended_route(self):
        from bundled_support.dark_souls.quests import quest_progress

        rows = quest_progress(None)
        names = [row["name"] for row in rows]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len({row["description"] for row in rows}), len(names))
        self.assertTrue(all(row["description"].strip() for row in rows))
        self.assertEqual(names[0], "亚斯特拉的上级骑士奥斯卡")
        self.assertLess(names.index("卡利姆的罗特雷克"), names.index("索尔隆德的圣女蕾亚"))
        self.assertLess(names.index("灵庙看守者伊丽莎白"), names.index("巨狼希夫"))
        self.assertEqual(names[-1], "平抚黑暗的卡斯")
        self.assertEqual({row["name"] for row in rows if row["dlc"]},
                         {"灵庙看守者伊丽莎白", "伟哉切斯特", "王的先锋基亚蓝", "鹰眼戈夫"})

        alternate = [row["name"] for row in sorted(rows, key=lambda row: row["kaathe_order"])]
        self.assertCountEqual(alternate, names)
        self.assertLess(alternate.index("巨狼希夫"), alternate.index("平抚黑暗的卡斯"))
        self.assertLess(alternate.index("平抚黑暗的卡斯"), alternate.index("墓王尼特"))
        self.assertLess(alternate.index("平抚黑暗的卡斯"), alternate.index("灵庙看守者伊丽莎白"))

    def test_npc_dialogue_links_follow_the_saved_stage(self):
        from urllib.parse import parse_qs, unquote, urlsplit
        from bundled_support.dark_souls.quests import quest_progress

        rows = {row["name"]: row for row in quest_progress({1570, 1093}.__contains__)}
        lautrec = urlsplit(rows["卡利姆的罗特雷克"]["dialogue_url"])
        self.assertEqual(lautrec.netloc, "leminerva.github.io")
        self.assertEqual(parse_qs(lautrec.query)["type"], ["lautrec"])
        self.assertIn("牢房", unquote(lautrec.fragment))
        self.assertTrue(rows["卡利姆的罗特雷克"]["portrait_url"].endswith("/icons/dialogue1/lautrec.webp"))
        self.assertIn("书库塔", unquote(urlsplit(rows["大帽子罗根"]["dialogue_url"]).fragment))
        self.assertFalse(urlsplit(rows["索拉尔"]["dialogue_url"]).fragment)
        self.assertIsNone(rows["黑铁的塔尔卡斯"]["dialogue_url"])
        self.assertIsNone(rows["黑铁的塔尔卡斯"]["portrait_url"])

    def test_confirmed_npc_dialogue_overrides_the_general_quest_location(self):
        from urllib.parse import unquote, urlsplit
        from bundled_support.dark_souls.quests import quest_progress

        flags = {11810591, 11020599, 11010591, 11500591, 1008, 1493}
        rows = {row["name"]: row for row in quest_progress(flags.__contains__)}
        for name, heading in (
            ("亚斯特拉的上级骑士奥斯卡", "您打算怎么做？选择「是」"),
            ("索尔隆德的佩特鲁斯", "第2次攀谈"),
            ("索拉尔", "选择「是」后，您打算怎么做？选择「是」"),
            ("洋葱骑士杰克麦雅", "第1次攀谈"),
        ):
            row = rows[name]
            self.assertEqual(row["dialogue_anchor"], "confirmed")
            self.assertEqual(unquote(urlsplit(row["dialogue_url"]).fragment), f":~:text={heading}")

    def test_undead_merchant_dialogue_requires_each_merchants_own_greeting(self):
        from urllib.parse import parse_qs, unquote, urlsplit
        from bundled_support.dark_souls.quests import quest_progress

        male, female = "城外不死镇的商人（男）", "城外不死镇的商人（女）"
        cases = ((male, female, 71010070, "undeadman"), (female, male, 71000030, "undeadwoman"))
        for name, other, flag, kind in cases:
            with self.subTest(merchant=name):
                rows = {row["name"]: row for row in quest_progress({1400, 1410, flag}.__contains__)}
                row = rows[name]
                self.assertEqual(row["dialogue_anchor"], "confirmed")
                link = urlsplit(row["dialogue_url"])
                self.assertEqual(parse_qs(link.query)["type"], [kind])
                self.assertEqual(unquote(link.fragment), ":~:text=第1次攀谈")
                self.assertEqual(rows[other]["dialogue"], "")

    def test_shiva_dialogue_uses_the_saved_greetings_without_requiring_the_gesture(self):
        from urllib.parse import unquote, urlsplit
        from bundled_support.dark_souls.quests import quest_progress

        def shiva(flags):
            return next(row for row in quest_progress(flags.__contains__) if row["name"] == "东国的芝")

        # The relocation flag can also be set by Alvina. Membership and presence are not dialogue.
        flags = {281, 857, 1600, 11400582}
        self.assertEqual(shiva(flags)["dialogue"], "")
        for recorded, location, heading in (
            ({71200026}, "黑森林庭院", "加入森林的狩猎者誓约后，第1次攀谈"),
            ({71200026, 71200066}, "病村", "到达病村后，第1次攀谈"),
        ):
            with self.subTest(location=location):
                row = shiva(flags | recorded)
                self.assertIn(location, row["dialogue"])
                self.assertEqual(row["dialogue_anchor"], "confirmed")
                self.assertEqual(unquote(urlsplit(row["dialogue_url"]).fragment), f":~:text={heading}")

    def test_shiva_bodyguard_dialogue_uses_his_own_interaction_flags(self):
        from bundled_support.dark_souls.quests import quest_progress

        def bodyguard(flags):
            return next(row for row in quest_progress(flags.__contains__) if row["name"] == "芝的护卫")

        other_progress = {857, 1600, 1766, 71200026, 11400582}
        self.assertEqual(bodyguard(other_progress)["dialogue"], "")
        self.assertEqual(bodyguard(other_progress | {11200597})["dialogue"], "已触发护卫对话")
        self.assertEqual(bodyguard(other_progress | {11200597, 71200095})["dialogue"], "已与护卫完成对话")

    def test_crestfallen_warrior_dialogue_prefers_bell_conversations_to_auto_set_greetings(self):
        from urllib.parse import unquote, urlsplit
        from bundled_support.dark_souls.quests import quest_progress

        def warrior(flags):
            return next(row for row in quest_progress(flags.__contains__) if row["name"] == "灰心的战士")

        self.assertEqual(warrior({1460})["dialogue"], "")
        for flags, heading in (
            ({71100026}, "第1次攀谈"),
            ({71100026, 71100027, 71100028, 71100046}, "敲响一座苏醒之钟后，第1次攀谈"),
            ({71100026, 71100046, 71100047, 71100048}, "敲响一座苏醒之钟后，第3次攀谈"),
            ({71100026, 71100046, 71100047, 71100048, 71100049}, "敲响两座苏醒之钟后，第1次攀谈"),
        ):
            with self.subTest(heading=heading):
                row = warrior(flags)
                self.assertEqual(row["dialogue_anchor"], "confirmed")
                self.assertEqual(unquote(urlsplit(row["dialogue_url"]).fragment), f":~:text={heading}")

    def test_thorolund_party_dialogue_requires_individual_flags(self):
        from urllib.parse import unquote, urlsplit
        from bundled_support.dark_souls.quests import quest_progress

        cases = (
            ("索尔隆德的文斯", {71310023, 71310024}, "第2次攀谈"),
            ("索尔隆德的尼可", {71310032}, "在营火休息后攀谈"),
            ("索尔隆德的圣女蕾亚", {71020080}, "第1次攀谈"),
            ("索尔隆德的圣女蕾亚", {71020080, 11310590}, "击杀游魂化的文斯和尼可后攀谈"),
        )
        party = {name for name, _, _ in cases}
        shared_progress = {1171, 1211, 1221, 11020600}
        for name, flags, heading in cases:
            with self.subTest(npc=name, heading=heading):
                rows = {row["name"]: row for row in quest_progress((shared_progress | flags).__contains__)}
                self.assertEqual(rows[name]["dialogue_anchor"], "confirmed")
                self.assertEqual(unquote(urlsplit(rows[name]["dialogue_url"]).fragment), f":~:text={heading}")
                for other in party - {name}:
                    self.assertEqual(rows[other]["dialogue"], "")

    def test_lautrec_and_anastacia_dialogue_uses_stage_specific_interactions(self):
        from urllib.parse import unquote, urlsplit
        from bundled_support.dark_souls.quests import quest_progress

        lautrec = "卡利姆的罗特雷克"
        anastacia = "系火女安娜塔西亚"

        def rows(flags):
            return {row["name"]: row for row in quest_progress(flags.__contains__)}

        placement = {1140, 1577, 71020026}
        self.assertEqual(rows(placement)[lautrec]["dialogue"], "")
        self.assertFalse(rows(placement)[anastacia]["dialogue"])
        cases = (
            (lautrec, {71500038}, "在城外不死教区关押罗特雷克的牢房处，第1次攀谈"),
            (lautrec, {71500038, 71500047}, "未在城外不死教区救出罗特雷克，返回传火祭祀场后，第1次攀谈"),
            (lautrec, {71500048}, "未在城外不死教区攀谈，返回传火祭祀场后，第1次攀谈"),
            (lautrec, {71500048, 71500049}, "未在城外不死教区攀谈，返回传火祭祀场后，第2次攀谈"),
            (anastacia, {71020020}, "攀谈"),
            (anastacia, {71020020, 71020021}, "将防火女的灵魂换给安娜塔西亚后攀谈"),
        )
        for name, flags, heading in cases:
            with self.subTest(npc=name, heading=heading):
                row = rows(placement | flags)[name]
                self.assertTrue(row["dialogue"])
                self.assertEqual(row["dialogue_anchor"], "confirmed")
                self.assertEqual(unquote(urlsplit(row["dialogue_url"]).fragment), f":~:text={heading}")

    def test_griggs_dialogue_distinguishes_opening_the_door_from_conversation(self):
        from urllib.parse import unquote, urlsplit
        from bundled_support.dark_souls.quests import quest_progress

        def griggs(flags):
            return next(row for row in quest_progress(flags.__contains__) if row["name"] == "彼海姆的格里格斯")

        self.assertFalse(griggs({1111, 71010035})["dialogue"])
        self.assertFalse(griggs({1112, 1171, 71010035})["dialogue"])
        self.assertEqual(griggs({1112, 71020067})["dialogue"], "在传火祭祀场完成攀谈")
        cases = (
            ({1111, 71010040}, "用民宅钥匙开门后，第1次攀谈"),
            ({1112, 71010040, 71020057}, "返回传火祭祀场后，智力达到10或更高时攀谈"),
            ({1112, 71010040, 71020066, 71020067}, "蕾亚到达传火祭祀场后攀谈"),
        )
        for flags, heading in cases:
            with self.subTest(heading=heading):
                row = griggs(flags)
                self.assertTrue(row["dialogue"])
                self.assertEqual(row["dialogue_anchor"], "confirmed")
                self.assertEqual(unquote(urlsplit(row["dialogue_url"]).fragment), f":~:text={heading}")

    def test_public_save_dialogues_use_interaction_flags_and_headings(self):
        from urllib.parse import unquote, urlsplit
        from bundled_support.dark_souls.quests import quest_progress

        cases = (
            ("大帽子罗根", {11500594, 71020044, 11700592}, "击杀希斯后，学习罗根的全部魔法后攀谈"),
            ("杰纳的德纳尔", {71320008, 71320010}, "第2次完成交易后，互动列表-选择「交谈」"),
            ("寻找王者的芙拉姆特", {71800039, 71800035, 71800037}, "装满王器后攀谈"),
            ("灰心的商人", {71500001, 71500003, 71500004}, "互动列表-第2次选择「交谈」"),
            ("暗月女骑士", {71510081, 71510086}, "互动列表-第2次选择「交谈」"),
            ("半龙普莉希拉", {71100001}, "第1次攀谈"),
            ("伟哉切斯特", {71210015, 71210017, 71210018}, "互动列表-选择「交谈」"),
            ("王的先锋基亚蓝", {71210024, 11210591}, "您要将亚尔特留斯的灵魂交给对方吗？第2次选择「否」"),
            ("平抚黑暗的卡斯", {71600020, 71600012}, "您打算怎么做？选择「是」"),
        )
        other_flags = {1097, 1431, 71510036, 71510080, 71510082, 11100590, 71210004, 71210089}

        def rows(flags):
            return {row["name"]: row for row in quest_progress(flags.__contains__)}

        inactive = rows(other_flags)
        self.assertFalse(inactive["黯影太阳葛温德林"]["dialogue"])
        for name, flags, heading in cases:
            with self.subTest(npc=name):
                self.assertFalse(inactive[name]["dialogue"])
                row = rows(flags | other_flags)[name]
                self.assertTrue(row["dialogue"])
                self.assertEqual(row["dialogue_anchor"], "confirmed")
                self.assertEqual(unquote(urlsplit(row["dialogue_url"]).fragment), f":~:text={heading}")

    def test_quelana_confirms_saved_conversations_before_the_bed_of_chaos(self):
        from urllib.parse import unquote, urlsplit

        from bundled_support.dark_souls.quests import quest_progress

        for flags, label, heading in (
            ({1291}, "", None),
            ({1291, 71400058}, "在病村与克拉娜交谈", None),
            ({71400058, 71400060}, "交谈时拒绝学习咒术", "您打算怎么做？选择「否」"),
            ({1291, 71400058, 71400061}, "交谈并答应向克拉娜学习咒术", "您打算怎么做？选择「是」"),
            ({71400061, 71400063}, "答应学习咒术后首次攀谈", "选择「是」后，第1次攀谈"),
            ({71400061, 71400063, 71400064}, "答应学习咒术后再次攀谈", None),
            ({71400061, 71400066}, "答应学习咒术后再次攀谈", "选择「是」后，第4次攀谈"),
            ({71400061, 71400064, 11400594}, "击败混沌的温床后交谈并获赠咒术", "击杀混沌的温床后攀谈"),
        ):
            with self.subTest(flags=flags):
                row = next(row for row in quest_progress(flags.__contains__) if row["name"] == "克拉娜")
                self.assertEqual(row["dialogue"], label)
                self.assertEqual(row["dialogue_anchor"], "confirmed" if heading else None)
                fragment = unquote(urlsplit(row["dialogue_url"]).fragment)
                self.assertEqual(fragment, f":~:text={heading}" if heading else "")

    def test_chaos_servant_progress_confirms_dialogue_with_the_fair_lady(self):
        for active, unlocked, offerings, expected in (
            (0, 0, 0, ""),
            (9, 0, 0, "交谈并加入「混沌的仆人」"),
            (1, 1 << 9, 0, "交谈并加入「混沌的仆人」"),
            (9, 1 << 9, 1, "交谈并献上人性"),
        ):
            with self.subTest(active=active, unlocked=unlocked, offerings=offerings):
                data = character_bytes()
                data[0x15F] = active
                data[0x13F] = offerings
                struct.pack_into("<H", data, 0x16C, unlocked)
                row = next(row for row in _character(data, 0)["npc_quests"] if row["name"] == "混沌的女儿")
                self.assertEqual(row["dialogue"], expected)

    def test_andre_dialogue_requires_an_unlocked_gesture_and_consumed_teach_flag(self):
        data = character_bytes()
        offset = 0x1F1AC
        struct.pack_into("<4I", data, offset, 12, 0xFFFFFFFF, 1012962, 2048)
        gestures = 0x1E494
        for index in range(15):
            struct.pack_into("<HH", data, gestures + index * 4, (index + 1) * 2 + int(index < 6), index)
        data[gestures + 60:gestures + 64] = b"\xfe\xff\xff\xff"

        def andre():
            return next(row for row in _character(data, 0)["npc_quests"] if row["name"] == "铁匠安德烈")

        self.assertEqual(andre()["dialogue"], "")
        data[gestures + 7 * 4] |= 1
        pending_flag = offset + 17 + 8 * 4
        struct.pack_into("<I", data, pending_flag, 0x80000000 >> 26)
        self.assertEqual(andre()["dialogue"], "")
        struct.pack_into("<I", data, pending_flag, 0)
        self.assertIn("欢呼", andre()["dialogue"])
        self.assertEqual(andre()["dialogue_anchor"], "related")

    def test_npc_location_distinguishes_a_current_placement_from_a_past_event(self):
        from bundled_support.dark_souls.quests import quest_progress

        rows = {row["name"]: row for row in quest_progress({1570, 1090, 1322, 1012}.__contains__)}
        self.assertEqual(rows["卡利姆的罗特雷克"]["current_location"], "不死教区 · 教堂楼上尽头的牢房")
        self.assertEqual(rows["大帽子罗根"]["current_location"], "塞恩古城 · 滚石机关附近暗室的吊笼")
        self.assertEqual(rows["铁匠安德烈"]["location"], "不死教区")
        self.assertIsNone(rows["铁匠安德烈"]["current_location"])
        self.assertIsNone(rows["索拉尔"]["current_location"])

    def test_npc_dialogue_requires_evidence_separate_from_quest_stage(self):
        data = character_bytes()
        offset = 0x1F1AC
        struct.pack_into("<4I", data, offset, 12, 0xFFFFFFFF, 1012962, 2048)
        base = offset + 17
        struct.pack_into("<I", data, base + 196, 0x00000020)  # Lautrec's initial cell stage (1570)
        rows = {row["name"]: row for row in _character(data, 0)["npc_quests"]}
        self.assertEqual(rows["卡利姆的罗特雷克"]["status"], "仍在牢房")
        self.assertEqual(rows["卡利姆的罗特雷克"]["dialogue"], "")
        self.assertIsNone(rows["黑铁的塔尔卡斯"]["dialogue"])

        struct.pack_into("<I", data, base + 5192, 1)  # Lautrec's conversation reward (11020607)
        rows = {row["name"]: row for row in _character(data, 0)["npc_quests"]}
        self.assertEqual(rows["卡利姆的罗特雷克"]["dialogue"], "在传火祭祀场交谈并获赠太阳徽章")

    def test_npc_route_checks_preserve_irreversible_choices(self):
        from bundled_support.dark_souls.quest_routes import quest_routes

        routes = {row["id"]: row for row in quest_routes({1570, 11800100, 5, 1505}.__contains__)}
        self.assertGreater(routes["lautrec"]["steps"][0]["priority"], 0)
        self.assertFalse(routes["lautrec"]["steps"][0]["done"])
        self.assertTrue(routes["kaathe"]["blocked"])
        self.assertTrue(routes["sif"]["blocked"])
        self.assertTrue(routes["siegmeyer"]["blocked"])

        routes = {row["id"]: row for row in quest_routes({11215042, 11200000, 5, 1673, 11800100}.__contains__)}
        self.assertFalse(routes["sif"]["blocked"])
        self.assertTrue(routes["sif"]["steps"][0]["done"])
        self.assertFalse(routes["kaathe"]["blocked"])

    def test_dlc_item_labels_follow_obtainability_across_character_views(self):
        data = character_bytes()
        struct.pack_into("<4I", data, 0x1F1AC, 0, 0xFFFFFFFF, 1012962, 2048)
        for position, (kind, item_id) in enumerate(((0, 9012005), (0, 307005), (4, 2520), (2, 150))):
            struct.pack_into("<IIIII", data, 0x378 + position * 28, kind << 28, item_id, 1, 0, 1)
        struct.pack_into("<IIHB", data, 0xE490, 0x40000000 | 4530, 0, 1, 1)
        for offset in (0x294, 0x300):
            struct.pack_into("<20I", data, offset, *([0xFFFFFFFF] * 20))
        struct.pack_into("<I", data, 0x358, 2048)
        struct.pack_into("<I", data, 0x294 + 4, 1)
        struct.pack_into("<I", data, 0x300 + 4, 9012005)
        struct.pack_into("<24I", data, 0xE360, 4530, 6, *([0xFFFFFFFF, 0] * 11))
        slot = _character(data, 0)
        for place, marked in (("pouch", {"深渊大剑 +5", "破裂项链", "灾难戒指"}), ("box", {"黑焰"})):
            self.assertEqual({item["name"] for group in slot["inventory"][place]
                              for item in group["items"] if item.get("dlc")}, marked)
        self.assertEqual({item["name"] for group in slot["spell_collection"]
                          for item in group["items"] if item.get("dlc")},
                         {"黑暗弹", "黑暗飞沫", "黑暗雾", "追踪者", "黑焰"})
        self.assertEqual(slot["loadout"]["equipment"][1]["name"], "深渊大剑 +5")
        self.assertTrue(slot["loadout"]["equipment"][1]["dlc"])
        self.assertTrue(slot["loadout"]["spells"][0]["dlc"])
        pickups = {item["name"]: bool(item.get("dlc"))
                   for area in slot["exploration_collections"] for item in area["items"]}
        self.assertTrue(pickups["破碎项链（结晶巨偶）"])
        self.assertTrue(pickups["魔法：黑暗法球（市镇宝箱）"])
        self.assertFalse(pickups["人性（灵庙营火附近）"])
        self.assertFalse(pickups["蓝楔形石原盘（皇家御苑宝箱）"])

    def test_spell_collection_counts_unique_obtainable_spells_across_inventory_and_storage(self):
        data = character_bytes()
        for position, item_id in enumerate((3000, 3000, 3710, 5200)):
            struct.pack_into("<IIIII", data, 0x378 + position * 28, 0x40000000, item_id, 1, 0, 1)
        struct.pack_into("<IIHB", data, 0xE490, 0x40000000 | 4530, 0, 1, 1)
        struct.pack_into("<IIHB", data, 0xE490 + 32, 0x40000000 | 5000, 0, 1, 1)
        groups = _character(data, 0)["spell_collection"]
        self.assertEqual([(row["name"], row["value"], row["target"]) for row in groups],
                         [("魔法", 2, 28), ("咒术", 1, 20), ("奇迹", 1, 23)])
        spells = {item["name"]: item["owned"] for group in groups for item in group["items"]}
        self.assertTrue(spells["灵魂箭"])
        self.assertTrue(spells["黑暗弹"])
        self.assertTrue(spells["黑焰"])
        self.assertFalse(spells["强力灵魂箭"])
        self.assertNotIn("回避死亡", spells)

    def test_collection_counts_inventory_storage_and_upgraded_variants(self):
        data = bytearray(0x60000)
        struct.pack_into("<IIIII", data, 0x378, 0, 209003, 1, 0, 1)
        struct.pack_into("<IIIII", data, 0x378 + 28, 0x40000000, 3000, 2, 0, 1)
        struct.pack_into("<IIIII", data, 0x378 + 56, 0x40000000, 4010, 1, 0, 0)
        struct.pack_into("<IIIII", data, 0x378 + 84, 0x40000000, 3710, 1, 0, 1)
        struct.pack_into("<IIHB", data, 0xE490, 312705, 0, 1, 1)
        struct.pack_into("<IIHB", data, 0xE490 + 32, 0x40000000 | 3000, 0, 1, 1)
        struct.pack_into("<IIHB", data, 0xE490 + 64, 0x40000000 | 5000, 0, 1, 1)
        results = collection_progress(data)
        self.assertEqual([(row["value"], row["target"]) for row in results], [(2, 47), (1, 24), (0, 19), (1, 23)])
        self.assertEqual(results[0]["name"], "骑士的荣誉")
        self.assertEqual([group["achievement_id"] for group in results],
                         [f"ACHIEVEMENT_FRPG_ACHIEVEMENTS_{index:02}" for index in range(3, 7)])
        self.assertEqual([item["name"] for item in results[1]["items"] if item["owned"]], ["灵魂箭"])
        self.assertEqual(sum(not item["owned"] for item in results[0]["items"]), 45)

    def test_rare_weapon_collection_recognizes_both_dragonslayer_spear_ids(self):
        for pouch_id, box_id in ((1051000, 0), (1051300, 0), (0, 1051305), (1051000, 1051305)):
            with self.subTest(pouch_id=pouch_id, box_id=box_id):
                data = bytearray(0x60000)
                if pouch_id:
                    struct.pack_into("<IIIII", data, 0x378, 0, pouch_id, 1, 0, 1)
                if box_id:
                    struct.pack_into("<IIHB", data, 0xE490, box_id, 0, 1, 1)
                weapons = collection_progress(data)[0]
                self.assertEqual([item["name"] for item in weapons["items"] if item["owned"]], ["猎龙枪"])
                self.assertEqual(weapons["value"], 1)

    def test_boss_weapon_variants_share_names_and_count_once_across_storage(self):
        data = character_bytes()
        inventory = {
            857100: "斯摩的锤子",
            1205200: "暗月弓",
            1304400: "暗月锡杖",
            503200: "混沌之刃",
            704100: "巨偶斧",
            1052300: "月光蝶触角",
            1411100: "结晶环盾",
            311400: "亚尔特留斯大剑（诅咒）",
            307000: "亚尔特留斯大剑",
            201105: "结晶长剑 +5",
        }
        storage = {
            857105: "斯摩的锤子 +5",
            1510005: "亚尔特留斯大盾 +5",
            315700: "大王大剑",
        }
        for position, item_id in enumerate(inventory):
            struct.pack_into("<IIIII", data, 0x378 + 28 * position, 0, item_id, 1, 0, 1)
        for position, item_id in enumerate(storage):
            struct.pack_into("<IIHB", data, 0xE490 + 32 * position, item_id, 0, 1, 1)
        for offset in (0x294, 0x300):
            struct.pack_into("<20I", data, offset, *([0xFFFFFFFF] * 20))
        struct.pack_into("<I", data, 0x358, 2048)
        struct.pack_into("<I", data, 0x294 + 4, 1)
        struct.pack_into("<I", data, 0x300 + 4, 857100)

        slot = _character(data, 0)
        for place, names in (("pouch", inventory.values()), ("box", storage.values())):
            self.assertEqual({row["name"] for group in slot["inventory"][place]
                              if group["name"] == "武器与盾牌" for row in group["items"]}, set(names))
        self.assertEqual(slot["loadout"]["equipment"][1]["name"], "斯摩的锤子")
        weapons = slot["achievement_collections"][0]
        self.assertEqual(weapons["value"], 11)
        self.assertEqual(
            {item["name"] for item in weapons["items"] if item["owned"]},
            set(inventory.values()) - {"结晶长剑 +5"} | {"亚尔特留斯大盾", "大王大剑"},
        )

    def test_earliest_item_journey_is_distinct_from_collection_journey(self):
        groups = collection_progress(bytearray(0x60000))
        self.assertEqual([group["completion_journey"] for group in groups], [3, 1, 1, 2])
        items = {item["name"]: item for group in groups for item in group["items"]}
        self.assertEqual({name for name, item in items.items() if item["earliest_journey"] == 2},
                         {"大王大剑", "阳光之枪"})
        for name in ("亚尔特留斯大剑", "亚尔特留斯大剑（诅咒）", "亚尔特留斯大盾"):
            self.assertEqual(items[name]["earliest_journey"], 1)
            self.assertIn("希夫", items[name]["journey_note"])
        self.assertIn("葛温", items["阳光之枪"]["journey_note"])

    def test_achievement_items_have_acquisition_hints(self):
        from bundled_support.dark_souls.region_route import REGION_ROUTE

        groups = collection_progress(bytearray(0x60000))
        regions = {node["id"] for node in REGION_ROUTE["nodes"]}
        self.assertEqual([group["target"] for group in groups], [47, 24, 19, 23])
        for item in (item for group in groups for item in group["items"]):
            with self.subTest(item=item["name"]):
                source = item["acquisition"]
                self.assertTrue(source and source["hint"].strip())
                self.assertTrue(set(source["areas"]))
                self.assertEqual(set(source["areas"]) - regions, set())

    def test_inventory_separates_storage_and_preserves_quantities_and_upgrades(self):
        data = character_bytes()
        for i, (kind, item, count, exists) in enumerate((
            (0, 301004, 1, 1), (0, 301000, 1, 1), (0, 900000, 3, 1),
            (0x40000000, 500, 2, 1), (0x40000000, 500, 4, 1), (0x40000000, 500, 10, 0),
        )):
            struct.pack_into("<IIiII", data, 0x378 + i * 28, kind, item, count, 0, exists)
        struct.pack_into("<IIHB", data, 0xE490, 0x40000000 | 500, 0, 9, 1)
        struct.pack_into("<IIHB", data, 0xE490 + 32, 0x20000000 | 100, 0, 1, 1)
        inventory = _character(data, 0)["inventory"]
        places = {place: {group["name"]: {row["name"]: row["quantity"] for row in group["items"]}
                          for group in groups} for place, groups in inventory.items()}
        self.assertEqual(places["pouch"], {"武器与盾牌": {"大剑": 1, "大剑 +4": 1}, "消耗品与道具": {"人性": 6}})
        self.assertEqual(places["box"], {"戒指": {"哈维尔戒指": 1}, "消耗品与道具": {"人性": 9}})
        self.assertIsNone(inventory_sections(b""))
        self.assertNotIn("inventory", _character(data, 0, boss_only=True))

    def test_common_and_area_flags(self):
        data = bytearray(0x60000)
        before = _bosses(data)
        self.assertEqual(len(before), 26)
        self.assertFalse(any(boss["unlocked"] for boss in before))
        areas = {boss["name"]: boss["group"] for boss in before}
        self.assertEqual(areas["不死院恶魔"], "北方不死院")
        self.assertEqual(areas["离群恶魔"], "北方不死院")
        self.assertEqual(areas["钟之石像鬼"], "不死教区")
        self.assertEqual(areas["羊头恶魔"], "城外不死镇（下层）")
        self.assertEqual(areas["白龙希斯"], "结晶洞穴")
        self.assertEqual(areas["深渊之主马努斯"], "深渊洞穴（DLC）")
        self.assertEqual({boss["name"] for boss in before if boss.get("achievement")}, {
            "暗影太阳葛温德林", "半龙普莉希拉", "小隆德四王", "墓王尼特", "白龙希斯", "混沌的温床",
        })
        struct.pack_into("<I", data, 0, 0x80000000 >> 16)
        struct.pack_into("<I", data, 3952, 0x04000000)
        after = _bosses(data)
        self.assertEqual([boss["name"] for boss in after if boss["unlocked"]], ["不死院恶魔", "牛头恶魔"])
        old = {"facts": {"当前周目": 1}, "play_time": "0:00:10", "boss_progress": before}
        new = {**old, "boss_progress": after}
        self.assertEqual(_changes(new, old)[-1]["after"], "不死院恶魔、牛头恶魔")
        self.assertEqual(len(_changes({**new, "facts": {"当前周目": 2}}, old)), 1)
        self.assertEqual(_changes({**new, "facts": {}}, old), [])

    def test_missing_achievement_state_is_unknown(self):
        schema = {"4": {"bits": {"0": {"name": "tutorial"}}}}
        self.assertIsNone(achievement_rows(schema, {"crc": 0})[0]["unlocked"])
        self.assertFalse(achievement_rows(schema, {"4": {"data": 0}})[0]["unlocked"])
        self.assertTrue(achievement_rows(schema, {"4": {"data": 1}})[0]["unlocked"])

    def test_detects_manually_added_account_directory(self):
        registry = GameSupportRegistry()
        item = SimpleNamespace(steam_app_id="", path="NBGI/DARK SOULS REMASTERED/308136944")
        support = registry.for_item(item)
        self.assertEqual(support.id, "dark_souls")
        self.assertTrue(support.has_index)
        self.assertTrue(support.index_available(Path("unused")))
        self.assertFalse(support.available(Path("unused")))
        item.path = "NBGI/DARK SOULS REMASTERED/not-an-account"
        self.assertIsNone(registry.for_item(item))

    def test_invalid_archive(self):
        with self.assertRaises(ValueError):
            read_save(b"BND4" + bytes(700))

    def test_boss_branch_index_keeps_auto_victory_and_skips_new_journey(self):
        def read_snapshot(data, *, boss_only):
            self.assertTrue(boss_only)
            character = character_bytes()
            seconds, clears, defeated = data
            offset = 0x1F1AC
            struct.pack_into("<I", character, 8, seconds * 1000)
            struct.pack_into("<4I", character, offset, 12, 0xFFFFFFFF, 1012962, 2048)
            flags = offset + 17
            struct.pack_into("<2I", character, flags - 0xC13, clears, 0)
            if defeated:
                struct.pack_into("<I", character, flags, 0x80000000 >> 16)
                struct.pack_into("<I", character, flags + 3952, 0x04000000)
            return [_character(character, 0, boss_only=True)]

        with TemporaryDirectory() as directory:
            repo = Path(directory)
            init_repo(repo)
            save = repo / "DRAKS0005.sl2"
            ids = []
            for snapshot in ((1, 0, 0), (2, 0, 1), (3, 1, 0), (4, 2, 1)):
                save.write_bytes(bytes(snapshot))
                ids.append(commit_auto(repo))
            history = graph(repo, hide_auto=False, current_line="main")
            missing = annotate_nodes(repo, history["nodes"], {})
            self.assertEqual(len(missing), 4)
            with patch("bundled_support.dark_souls.read_save", side_effect=read_snapshot):
                index = scan_index(repo, repo / "tools", missing, lambda: False)
            save_index(repo, index, cache_version="1.0.4")
            self.assertFalse(annotate_nodes(repo, history["nodes"], load_index(repo, cache_version="1.0.4")))
            for node_id, saved_slot, expected_journeys in (
                (ids[1], (2, 0, 1), [1]), (ids[3], (4, 2, 1), [3, 2, 1]),
            ):
                summary = {"slots": read_snapshot(saved_slot, boss_only=True)}
                attach_boss_journeys(repo, node_id, summary, index)
                self.assertEqual([row["journey"] for row in summary["slots"][0]["boss_journeys"]], expected_journeys)
            marked = {node["id"]: node["boss_milestone"] for node in history["nodes"] if "boss_milestone" in node}
            names = ["不死院恶魔", "牛头恶魔"]
            self.assertEqual(marked, {ids[1]: {"names": names, "defeated": names}})
            filtered = filter_auto_nodes(history, True)
            self.assertEqual({node["id"] for node in filtered["nodes"]}, {ids[0], ids[1], ids[3]})
