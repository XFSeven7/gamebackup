import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bundled_support.dark_souls_2.route import route_details, route_progress, region_route
from bundled_support.dark_souls_2.npc import npc_evidence


class DarkSouls2RouteTest(unittest.TestCase):
    def test_all_route_links_and_quest_steps_reference_real_regions(self):
        route = region_route()
        areas = {node["id"] for node in route["nodes"]}
        self.assertGreaterEqual(len(areas), 38)
        self.assertEqual(len(areas), len(route["nodes"]))
        for node in route["nodes"]:
            self.assertTrue(node["tasks"])
            self.assertTrue(node["checklist"], node["id"])
            self.assertTrue(all(key in areas for key, _ in node["next"]))
        details = route_details([], {}, None)
        quests = {quest["id"] for quest in details["npc_quests"]}
        self.assertGreaterEqual(len(quests), 14)
        self.assertTrue(all(npc_id in quests for node in route["nodes"] for npc_id, _, _ in node["npc_locations"]))
        self.assertTrue(all(step["area"] in areas for quest in details["npc_quest_routes"] for step in quest["steps"]))
        self.assertTrue(all(not step["done"] for quest in details["npc_quest_routes"] for step in quest["steps"]))

    def test_route_keeps_key_pickups_and_return_trips_visible(self):
        nodes = {node["id"]: node for node in region_route()["nodes"]}
        self.assertIn("重铁钥匙", " ".join(nodes["forest"]["checklist"]))
        self.assertIn("第三周目", " ".join(nodes["castle"]["checklist"]))
        self.assertIn("熔铁之楔", " ".join(nodes["brume"]["checklist"]))
        self.assertIn("驻军钥匙", " ".join(nodes["loyce"]["checklist"]))

    def test_bonfire_suggests_where_to_continue_without_claiming_a_boss_victory(self):
        fire = {"area": "巨人陨落之森", "name": "主塔", "discovered": True}
        boss = {"id": "last_giant", "name": "最后的巨人", "group": "巨人陨落之森", "unlocked": None}
        progress = route_progress({"bonfires": [fire], "last_rested": fire}, [boss])
        self.assertEqual(progress["region_route_next"], "forest")
        self.assertEqual(progress["region_route_progress"]["forest"], ["篝火已点燃 · 主塔"])
        boss["unlocked"] = True
        progress = route_progress({"bonfires": [fire], "last_rested": fire}, [boss])
        self.assertIn("已击败最后的巨人", progress["region_route_progress"]["forest"])

    def test_npc_guide_does_not_treat_boss_or_area_as_conversation(self):
        boss = {"id": "flexile_sentry", "name": "放逐执行者", "unlocked": True}
        data = route_details([boss], {"wharf": ["已点燃篝火"]}, "wharf")
        lucatiel = next(quest for quest in data["npc_quests"] if quest["id"] == "lucatiel")
        guide = next(quest for quest in data["npc_quest_routes"] if quest["id"] == "lucatiel")
        self.assertIsNone(lucatiel["status"])
        self.assertTrue(guide["steps"][0]["priority"] > 0)
        self.assertFalse(guide["steps"][0]["done"])

    def test_direct_conversation_and_migration_events_are_distinct(self):
        with patch("bundled_support.dark_souls_2.npc.event_flags", return_value={102765: True, 102482: True, 102810: True}):
            data = route_details([], {}, None, npc_evidence(None))
        people = {row["id"]: row for row in data["npc_quests"]}
        routes = {row["id"]: row for row in data["npc_quest_routes"]}
        self.assertEqual(people["licia"]["status"], "已记录迁往如蜜")
        self.assertFalse(people["licia"]["dialogue"])
        self.assertEqual(people["lucatiel"]["dialogue"], "密港")
        self.assertTrue(routes["lucatiel"]["steps"][0]["done"])
        self.assertFalse(routes["lucatiel"]["steps"][1]["done"])
        self.assertTrue(routes["navlaan"]["blocked"])

    def test_all_npcs_have_archive_and_portrait_even_before_meeting_them(self):
        people = route_details([], {}, None)["npc_quests"]
        self.assertEqual(len(people), 19)
        for person in people:
            with self.subTest(person=person["id"]):
                page = urlsplit(person["dialogue_url"])
                query = parse_qs(page.query)
                self.assertEqual(query.get("game"), ["2"])
                self.assertEqual(page.hostname, "leminerva.github.io")
                portrait = urlsplit(person["portrait_url"])
                self.assertEqual(portrait.netloc, page.netloc)
                self.assertEqual(portrait.path, f"/Dark-Souls-Documents/icons/dialogue2/{query['type'][0]}.webp")
                self.assertFalse(page.fragment)
                self.assertNotIn("dialogue_anchor", person)

    def test_confirmed_event_targets_only_the_corresponding_archive_heading(self):
        with patch("bundled_support.dark_souls_2.npc.event_flags", return_value={102090: True, 102482: True}):
            data = route_details([], {}, None, npc_evidence(None))
        people = {row["id"]: row for row in data["npc_quests"]}
        self.assertTrue(people["lucatiel"]["dialogue"])
        self.assertFalse(urlsplit(people["lucatiel"]["dialogue_url"]).fragment)
        herald = people["herald"]
        self.assertEqual(herald["dialogue_anchor"], "confirmed")
        self.assertEqual(unquote(urlsplit(herald["dialogue_url"]).fragment), ":~:text=第1次说话")
