"""Read native Steam Dark Souls Remastered characters and their world flags."""

import hashlib
import json
import re
import struct
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .character_progress import read_covenants, read_gestures
from .collections import collection_progress, inventory_sections, spell_collection
from .loadout import read_loadout
from .world_progress import read_world_progress
from .quest_routes import quest_routes
from .quests import quest_progress
from .region_route import BLIGHTTOWN_BELL_RUNG, PARISH_BELL_RUNG, recommended_region, region_progress

# Character offsets and the area-specific flag words:
# https://github.com/darthdemono/sl2-analyzer/blob/main/sl2/ds1.py
# Boss flag IDs (including common flags 2–16):
# https://github.com/tathxo/DSAP/blob/main/source/DSAP/Resources/BossFlags.json
_KEY = bytes.fromhex("0123456789ABCDEFFEDCBA9876543210")
_ANCHOR = bytes.fromhex("00FFFFFFFF000000000000000000000000FFFFFFFF")
_CLASSES = ("战士", "骑士", "流浪者", "盗贼", "山贼", "猎人", "魔法师", "咒术师", "圣职", "一无所有者")
_STATS = {"体力": -375, "记忆力": -367, "持久力": -359, "力量": -351, "敏捷": -343,
          "抗性": -303, "智力": -335, "信仰": -327}
_DEATH_RECORD = re.compile(rb"\xff{4}.{4}\x00\x08\x00\x00", re.DOTALL)
_FLAG_TABLE_SIZE = 0x16D00
_WORLD_FLAG_SPAN = 24332
# The clear count is a u32 before the variable-position flag table.
# https://github.com/Hapfel1/er-save-manager/blob/main/src/er_save_manager/games/DSR/save.py
_CYCLE_BEFORE_FLAGS = 0xC13
_CYCLE_PREFIX = b"\xff" * 12 + b"\0" * 4
_FLAG_GROUP_OFFSETS = {0: 0, 1: 0x500, 5: 0x5F00, 6: 0xB900, 7: 0x11300}
_FLAG_AREAS = (0, 100, 101, 102, 110, 120, 121, 130, 131, 132, 140, 141, 150, 151, 160, 170, 180, 181)
_EXPLORATION_AREAS = json.loads(Path(__file__).with_name("exploration.json").read_text(encoding="utf-8"))["areas"]


def _common(bit):
    return 0, 0x80000000 >> bit


_BOSSES = {
    "北方不死院": (
        ("不死院恶魔", *_common(16)),
        ("离群恶魔", 23152, 0x08000000),
    ),
    "城外不死镇（上层）": (("牛头恶魔", 3952, 0x04000000),),
    "不死教区": (("钟之石像鬼", *_common(3)),),
    "城外不死镇（下层）": (("羊头恶魔", 3952, 0x02000000),),
    "底层": (("贪食魔龙", *_common(2)),),
    "黑森林庭院": (
        ("月光蝶", 7792, 0x08000000),
        ("巨狼希夫", *_common(5)),
    ),
    "病村 · 克拉格的住处": (("混沌魔女克拉格", *_common(9)),),
    "塞恩古城": (("钢铁巨偶", *_common(11)),),
    "亚诺尔隆德": (
        ("猎龙者翁斯坦与刽子手斯摩", *_common(12)),
        ("暗影太阳葛温德林", 18032, 0x08000000),
    ),
    "艾雷米雅斯的绘画世界": (("半龙普莉希拉", *_common(4)),),
    "小隆德遗迹 · 深渊": (("小隆德四王", *_common(13)),),
    "地下墓地": (("三人羽织", *_common(6)),),
    "巨人墓地": (("墓王尼特", *_common(7)),),
    "结晶洞穴": (("白龙希斯", *_common(14)),),
    "恶魔遗迹": (
        ("持续溃烂的生物", 15472, 0x08000000),
        ("恶魔火焰司祭", 15408, 0x00000020),
        ("百足恶魔", 15472, 0x04000000),
    ),
    "废都伊扎里斯": (("混沌的温床", *_common(10)),),
    "最初的火炉": (("乌薪王葛温", *_common(15)),),
    "灵庙庭院（DLC）": (("圣兽", 8960, 0x80000000),),
    "皇家御苑（DLC）": (
        ("骑士阿尔特留斯", 8960, 0x40000000),
        ("黑龙喀拉弥特", 8960, 0x08000000),
    ),
    "深渊洞穴（DLC）": (("深渊之主马努斯", 8960, 0x20000000),),
}


# Steam achievements whose listed unlock condition is defeating the boss.
# https://steamcommunity.com/achievements/570940
_ACHIEVEMENT_BOSSES = frozenset({
    "暗影太阳葛温德林", "半龙普莉希拉", "小隆德四王",
    "墓王尼特", "白龙希斯", "混沌的温床",
})


def _u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def _flag(flags, offset, mask):
    return bool(_u32(flags, offset) & mask)


def _world_flags(data, start):
    flags = memoryview(data)[start:start + _FLAG_TABLE_SIZE]
    if len(flags) != _FLAG_TABLE_SIZE or sum(byte.bit_count() for byte in flags[:_WORLD_FLAG_SPAN]) * 20 > _WORLD_FLAG_SPAN * 8:
        return None
    return flags


def _bosses(flags):
    return [
        {"name": name, "group": group, "unlocked": _flag(flags, offset, mask),
         "achievement": name in _ACHIEVEMENT_BOSSES}
        for group, bosses in _BOSSES.items() for name, offset, mask in bosses
    ]


def _event_flag(flags, flag_id):
    # Flag ID layout from DSAP, as documented in Ds1ItemTracker's GameFlagService.
    group, remainder = divmod(flag_id, 10_000_000)
    area, remainder = divmod(remainder, 10_000)
    section, bit = divmod(remainder, 1000)
    offset = _FLAG_GROUP_OFFSETS[group] + _FLAG_AREAS.index(area) * 1280 + section * 128 + bit // 32 * 4
    return _flag(flags, offset, 0x80000000 >> (bit % 32))


# Exploration records use pickup flags instead of item IDs. Only the
# exclusive rewards are listed, including the pendant found in the Archives.
_DLC_PICKUP_FLAGS = {
    51210040, 51210050, 51210060, 51210070, 51210080,
    51210250, 51210270, 51210280, 51210340, 51210350,
    51210520, 51210540, 51211000, 51700930,
}


def _exploration(flags):
    areas = []
    for area in _EXPLORATION_AREAS:
        items = []
        for name, flag_id, *achievement in area["items"]:
            item = {"name": name, "owned": _event_flag(flags, flag_id)}
            if flag_id in _DLC_PICKUP_FLAGS:
                item["dlc"] = True
            if achievement:
                item["achievement"] = achievement[0]
            items.append(item)
        areas.append({"name": area["name"], "value": sum(item["owned"] for item in items),
                      "target": len(items), "items": items})
    return areas


def _character(data, index, *, boss_only=False):
    anchor = data.find(_ANCHOR, 419, 4096)
    while anchor != -1:
        level = struct.unpack_from("<H", data, anchor - 295)[0]
        stats = {label: data[anchor + offset] for label, offset in _STATS.items()}
        name = data[anchor - 271:anchor - 245].decode("utf-16-le", "replace").split("\0", 1)[0]
        if name.strip() and 1 <= level <= 838 and all(1 <= value <= 99 for value in stats.values()):
            break
        anchor = data.find(_ANCHOR, anchor + 1, 4096)
    if anchor == -1:
        return None
    sex = {0: "女", 1: "男"}.get(data[anchor - 237])
    job = data[anchor - 233]
    seconds = _u32(data, 8) // 1000
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    facts = {"角色": name, "等级": level}
    records = list(_DEATH_RECORD.finditer(data, 0x1E004, 0x23000))
    flags = None
    if len(records) == 1:
        record = records[0]
        facts["死亡次数"] = _u32(data, record.start() - 4)
        # One byte separates the death record from the event flag table.
        flags_start = record.end() + 1
        flags = _world_flags(data, flags_start)
        if flags is not None:
            cycle = flags_start - _CYCLE_BEFORE_FLAGS
            clears, ending = struct.unpack_from("<II", data, cycle)
            endings = ("未记录", "传火", "黑暗之王")
            if clears != 0xFFFFFFFF and (ending < len(endings) or data[cycle - 16:cycle] == _CYCLE_PREFIX):
                facts["当前周目"] = clears + 1
                if clears and ending < len(endings):
                    facts["上一周目结局"] = endings[ending]
    slot = {"index": index, "label": f"存档槽 {index + 1} · {name}", "seconds": seconds, "facts": facts,
            "boss_progress": _bosses(flags) if flags is not None else None}
    if boss_only:
        return slot
    facts.update({"持有灵魂": _u32(data, anchor - 291), "人性": data[anchor - 307],
                  "生命": _u32(data, anchor - 419), "精力": _u32(data, anchor - 391)})
    if job < len(_CLASSES):
        facts["职业"] = _CLASSES[job]
    if sex:
        facts["性别"] = sex
    is_event_set = (lambda flag_id: _event_flag(flags, flag_id)) if flags is not None else None
    if is_event_set is not None:
        facts["觉醒之钟"] = f"{sum(map(is_event_set, (PARISH_BELL_RUNG, BLIGHTTOWN_BELL_RUNG)))}/2"
        facts["王器"] = "已取得" if _flag(flags, 24328, 0x20) else "未取得"
    facts.update(stats)
    covenants = read_covenants(data)
    gestures = read_gestures(data)
    inventory = inventory_sections(data)
    return {**slot, "play_time": f"{hours}:{minutes:02d}:{secs:02d}",
            "loadout": read_loadout(data), "covenants": covenants, "gestures": gestures,
            "spell_collection": spell_collection(inventory),
            "region_route_next": recommended_region(is_event_set),
            "region_route_progress": region_progress(is_event_set),
            "world_progress": read_world_progress(data, is_event_set),
            "exploration_collections": _exploration(flags) if flags is not None else None,
            "npc_quests": quest_progress(is_event_set, gestures=gestures, covenants=covenants),
            "npc_quest_routes": quest_routes(is_event_set),
            "achievement_collections": collection_progress(data), "inventory": inventory}


def read_save(raw: bytes, *, boss_only=False) -> list[dict]:
    if len(raw) < 0x2C0 or raw[:4] != b"BND4" or _u32(raw, 12) != 11:
        raise ValueError("无法识别《黑暗之魂：重制版》的 Steam 存档。")
    slots = []
    previous_end = 0x2C0
    for index in range(11):
        header = 0x40 + 0x20 * index
        size, start = struct.unpack_from("<QI", raw, header + 8)
        end = start + size
        if size != 0x60030 or start < previous_end or end > len(raw):
            raise ValueError("《黑暗之魂：重制版》存档区块不完整。")
        previous_end = end
        block = raw[start:end]
        if hashlib.md5(block[16:], usedforsecurity=False).digest() != block[:16]:
            raise ValueError("《黑暗之魂：重制版》存档校验失败。")
        if index == 10:
            continue
        decryptor = Cipher(algorithms.AES(_KEY), modes.CBC(block[16:32])).decryptor()
        payload = decryptor.update(block[32:]) + decryptor.finalize()
        if _u32(payload, 0) != 0x60000:
            raise ValueError("这份存档使用了无法识别的角色区块格式。")
        if character := _character(payload[4:4 + 0x60000], index, boss_only=boss_only):
            slots.append(character)
    if not slots:
        raise ValueError("该备份没有可读取的角色。")
    return slots
