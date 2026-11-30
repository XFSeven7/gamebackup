"""Dark Souls Remastered NPC roster and supported save-state checks."""

# Verified stages in DSRSave's npc_state_machine.json and game-script evidence
# in its quest-siegmeyer-sieglinde.md and quest-griggs-logan-rickert.md.
# https://github.com/Piroshkiv/DSRSave/tree/master/ds1-save-editor
_QUESTS = (
    ("索拉尔", (
        ("已死亡", None, (1005,)),
        ("已在亚诺尔隆德现身", "亚诺尔隆德", (
            1000, 1001, 1008, 71010050, 71010051, 71010052, 71010053, 71010056,
            71010057, 71010058, 71010070, 71010071, 71010073, 11010590,
            11010591, 50000000, 71510031, 11510594,
        )),
        ("已在不死镇现身", "城外不死镇", (1000, 71010050)),
    )),
    ("洋葱骑士杰克麦雅", (
        ("支线已结束", None, (1513,)),
        ("已变成活尸", None, (1512,)),
    )),
    ("系火女安娜塔西亚", (
        ("已复活", "传火祭祀场", (1142, 11020100, 11020101, 11020609)),
        ("已死亡", "传火祭祀场", (1146, 11020100)),
        ("存活", "传火祭祀场", (1140,)),
    )),
    ("彼海姆的格里格斯", (
        ("已获救，成为商人", "传火祭祀场", (1112,)),
        ("被关押", "城外不死镇（下层）", (1111,)),
    )),
    ("大帽子罗根", (
        ("已死亡", None, (1097,)),
        ("已变成活尸", "公爵书库", (1099,)),
        ("被关押", "塞恩古城", (1090,)),
    )),
    ("克拉娜", (
        ("已出现", "病村", (1291, 71400061)),
        ("尚未出现", None, (1290,)),
    )),
    ("帕奇", (
        ("已成为商人", "传火祭祀场", (1626,)),
        ("已把玩家推下坑", "巨人墓地", (1624,)),
        ("已到达巨人墓地", "巨人墓地", (1623,)),
        ("出现在地下墓地", "地下墓地", (1621,)),
    )),
    ("乌拉席露的幽暗", (
        ("出现在深渊洞穴", "深渊洞穴", (1128, 11200800)),
        ("已召唤交谈", "黑森林庭院（夹缝森林）", (1123, 11200800)),
        ("已获救", "黑森林庭院（夹缝森林）", (1121, 11200800)),
        ("被困在结晶魔像中", "黑森林庭院（夹缝森林）", (1120,)),
    )),
    ("背蛋者恩吉", (
        ("已同意成为仆人，可以交谈", "克拉格的住处", (1280, 11400593)),
    )),
    ("东国的芝", (
        ("已在病村现身", "病村", (1600, 1601, 11400582)),
    )),
)

# Interactable characters, notable hostile NPCs, summons and scripted invaders.
# Names cross-checked against the Chinese game text and the NPC index:
# https://leminerva.github.io/Dark-Souls-Documents/npc.html
# https://darksouls.wikidot.com/npcs
_ROSTER_ONLY = (
    "亚斯特拉的上级骑士奥斯卡",
    "灰心的战士",
    "索尔隆德的佩特鲁斯",
    "索尔隆德的圣女蕾亚",
    "索尔隆德的文斯",
    "索尔隆德的尼可",
    "卡塔利纳的吉克琳德",
    "卡利姆的罗特雷克",
    "大沼咒术师劳伦迪斯",
    "杰纳的德纳尔",
    "疗伤圣手英果德",
    "寻找王者的芙拉姆特",
    "平抚黑暗的卡斯",
    "传火祭祀场的巨鸦",
    "鸟巢女孩（交换乌鸦）",
    "铁匠安德烈",
    "彼海姆的李凯尔特",
    "巨人铁匠",
    "铁匠巴摩斯",
    "城外不死镇的商人（男）",
    "城外不死镇的商人（女）",
    "灰心的商人",
    "卡利姆的欧兹华德",
    "白猫雅薇娜",
    "芝的护卫",
    "混沌的女儿",
    "石身古龙",
    "墓王尼特",
    "阳光公主葛维艾薇雅",
    "黯影太阳葛温德林",
    "暗月女骑士",
    "半龙普莉希拉",
    "巨狼希夫",
    "哈维尔战士",
    "不死人王子里卡尔",
    "结晶骑士",
    "罗特雷克的助手（封印者）",
    "罗特雷克的助手（战士）",
    "黑铁的塔尔卡斯",
    "异端魔女比阿特丽斯",
    "圣骑士里罗伊",
    "吃人的米鲁德雷特",
    "刺针骑士寇克",
    "黄王杰雷麦亚",
    # Artorias of the Abyss
    "灵庙看守者伊丽莎白",
    "伟哉切斯特",
    "鹰眼戈夫",
    "王的先锋基亚蓝",
)


def quest_progress(is_set):
    result = []
    for name, stages in _QUESTS:
        status, location = next(
            ((status, location) for status, location, flags in stages
             if is_set is not None and all(is_set(flag) for flag in flags)),
            (None, None),
        )
        result.append({"name": name, "status": status, "location": location, "supported": True})
    result.extend({"name": name, "status": None, "location": None, "supported": False} for name in _ROSTER_ONLY)
    return result
