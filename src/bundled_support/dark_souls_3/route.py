"""DS3 route diagram and authored region guidance."""

import json
from functools import cache
from pathlib import Path


# (id, name, phase, row, column, gate, current-journey Boss IDs, connections)
_STOPS = (
    ("cemetery", "灰烬墓地", 0, 0, 2, "前往传火祭祀场", ("Iudex Gundyr",), (("shrine", False),)),
    ("shrine", "传火祭祀场", 0, 1, 2, "补给并回访 NPC", (), (("wall", False),)),
    ("wall", "洛斯里克高墙", 0, 2, 2, "取得小环旗", ("Vordt of the Boreal Valley",), (("settlement", False),)),
    ("settlement", "不死聚落", 0, 3, 2, "营救与招募 NPC", ("Curse-Rotted Greatwood",), (("road", False),)),
    ("road", "活祭品之路", 0, 4, 2, "通向两条岔路", ("Crystal Sage",), (("cathedral", False), ("farron", False))),
    ("cathedral", "幽邃教堂", 0, 5, 1, "取得小人偶", ("Deacons of the Deep",), (("farron", False), ("ariandel", True))),
    ("farron", "法兰要塞", 0, 5, 3, "熄灭三团火焰", ("Abyss Watchers",), (("catacombs", False),)),
    ("catacombs", "卡萨斯地下墓地", 1, 0, 2, "通往冷冽谷", ("High Lord Wolnir",), (("lake", True), ("irithyll", False))),
    ("lake", "熏烟湖", 1, 1, 1, "留意霍拉斯", ("Old Demon King",), ()),
    ("irithyll", "冷冽谷的伊鲁席尔", 1, 1, 3, "持小人偶穿过结界", ("Pontiff Sulyvahn",), (("anor", False), ("dungeon", False))),
    ("anor", "亚诺尔隆德", 1, 2, 2, "取得艾尔德利奇的薪柴", ("Aldrich, Devourer of Gods",), (("dancer", False),)),
    ("dungeon", "伊鲁席尔地下监牢", 1, 2, 4, "牢房与救援钥匙", (), (("capital", False), ("peak", True))),
    ("capital", "罪业之都", 1, 3, 4, "取得尤姆的薪柴", ("Yhorm the Giant",), (("dancer", False),)),
    ("dancer", "冷冽谷的舞娘", 1, 3, 2, "开启洛斯里克城", ("Dancer of the Boreal Valley",), (("castle", False), ("garden", True))),
    ("castle", "洛斯里克城", 1, 4, 2, "通过猎龙铠甲", ("Dragonslayer Armour",), (("archives", False),)),
    ("garden", "妖王庭院", 1, 4, 3, "取得古龙之道", ("Oceiros, the Consumed King",), (("untended", True), ("peak", True))),
    ("archives", "大书库", 1, 5, 2, "取得洛斯里克王子的薪柴", ("Lothric, Younger Prince",), (("kiln", False),)),
    ("untended", "无主墓地", 1, 5, 3, "探查无火祭祀场", ("Champion Gundyr",), ()),
    ("peak", "古龙顶端", 1, 5, 4, "用古龙之道进入", ("Ancient Wyvern", "Nameless King"), ()),
    ("kiln", "初始火炉", 1, 6, 2, "挑战薪王们的化身", ("Soul of Cinder",), (("heap", True),)),
    ("ariandel", "艾雷德尔的绘画世界", 2, 0, 1, "从幽邃教堂进入", ("Sister Friede", "Champion's Gravetender"), (("heap", True),)),
    ("heap", "聚集地", 2, 1, 2, "取得小使者旗", ("Demon Prince",), (("ring", False),)),
    ("ring", "环印城", 2, 2, 2, "穿过教堂之枪", ("Halflight, Spear of the Church", "Darkeater Midir"), (("filianore", False),)),
    ("filianore", "费莲诺尔的寝房与终点", 2, 3, 2, "挑战奴隶骑士盖尔", ("Slave Knight Gael",), ()),
)
_MAIN = ("cemetery", "wall", "cathedral", "farron", "catacombs", "irithyll", "anor", "capital",
         "dancer", "castle", "archives", "kiln")
_OPTIONAL = {"lake", "garden", "untended", "peak", "ariandel", "heap", "ring", "filianore"}
AREA_NAMES = {key: name for key, name, *_ in _STOPS}
AREA_BOSSES = {key: bosses for key, _, _, _, _, _, bosses, _ in _STOPS}


@cache
def region_details():
    return json.loads(Path(__file__).with_name("region_guide.json").read_text(encoding="utf-8"))


@cache
def region_route():
    details = region_details()
    nodes = []
    for key, name, phase, row, column, summary, _, links in _STOPS:
        guidance = details[key]
        nodes.append({
            "id": key, "name": name, "phase": phase, "row": row, "column": column,
            "summary": summary, "tasks": guidance["tasks"], "npcs": [],
            "npc_locations": guidance["npcs"], "warnings": guidance["warnings"],
            "next": links, "optional": key in _OPTIONAL,
        })
    return {
        "phases": ["开局与两条岔路", "薪王与传火", "DLC"],
        "npc_aliases": {
            "葛雷瑞特": "不死聚落的葛雷瑞特", "尤艾尔": "隆道尔的尤艾尔", "柯弭库斯": "大沼的柯弭库斯",
            "安里": "亚斯特拉的安里", "欧贝克": "彼海姆的欧贝克", "洋葱骑士": "卡塔利纳的杰克巴尔多",
            "希里丝": "薄暮之国的希里丝", "帕奇": "不屈的帕奇", "拉普": "失忆的拉普", "尤利娅": "隆道尔的尤利娅",
            "霍德里克": "圣骑士佛多林克", "佛多林克": "圣骑士佛多林克", "绘画少女": "画家",
        },
        "nodes": nodes,
    }


def route_progress(bosses):
    by_id = {boss["id"]: boss for boss in bosses}
    confirmed = {}
    for key, ids in AREA_BOSSES.items():
        defeats = [f"已击败{by_id[boss_id]['name']}" for boss_id in ids
                   if boss_id in by_id and by_id[boss_id]["unlocked"] is True]
        if defeats:
            confirmed[key] = defeats

    def incomplete(key):
        return any(by_id.get(boss_id, {}).get("unlocked") is False for boss_id in AREA_BOSSES[key])

    suggested = next((key for key in _MAIN if incomplete(key)), None)
    return {"region_route_progress": confirmed, "region_route_next": suggested}
