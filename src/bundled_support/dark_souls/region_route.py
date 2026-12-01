"""The normal Dark Souls route and its save-dependent starting recommendation."""

import json
from pathlib import Path


REGION_ROUTE = json.loads(Path(__file__).with_name("region_route.json").read_text(encoding="utf-8"))
# Region progression and quest conditions: https://github.com/Grimrukh/soulstruct-vanilla/tree/main/darksouls1r/events
# Pickup flags are also used in exploration.json.
PARISH_BELL_RUNG = 11010700
BLIGHTTOWN_BELL_RUNG = 11400200
_MILESTONES = {
    "asylum": (("已击败不死院恶魔", 16),),
    "burg": (("已击败牛头恶魔", 11010901), ("已收到索拉尔的白标记蜡石", 50000000)),
    "parish": (("已击败钟之石像鬼", 3), ("第一口钟已响", PARISH_BELL_RUNG)),
    "lower": (("已击败羊头恶魔", 11010902),),
    "depths": (
        ("已拾取大块余烬", 51000500),
        ("劳伦迪斯已有获救记录", 1251, 1252, 1256, 1257, 11020602),
        ("已击败贪食魔龙", 2),
    ),
    "quelaag": (("已击败克拉格", 9), ("第二口钟已响", BLIGHTTOWN_BELL_RUNG)),
    "sens": (("已击败钢铁巨偶", 11),),
    "anor": (("已击败王城双基", 12), ("已取得王器", 710)),
    "vessel": (("已取得王器", 710), ("已放置王器", 11800100)),
    "altar": (("已放置王器", 11800100),),
    "sifearly": (("本篇希夫已击败", 5),),
    "kingsearly": (("已击败四王", 13),),
    "kaathe": (("已确认加入过吸魂鬼誓约", 11600594),),
    "dlcgate": (("已拾取破碎项链", 51700930),),
    "royal": (("已击败骑士阿尔特留斯", 11210001),),
    "chasm": (("已救出幼年希夫", 11210021, 11215042), ("已击败马努斯", 17)),
    "souls": (("已击败四王", 13), ("已击败白龙希斯", 14), ("已击败墓王尼特", 7), ("已击败混沌的温床", 10)),
    "siflate": (("本篇希夫已击败", 5),),
    "newlondo": (("已击败四王", 13),),
    "crystal": (("已击败白龙希斯", 14),),
    "catacombs": (("已击败三人羽织", 6),),
    "tomb": (("蕾亚已有获救记录", 1174, 1175, 1181), ("已击败墓王尼特", 7)),
    "izalith": (("已击败混沌的温床", 10),),
    "kiln": (("已击败乌薪王葛温", 15),),
}


def region_progress(is_set):
    if is_set is None:
        return {}
    progress = {}
    for region, milestones in _MILESTONES.items():
        records = [label for label, *flags in milestones if any(map(is_set, flags))]
        if records:
            progress[region] = records
    return progress


def recommended_region(is_set):
    if is_set is None:
        return None
    if is_set(11800100):  # Lordvessel placed
        return "kiln" if all(map(is_set, (13, 14, 7, 10))) else "souls"
    if is_set(710):  # Lordvessel obtained
        return "vessel"
    if is_set(11):  # Iron Golem defeated
        return "anor"
    parish_bell = is_set(PARISH_BELL_RUNG)
    blighttown_bell = is_set(BLIGHTTOWN_BELL_RUNG)
    if parish_bell and blighttown_bell:
        return "sens"
    if blighttown_bell:
        return "parish"
    if is_set(9):  # Quelaag defeated
        return "quelaag"
    if is_set(2):  # Gaping Dragon defeated
        return "blight"
    if is_set(11010902):  # Capra Demon defeated
        return "depths"
    if parish_bell:
        return "lower"
    if is_set(3) or is_set(11010901):  # Gargoyles or Taurus Demon defeated
        return "parish"
    return "burg" if is_set(16) else "asylum"
