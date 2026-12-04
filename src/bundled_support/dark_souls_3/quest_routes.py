"""Authored NPC guides with independently confirmed progress markers."""

import json
from collections import defaultdict
from functools import cache
from pathlib import Path

from .npc import _dialogue_flag
from .route import AREA_BOSSES, AREA_NAMES, region_details


@cache
def guide_routes():
    root = Path(__file__).parent
    return [route for filename in ("quest_routes_main.json", "quest_routes_extra.json")
            for route in json.loads((root / filename).read_text(encoding="utf-8"))]


@cache
def npc_guide_data():
    names = {name for route in guide_routes() for name in route["names"]}
    locations = defaultdict(list)
    people = {}
    for area, name in AREA_NAMES.items():
        for npc_id, npc_name, detail in region_details()[area]["npcs"]:
            locations[npc_id].append({"area": area, "name": name, "detail": detail})
            if npc_name in names:
                people[npc_id] = (npc_name, area in {"ariandel", "heap", "ring", "filianore"})
    return locations, people


def quest_routes(flag_at, bosses, region_progress, next_area):
    defeated = {boss["id"]: boss["name"] for boss in bosses if boss["unlocked"] is True}
    alive = {boss["id"] for boss in bosses if boss["unlocked"] is False}
    next_bosses = AREA_BOSSES.get(next_area, ())
    result = []
    for route in guide_routes():
        blocked = any(flag_at(*_dialogue_flag(flag)) is True for flag in route.get("blocked_flags", ()))
        steps = []
        for step in route["steps"]:
            area = step["area"]
            recorded = step.get("boss") in defeated or any(
                flag_at(*_dialogue_flag(flag)) is True for flag in step.get("flags", ())
            )
            done = recorded and step.get("confirm") is True
            deadline = step.get("deadline")
            past_deadline = defeated.get(deadline) if not done else None
            priority = 0
            if not blocked and not done and not past_deadline and step.get("risk"):
                if deadline in alive and (deadline in next_bosses or area in region_progress or area == next_area):
                    priority = 100
                elif area == next_area:
                    priority = 60
            steps.append({"id": step["id"], "area": area, "area_name": AREA_NAMES[area], "text": step["text"],
                          "risk": step.get("risk"), "recorded": recorded, "done": done, "missed": False,
                          "past_deadline": past_deadline, "priority": priority})
        result.append({"id": route["id"], "names": route["names"], "goal": route["goal"],
                       "note": route["note"], "steps": steps, "blocked": blocked})
    return result
