"""Connect current-journey Elden Ring milestones to the route guide."""

import json
from collections import defaultdict
from functools import cache
from pathlib import Path


@cache
def region_route():
    return json.loads(Path(__file__).with_name("region_route.json").read_text(encoding="utf-8"))


def region_progress(bosses):
    regions = defaultdict(list)
    for boss in bosses or ():
        if boss.get("route_area") and boss["unlocked"] is True:
            regions[boss["route_area"]].append(f"已击败{boss.get('display_name') or boss['name']}")
    return dict(regions)


def recommended_region(bosses):
    defeated = {boss["id"] for boss in bosses or () if boss["unlocked"] is True}
    if not defeated or 19000800 in defeated:
        return None
    for boss, area in (
        (11050800, "ending"), (13000800, "ashen"), (1252520800, "farum"), (11000800, "mountaintops"),
    ):
        if boss in defeated:
            return area
    shardbearers = {10000800, 14000800, 1252380800, 16000800, 12050800, 15000800}
    if len(defeated & shardbearers) >= 2:
        return "altus"
    if 10000800 in defeated:
        return "liurnia"
    if 10000850 in defeated:
        return "stormveil"
    return "limgrave"
