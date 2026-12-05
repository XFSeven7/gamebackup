"""Elden Ring NPC quest guides and directly recorded conversations."""

import json
from collections import defaultdict
from functools import cache
from pathlib import Path

from .events import read_flag
from .route import region_route


@cache
def _guides():
    people = {}
    routes = []
    for story in ("base", "dlc"):
        path = Path(__file__).with_name(f"npc_quests_{story}.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        people.update({npc["id"]: {**npc, "dlc": story == "dlc"} for npc in data["npcs"]})
        routes.extend(data["routes"])
    return people, routes


@cache
def _evidence():
    return json.loads(Path(__file__).with_name("npc_dialogue_evidence.json").read_text(encoding="utf-8"))


def npc_aliases():
    people, _ = _guides()
    return {alias: npc["name"] for npc in people.values() for alias in npc.get("aliases", ())}


def read_dialogues(flags, *, expansion):
    readings = {}
    for npc_id, rules in _evidence().items():
        checked = [(read_flag(flags, rule["flag"], rule["block"]), rule["text"]) for rule in rules
                   if expansion or not rule.get("dlc")]
        if any(state is not None for state, _ in checked):
            readings[npc_id] = "；".join(dict.fromkeys(text for state, text in checked if state is True))
    return readings


def npc_summary(dialogues, bosses, next_area):
    people, guides = _guides()
    evidence = _evidence()
    area_names = {node["id"]: node["name"] for node in region_route()["nodes"]}
    defeated = {boss["id"]: boss["name"] for boss in bosses if boss["unlocked"] is True}
    alive = {boss["id"]: boss["route_area"] for boss in bosses if boss["unlocked"] is False}
    locations = defaultdict(list)
    routes = []
    for guide in guides:
        steps = []
        for step in guide["steps"]:
            area = step["area"]
            where = {"area": area, "name": area_names[area], "detail": step["where"]}
            for npc_id in step.get("npc_ids", guide["npc_ids"]):
                if where not in locations[npc_id]:
                    locations[npc_id].append(where)
            deadline = step.get("deadline")
            risk = step.get("risk")
            past_deadline = defeated.get(deadline)
            priority = 0
            if risk and not past_deadline and next_area:
                if alive.get(deadline) == next_area:
                    priority = 100
                elif area == next_area:
                    priority = 60
            steps.append({"id": step["id"], "area": area, "area_name": area_names[area],
                          "text": step["text"], "risk": risk, "priority": priority,
                          "past_deadline": past_deadline, "done": False})
        routes.append({"id": guide["id"], "goal": guide["goal"], "note": guide.get("note"),
                       "names": [people[npc_id]["name"] for npc_id in guide["npc_ids"]], "steps": steps})
    quests = [{**npc, "guide_locations": locations[npc_id], "dialogue": dialogues.get(npc_id),
               "guide_only": npc_id not in evidence}
              for npc_id, npc in people.items()]
    return quests, routes
