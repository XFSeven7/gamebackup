"""Recommended DS3 route. Only explicit current-journey boss flags mark progress."""


# Region prerequisites cross-checked against the Small Doll and Cinders gates:
# https://github.com/thefifthmatt/SoulsRandomizers/blob/master/DS3Randomizer/README.md
# https://github.com/darthdemono/save-file-analyzer/blob/0b935a76020908545e1562deda6e3798b9e1a317/games/fromsoftware/db_ds3/boss_route.json
_STOPS = (
    ("cemetery", "灰烬墓地", 0, 0, 2, "前往传火祭祀场", ("Iudex Gundyr",),
     ("击败灰烬审判者古达，用螺旋剑点燃传火祭祀场的篝火。",), (), (("wall", False),)),
    ("wall", "洛斯里克高墙", 0, 1, 2, "取得小环旗", ("Vordt of the Boreal Valley",),
     ("向主祭艾玛取得小环旗，击败冷冽谷的玻尔多后在悬崖边举旗。",),
     ("可在塔下牢房救出葛雷瑞特。",), (("settlement", False),)),
    ("settlement", "不死聚落", 0, 2, 2, "穿过聚落进入活祭品之路", ("Curse-Rotted Greatwood",),
     ("从有升降机的塔下楼，穿过冰骑士房间。咒蚀大树为可选 Boss，击败后可取得炼成炉。",),
     ("可从朝圣者群中找到尤艾尔，也可在牢笼附近救出柯弭库斯。",),
     (("road", False),)),
    ("road", "活祭品之路", 0, 3, 2, "结晶老者与两条岔路", ("Crystal Sage",),
     ("击败结晶老者后可去幽邃教堂，从磔罚森林另一侧可以进入法兰要塞。",),
     ("可在路旁要塞遇到安里，在遗迹楼上找到欧贝克。",), (("cathedral", False), ("farron", False))),
    ("cathedral", "幽邃教堂", 0, 4, 1, "取得小人偶", ("Deacons of the Deep",),
     ("击败幽邃主教群取得小人偶，进入伊鲁席尔时会用到。",),
     ("净身小教会附近有盖尔，可从这里进入艾雷德尔的绘画世界。",),
     (("farron", False), ("ariandel", True))),
    ("farron", "法兰要塞", 0, 4, 3, "熄灭三团火焰", ("Abyss Watchers",),
     ("在沼泽熄灭三团火焰，穿过石门击败深渊监视者。",), (), (("catacombs", False),)),
    ("catacombs", "卡萨斯地下墓地", 1, 0, 2, "通过霸王沃尼尔", ("High Lord Wolnir",),
     ("击败霸王沃尼尔后通往冷冽谷。将吊桥砍断后可以向下进入熏烟湖。",),
     ("如果在追踪安里，可在地下墓地的两处通道寻找。",), (("lake", True), ("irithyll", False))),
    ("lake", "熏烟湖", 1, 1, 1, "可选区域", ("Old Demon King",),
     ("经过恶魔遗迹探索熏烟湖，可挑战老恶魔王。",), (), ()),
    ("irithyll", "冷冽谷的伊鲁席尔", 1, 1, 3, "持小人偶穿过结界", ("Pontiff Sulyvahn",),
     ("进入结界后可沿主路前往教宗，也可从离街废屋通向伊鲁席尔地下监牢。",),
     ("可留意洋葱骑士、安里和希里丝相关的路线分岔。",), (("anor", False), ("dungeon", False))),
    ("anor", "亚诺尔隆德", 1, 2, 2, "取得艾尔德利奇的薪柴", ("Aldrich, Devourer of Gods",),
     ("击败教宗后通过巨人广场和旋转塔，前往亚诺尔隆德。",), (), (("dancer", False),)),
    ("dungeon", "地下监牢与罪业之都", 1, 2, 4, "取得尤姆的薪柴", ("Yhorm the Giant",),
     ("穿过伊鲁席尔地下监牢到罪业之都，挑战巨人尤姆。王座附近有风暴管束者。",),
     ("地下监牢关联卡露拉和洋葱骑士的救援。",), (("dancer", False), ("peak", True))),
    ("dancer", "冷冽谷的舞娘", 1, 3, 2, "开启洛斯里克城", ("Dancer of the Boreal Valley",),
     ("通常在三位薪王击败后回到高墙。击败舞娘后，把誓约水盆放在雕像前放下梯子。",), (),
     (("castle", False), ("garden", True))),
    ("castle", "洛斯里克城与大书库", 1, 4, 2, "取得洛斯里克王子的薪柴",
     ("Dragonslayer Armour", "Lothric, Younger Prince"),
     ("击败猎龙铠甲后前往大书库。前三位薪王倒下后，可在大书库门前取得钥匙。",), (), (("kiln", False),)),
    ("garden", "妖王庭院与无主墓地", 1, 4, 3, "可选区域", ("Oceiros, the Consumed King", "Champion Gundyr"),
     ("击败妖王欧斯罗艾斯，探索房间可取得古龙之道。推开深处的幻影墙可到无主墓地。",), (), (("peak", True),)),
    ("peak", "古龙顶端", 1, 5, 4, "用古龙之道进入", ("Ancient Wyvern", "Nameless King"),
     ("在伊鲁席尔地下监牢的龙人坐像旁使用古龙之道。击败古老飞龙后，前往大钟楼挑战无名王者。",), (), ()),
    ("kiln", "初始火炉", 1, 5, 2, "挑战薪王们的化身", ("Soul of Cinder",),
     ("把四份薪柴放回传火祭祀场的王座，再与防火女交谈并前往初始火炉。",), (), (("heap", True),)),
    ("ariandel", "艾雷德尔的绘画世界", 2, 0, 1, "从幽邃教堂进入", ("Sister Friede", "Champion's Gravetender"),
     ("探索绘画世界并挑战芙莉德修女，也可在画中世界底部挑战王者守墓人。",), (), (("heap", True),)),
    ("heap", "聚集地", 2, 1, 2, "环印城的入口", ("Demon Prince",),
     ("可从初始火炉附近或击败芙莉德后的篝火进入聚集地。击败恶魔王子后拾取小使者旗。",), (), (("ring", False),)),
    ("ring", "环印城", 2, 2, 2, "深入环印城", ("Halflight, Spear of the Church", "Darkeater Midir", "Slave Knight Gael"),
     ("沿环印城主路挑战教堂之枪，随后可找到奴隶骑士盖尔。米狄尔有独立的可选战斗。",), (), ()),
)

_MAIN = ("cemetery", "wall", "cathedral", "farron", "catacombs", "irithyll", "anor", "dungeon", "dancer", "castle", "kiln")
_OPTIONAL = {"lake", "garden", "peak", "ariandel", "heap", "ring"}

REGION_ROUTE = {
    "phases": ["开局与两条岔路", "薪王与传火", "DLC"],
    "npc_aliases": {"葛雷瑞特": "不死聚落的葛雷瑞特", "尤艾尔": "隆道尔的尤艾尔", "柯弭库斯": "大沼的柯弭库斯",
                    "安里": "亚斯特拉的安里", "欧贝克": "彼海姆的欧贝克", "洋葱骑士": "卡塔利纳的杰克巴尔多",
                    "希里丝": "薄暮之国的希里丝"},
    "nodes": [{"id": key, "name": name, "phase": phase, "row": row, "column": column,
               "summary": summary, "tasks": tasks, "npcs": npcs, "next": links, "optional": key in _OPTIONAL}
              for key, name, phase, row, column, summary, _, tasks, npcs, links in _STOPS],
}


def route_progress(bosses):
    by_id = {boss["id"]: boss for boss in bosses}
    confirmed = {}
    for key, _, _, _, _, _, ids, _, _, _ in _STOPS:
        defeats = [f"已击败{by_id[boss_id]['name']}" for boss_id in ids
                   if boss_id in by_id and by_id[boss_id]["unlocked"] is True]
        if defeats:
            confirmed[key] = defeats
    requirements = {key: ids for key, _, _, _, _, _, ids, _, _, _ in _STOPS}

    def incomplete(key):
        return any(by_id.get(boss_id, {}).get("unlocked") is False for boss_id in requirements[key])

    suggested = next((key for key in _MAIN if incomplete(key)), None)
    return {"region_route_progress": confirmed, "region_route_next": suggested}
