"""Scholar progression map and NPC guides, with save evidence kept separate."""

import json
from collections import defaultdict
from functools import cache
from pathlib import Path

from .dialogue_links import npc_references

# Five columns give the four Great Soul routes room to branch from Majula.
_PHASES = (
    ("开局", (
        ("betwixt", 0, 2), ("majula", 1, 2), ("forest", 2, 1), ("heide", 2, 3),
        ("cathedral", 3, 4), ("wharf", 3, 3), ("bastille", 4, 2), ("luna", 5, 1),
    )),
    ("四个大灵魂", (
        ("sinner", 0, 0), ("huntsman", 0, 1), ("saints", 0, 2), ("shaded", 0, 3),
        ("purgatory", 1, 0), ("harvest", 1, 1), ("gutter", 1, 2), ("pharros", 1, 3), ("winter", 1, 4),
        ("earthen", 2, 1), ("gulch", 2, 2), ("tseldora", 2, 3), ("iron", 3, 1), ("sol", 4, 1),
    )),
    ("王城与结局", (
        ("castle", 0, 2), ("amana", 1, 2), ("crypt", 2, 2), ("aldia", 3, 2), ("aerie", 4, 2),
        ("shrine", 5, 2), ("dark", 5, 0), ("memories", 6, 2), ("throne", 7, 2),
    )),
    ("三顶王冠", (
        ("shulva", 0, 0), ("brume", 0, 2), ("loyce", 0, 4),
        ("sanctum", 1, 0), ("iron_passage", 1, 1), ("alonne", 1, 3), ("grand_cathedral", 1, 4),
        ("dragons_rest", 2, 0), ("outskirts", 2, 4),
    )),
)
_ROUTE_ORDER = (
    "betwixt", "majula", "forest", "heide", "wharf", "bastille", "sinner", "huntsman", "harvest", "earthen",
    "iron", "gutter", "gulch", "shaded", "pharros", "tseldora", "winter", "castle", "amana", "crypt",
    "aldia", "aerie", "shrine", "memories", "throne",
)
_FIRE_AREAS = {"龙之圣壁": "sanctum", "龙之圣壁深处": "dragons_rest", "大圣堂": "grand_cathedral"}
_BOSS_AREAS = {
    "executioners_chariot": "purgatory", "sinh": "dragons_rest", "elana": "dragons_rest",
    "graverobbers": "sanctum", "blue_smelter_demon": "iron_passage", "fume_knight": "brume", "alonne": "alonne",
    "aava": "loyce", "ivory_king": "grand_cathedral", "lud_zallen": "outskirts",
}
_RECOMMENDED = {
    "betwixt": (1, 15, 0, 0), "forest": (10, 30, 0, 3), "heide": (20, 40, 1, 4),
    "bastille": (30, 55, 3, 6), "huntsman": (40, 65, 4, 6), "shaded": (50, 75, 5, 7),
    "iron": (65, 95, 6, 9), "gulch": (65, 95, 6, 9), "castle": (85, 115, 8, 10),
    "throne": (110, 150, 9, 10), "brume": (120, 160, 10, 10), "shulva": (120, 160, 10, 10),
    "loyce": (120, 160, 10, 10),
}
_ALIASES = {"绿衣巡礼": "绿衣防火女", "大剑哥": "乌格的班荷特", "面具女": "米勒的卢卡提耶",
            "轮椅老头": "潜暗者格蓝达尔", "地图大叔": "制图人凯尔", "卖石女": "石商克洛安娜"}


@cache
def _data():
    return json.loads(Path(__file__).with_name("route_data.json").read_text(encoding="utf-8"))


@cache
def region_route():
    data = _data()
    checklists = json.loads(Path(__file__).with_name("route_checklists.json").read_text(encoding="utf-8"))
    people = defaultdict(list)
    for person in data["npcs"]:
        for area, place in person["locations"]:
            people[area].append((person["id"], person["name"], place))
    nodes = []
    for phase, (_, positions) in enumerate(_PHASES):
        for key, row, column in positions:
            name, summary, tasks, links, *warnings = data["areas"][key]
            node = {"id": key, "name": name, "phase": phase, "row": row, "column": column, "summary": summary,
                    "tasks": tasks, "checklist": checklists[key], "npcs": [], "npc_locations": people[key], "warnings": warnings,
                    "next": [(target, target not in _ROUTE_ORDER) for target in links],
                    "optional": key not in _ROUTE_ORDER}
            if key in _RECOMMENDED:
                lo, hi, minimum, maximum = _RECOMMENDED[key]
                node["preparation"] = {"level": [lo, hi], "weapon": [minimum, maximum]}
            nodes.append(node)
    return {"phases": [label for label, _ in _PHASES], "nodes": nodes, "npc_aliases": _ALIASES}


def route_progress(world, bosses):
    ids = {node["name"]: node["id"] for node in region_route()["nodes"]}
    ids.update(_FIRE_AREAS)
    ids.update({"巨人记忆": "memories", "远古暗穴": "dark", "不死刑场": "purgatory"})
    confirmed = defaultdict(list)
    fires = world.get("bonfires")
    for fire in fires or ():
        area = ids.get(fire.get("area"))
        if area and fire["discovered"] is True:
            confirmed[area].append(f"篝火已点燃 · {fire['name']}")
    for boss in bosses:
        area = _BOSS_AREAS.get(boss["id"]) or ids.get(boss.get("group"))
        if area and boss["unlocked"] is True:
            confirmed[area].append(f"已击败{boss['name']}")

    last = world.get("last_rested") or {}
    suggested = ids.get(last.get("area")) if isinstance(last, dict) else None
    if suggested in _ROUTE_ORDER[:7]:
        late = next((key for key in reversed(_ROUTE_ORDER[17:]) if key in confirmed), None)
        if late is not None:
            suggested = late
    if suggested is None and fires is not None:
        suggested = next((key for key in reversed(_ROUTE_ORDER) if key in confirmed), "betwixt")
    if suggested == "betwixt" and "betwixt" in confirmed:
        suggested = "majula"
    if suggested == "majula" and "majula" in confirmed:
        suggested = "forest"
    if world.get("credits_seen") and all(boss["unlocked"] is True for boss in bosses):
        suggested = None
    return {"region_route_progress": dict(confirmed), "region_route_next": suggested}


def route_details(bosses, progress, suggested, npc_evidence=()):
    evidence = {row["id"]: row for row in npc_evidence}
    known_bosses = {boss["id"]: boss["name"] for boss in bosses if boss["unlocked"] is True}
    areas = _data()["areas"]
    people, routes = [], []
    for person in _data()["npcs"]:
        key = person["id"]
        proven = evidence.get(key, {})
        places = [{"area": area, "name": areas[area][0], "detail": place} for area, place in person["locations"]]
        dialogue = proven.get("dialogue", "")
        people.append({"id": key, "name": person["name"], "description": person["description"],
                       "status": proven.get("status"), "dialogue": dialogue, "guide_locations": places,
                       **npc_references(key, dialogue)})
        steps = []
        for area, step_id, instruction, *caution in person["steps"]:
            risk = caution[0] if caution else None
            deadline = caution[1] if len(caution) == 2 else None
            done = step_id in proven.get("confirmed_steps", ())
            steps.append({"id": step_id, "area": area, "area_name": areas[area][0], "text": instruction,
                          "risk": risk, "done": done, "recorded": done, "missed": False,
                          "past_deadline": known_bosses.get(deadline) if not done else None,
                          "priority": 80 if risk and area == suggested else 55 if risk and area in progress else 0})
        routes.append({"id": key, "names": [person["name"]], "goal": person["goal"], "steps": steps,
                       "note": person.get("note"), "blocked": proven.get("blocked", False)})
    return {"npc_quests": people, "npc_quest_routes": routes}
