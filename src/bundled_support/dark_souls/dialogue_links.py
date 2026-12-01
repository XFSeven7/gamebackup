"""Links to dialogue references for the saved NPC stage."""

from urllib.parse import quote, urlencode

# Page identifiers and line counts from the archive's Dark Souls 1 index.
# https://leminerva.github.io/Dark-Souls-Documents/dialogue1.html
ARCHIVE_ROOT = "https://leminerva.github.io/Dark-Souls-Documents"
_PAGES = {
    "亚斯特拉的上级骑士奥斯卡": ("oscar", 92),
    "灰心的战士": ("crestfallen", 185),
    "系火女安娜塔西亚": ("anastacia", 28),
    "索尔隆德的佩特鲁斯": ("petrus", 166),
    "彼海姆的李凯尔特": ("rickert", 101),
    "城外不死镇的商人（男）": ("undeadman", 97),
    "索拉尔": ("solaire", 143),
    "卡利姆的罗特雷克": ("lautrec", 119),
    "铁匠安德烈": ("andre", 142),
    "洋葱骑士杰克麦雅": ("siegmeyer", 251),
    "卡利姆的欧兹华德": ("oswald", 73),
    "鸟巢女孩（交换乌鸦）": ("nest", 17),
    "乌拉席露的幽暗": ("dusk", 95),
    "白猫雅薇娜": ("alvina", 70),
    "东国的芝": ("shiva", 102),
    "彼海姆的格里格斯": ("griggs", 185),
    "城外不死镇的商人（女）": ("undeadwoman", 102),
    "帕奇": ("patches", 229),
    "铁匠巴摩斯": ("vamos", 79),
    "索尔隆德的圣女蕾亚": ("reah", 83),
    "索尔隆德的文斯": ("vince", 38),
    "索尔隆德的尼可": ("nico", 16),
    "大沼咒术师劳伦迪斯": ("laurentius", 153),
    "杰纳的德纳尔": ("domhnall", 72),
    "克拉娜": ("quelana", 102),
    "背蛋者恩吉": ("eingyi", 101),
    "混沌的女儿": ("palespider", 64),
    "寻找王者的芙拉姆特": ("frampt", 112),
    "大帽子罗根": ("logan", 119),
    "灰心的商人": ("fortressknight", 77),
    "暗月女骑士": ("darkmoon", 77),
    "黯影太阳葛温德林": ("gwyndolin", 49),
    "巨人铁匠": ("giantsmith", 63),
    "阳光公主葛维艾薇雅": ("gwynevere", 44),
    "半龙普莉希拉": ("priscilla", 20),
    "疗伤圣手英果德": ("ingward", 131),
    "卡塔利纳的吉克琳德": ("sieglinde", 57),
    "灵庙看守者伊丽莎白": ("elizabeth", 95),
    "伟哉切斯特": ("chester", 101),
    "王的先锋基亚蓝": ("ciaran", 53),
    "鹰眼戈夫": ("gough", 147),
    "平抚黑暗的卡斯": ("kaathe", 155),
}

# Match archive section headings, without embedding the dialogue itself.
_STAGE_HEADINGS = {
    1002: "到达伊札里斯后，未击杀红眼太阳虫，靠近太阳虫寄生的索拉尔时",
    1003: "前往伊札里斯前，击杀红眼太阳虫，返回通道攀谈",
    1007: "到达城外不死教区太阳祭坛后攀谈",
    1008: "到达亚诺尔隆德后，第1次攀谈",
    1009: "到达恶魔遗迹后，击杀百足恶魔后攀谈",
    1012: "前往伊札里斯前，击杀红眼太阳虫，返回通道攀谈",
    1090: "在塞恩古城关押罗根的牢笼处攀谈",
    1092: "返回传火祭祀场后，智力未达到15时，第1次攀谈",
    1093: "在公爵的书库塔关押罗根的大牢处攀谈",
    1095: "到达书库小房间后，第1次攀谈",
    1110: "靠近不死镇下层关押古利古斯的民宅时",
    1111: "用民宅钥匙开门后，第1次攀谈",
    1112: "返回传火祭祀场后，智力未达到10时攀谈",
    1113: "返回传火祭祀场后，智力未达到10时攀谈",
    1123: "召唤后攀谈",
    1142: "将防火女的灵魂换给安娜塔西亚后攀谈",
    1145: "装满王器后，互动列表-选择「交谈」",
    1173: "到达巨人墓地后攀谈",
    1174: "击杀游魂化的文斯和尼可后攀谈",
    1175: "到达城外不死教区后，第1次攀谈",
    1251: "打破木桶后，第1次攀谈",
    1252: "返回传火祭祀场后，第1次攀谈",
    1291: "强化到咒术之火+10以上",
    1312: "开启小隆德水门后，互动列表-第1次选择「交谈」",
    1313: "返回传火祭祀场后，第1次攀谈",
    1431: "返回传火祭祀场后，第1次攀谈",
    1491: "进入塞恩古城后，第1次攀谈",
    1492: "进入塞恩古城后，第1次攀谈",
    1493: "到达亚诺尔隆德后，第1次攀谈",
    1497: "返回传火祭祀场后，第1次攀谈",
    1501: "到达病村后，第1次攀谈",
    1503: "到达伊札里斯后，第1次攀谈",
    1504: "跳下边缘开始战斗时",
    1507: "击杀下方4个混沌吞噬者后，杰克麦雅剩余血量在50%或更高时攀谈",
    1542: "击杀封住吉克琳德的琥珀结晶巨偶后，第1次攀谈",
    1543: "返回传火祭祀场后，第1次攀谈",
    1545: "在伊札里斯帮助杰克麦雅使其存活，返回传火祭祀场后，第1次攀谈",
    1546: "到达灰烬湖后，第1次攀谈",
    1549: "到达灰烬湖后，第1次攀谈",
    1570: "在城外不死教区关押罗特雷克的牢房处，第1次攀谈",
    1571: "用未知钥匙打开牢房后，第1次攀谈",
    1572: "在城外不死教区救出罗特雷克，返回传火祭祀场后，第1次攀谈",
    1577: "未在城外不死教区救出罗特雷克，返回传火祭祀场后，第1次攀谈",
    1578: "用漆黑眼眸宝珠入侵，靠近罗特雷克时",
    1600: "到达病村后，第1次攀谈",
    1621: "在机关桥翻转前攀谈",
    1623: "到达巨人墓地后攀谈",
    1624: "在巨人墓地被踢下后",
    1641: "在芙拉姆特睡觉时靠近",
    1642: "敲响第2座苏醒之钟后，第1次攀谈",
    1643: "持有王器时攀谈",
    1644: "放置王器后攀谈",
    1671: "获得王器前，击杀小隆德四王后，第1次攀谈",
    1672: "持有王器时，击杀小隆德四王后攀谈",
    1673: "放置王器后攀谈",
    11210539: "戈夫击落喀拉弥特后攀谈",
    11210900: "在乌拉席露市镇击杀暗灵切斯特后攀谈",
    1861: "持有亚尔特留斯的灵魂时攀谈",
}


def dialogue_url(name, stage=None, *, heading=None):
    page = _PAGES.get(name)
    if page is None:
        return None
    kind, lines = page
    # The archive decodes titles through JavaScript's legacy Unicode escapes.
    title = "".join(f"\\u{ord(char):04x}" for char in name)
    query = urlencode({"rmk": 2, "game": 1, "type": kind, "lines": lines, "title": title})
    section = heading or _STAGE_HEADINGS.get(stage)
    fragment = f"#:~:text={quote(section, safe='')}" if section else ""
    return f"{ARCHIVE_ROOT}/dialogue.html?{query}{fragment}"


def portrait_url(name):
    page = _PAGES.get(name)
    return f"{ARCHIVE_ROOT}/icons/dialogue1/{page[0]}.webp" if page else None


def archive_characters():
    return frozenset(kind for kind, _ in _PAGES.values())
