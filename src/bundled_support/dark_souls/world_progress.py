"""Read visited subzones and bonfire progress from a decrypted DSR character."""

import struct


# Character.ts in Piroshkiv/DSRSave documents the table after the gesture
# terminator. The repo's Steam slot payload has the table 0x14 bytes earlier.
_AREA_COUNTS = (0x1E4D4, 0x1E4E8)
_AREA_NAMES = {
    100: "底层",
    101: "城外不死镇、不死教区",
    102: "传火祭祀场",
    110: "艾雷米雅斯的绘画世界",
    120: "黑森林庭院、黑森林盆地",
    121: "乌拉席露（DLC）",
    130: "地下墓地",
    131: "巨人墓地",
    132: "大树洞、灰烬湖",
    140: "病村、克拉格的住处",
    141: "恶魔遗迹、废都伊扎里斯",
    150: "塞恩古城",
    151: "亚诺尔隆德",
    160: "小隆德遗迹、飞龙之谷",
    170: "公爵书库、结晶洞穴",
    180: "最初的火炉",
    181: "北方不死院",
}

# The subzone IDs are also used by the multiplayer spawn regions.
_SUBZONE_NAMES = {
    100000: "底层 · 入口",
    100001: "底层 · 篝火通道",
    100010: "底层 · 巨鼠与传道者通道",
    100011: "底层 · 通往病村的下层",
    101000: "城外不死镇（上层） · 入口",
    101010: "城外不死镇（上层） · 篝火附近",
    101011: "城外不死镇（上层） · 牛头恶魔前",
    101100: "城外不死镇（下层） · 入口",
    101101: "城外不死镇（下层） · 羊头恶魔前",
    101200: "不死教区 · 飞龙桥",
    101210: "不死教区 · 教堂",
    120000: "黑森林庭院 · 入口",
    120001: "黑森林盆地",
    121000: "灵庙庭院",
    121200: "乌拉席露市镇 · 入口",
    121210: "深渊洞穴",
    170011: "结晶洞穴",
}

# Factual entity/flag IDs from the vanilla DSR warp table documented by
# Soulstruct and the rest-point entity list documented by Hapfel1/er-save-manager.
# The descriptions below use the game's Chinese area names.
_BONFIRES = (
    (1811960, "北方不死院", "院内庭院", None),
    (1811961, "北方不死院", "恶魔大门外", None),
    (1021960, "传火祭祀场", "传火祭祀场", 200),
    (1011962, "城外不死镇（上层）", "不死镇篝火", None),
    (1011961, "不死教区", "太阳祭坛", 205),
    (1011964, "不死教区", "铁匠安德烈附近", 215),
    (1201961, "黑森林庭院", "幻影墙后", None),
    (1601961, "黑森林盆地", "飞龙之谷升降梯前", None),
    (1001960, "底层", "底层篝火", 214),
    (1401962, "病村", "上层石桥", None),
    (1401961, "病村", "沼泽水道", None),
    (1401960, "克拉格的住处", "混沌的女儿", 202),
    (1321962, "大树洞", "大树洞入口", None),
    (1321961, "灰烬湖", "灰烬湖入口", None),
    (1321960, "灰烬湖", "古龙", 201),
    (1501961, "塞恩古城", "屋顶平台", None),
    (1511960, "亚诺尔隆德", "亚诺尔隆德入口", 203),
    (1511961, "亚诺尔隆德", "王城内部", None),
    (1511950, "亚诺尔隆德", "公主的房间", 207),
    (1511962, "亚诺尔隆德", "暗月灵庙", 208),
    (1101960, "艾雷米雅斯的绘画世界", "绘画世界入口", 216),
    (1301960, "地下墓地", "地下墓地入口", None),
    (1301961, "地下墓地", "幻影墙后", None),
    (1301962, "地下墓地", "铁匠巴摩斯附近", 220),
    (1311960, "巨人墓地", "帕奇附近", None),
    (1311961, "巨人墓地", "巨人墓地深处", 217),
    (1311950, "巨人墓地", "墓王祭坛", 206),
    (1601950, "小隆德遗迹", "深渊", 204),
    (1701962, "公爵书库", "入口升降梯前", None),
    (1701961, "公爵书库", "监牢", None),
    (1701960, "公爵书库", "书库露台", 218),
    (1701950, "结晶洞穴", "结晶洞穴深处", 219),
    (1411961, "恶魔遗迹", "恶魔遗迹入口", None),
    (1411962, "恶魔遗迹", "火焰司祭前", None),
    (1411963, "恶魔遗迹", "百足恶魔前", None),
    (1411960, "废都伊扎里斯", "百足恶魔后", None),
    (1411964, "废都伊扎里斯", "熔岩中的隐藏篝火", None),
    (1411950, "废都伊扎里斯", "混沌的温床", None),
    (1211963, "灵庙庭院", "灵庙庭院入口", 209),
    (1211961, "乌拉席露灵庙", "乌拉席露灵庙", 210),
    (1211962, "乌拉席露市镇", "市镇入口", 211),
    (1211964, "乌拉席露市镇", "市镇监牢", 213),
    (1211950, "深渊洞穴", "马努斯战场", 212),
    (1801960, "最初的火炉", "传火祭坛", None),
)

# Regular warping needs the Lordvessel and permission at the current location.
_WARP_AVAILABLE = 706
_OBTAINED_LORDVESSEL = 710


def _read_areas(data):
    for offset in _AREA_COUNTS:
        if len(data) < offset + 12 or data[offset - 4:offset] != b"\xfe\xff\xff\xff":
            continue
        count = struct.unpack_from("<I", data, offset)[0]
        start = offset + 8
        end = start + count * 4
        if count > 2000 or end + 4 > len(data):
            continue
        if data[end:end + 4] not in (b"\0" * 4, b"\xff" * 4):
            continue
        codes = [code for (code,) in struct.iter_unpack("<I", data[start:end])]
        if not all(100_000 <= code < 200_000 for code in codes):
            continue
        areas = []
        for code in dict.fromkeys(codes):
            area = _AREA_NAMES.get(code // 1000, "未知区域")
            areas.append({"id": code, "name": _SUBZONE_NAMES.get(code, f"{area} · {code}")})
        return areas
    return None


def _bonfire_value(data, entity):
    # Each map object record starts with type 11, entity ID and kindling value
    # (three LE u32s). Records are 20 bytes and need not be in a single run.
    key = struct.pack("<II", 11, entity)
    offset = data.find(key)
    if offset < 0 or offset + 20 > len(data) or data.find(key, offset + 1) >= 0:
        return None
    value = struct.unpack_from("<I", data, offset + 8)[0]
    return value if value in (0, 10, 20, 30, 40) else None


def read_world_progress(data, is_set):
    """Return area visits, bonfire states and the regular warp menu's availability.

    A lit record or a set destination flag confirms discovery. A decoded unlit
    record confirms the opposite, while a missing record alone leaves it unknown.
    Kindling counts upgrades past the base fire (0 through 3). Destination flags
    are independent of the regular warp menu being available at this location.
    """
    bonfires = []
    has_bonfire_data = False
    for entity, area, name, warp_flag in _BONFIRES:
        value = _bonfire_value(data, entity)
        warp_unlocked = is_set(warp_flag) if is_set is not None and warp_flag is not None else None
        discovered = True if warp_unlocked else (value > 0 if value is not None else None)
        kindling = max(0, value // 10 - 1) if value is not None else None
        has_bonfire_data |= value is not None or warp_unlocked is not None
        bonfires.append({"name": name, "area": area, "discovered": discovered,
                         "warp_unlocked": warp_unlocked, "kindling": kindling})
    return {
        "areas": _read_areas(data),
        "bonfires": bonfires if has_bonfire_data else None,
        "warp_available": is_set(_OBTAINED_LORDVESSEL) and is_set(_WARP_AVAILABLE) if is_set is not None else None,
    }
