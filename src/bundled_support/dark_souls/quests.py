"""NPC stages identifiable from the current Dark Souls Remastered journey."""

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
)


def quest_progress(is_set):
    result = []
    for name, stages in _QUESTS:
        status, location = next(
            ((status, location) for status, location, flags in stages
             if all(is_set(flag) for flag in flags)),
            (None, None),
        )
        result.append({"name": name, "status": status, "location": location})
    return result
