"""Read Steam Dark Souls III saves without changing the archive."""

import hashlib
import struct

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# The slot and flag layout adapts Save File Analyzer and Ahmed's DS3 editor.
# The source revisions and licenses are recorded in NOTICE.txt.
_KEY = bytes.fromhex("FD464D695E69A39A10E319A7ACE8B7FA")
_ROSTER = 4244
_FLAG_SIZE = 0x33E5E + 0x12
_STATS = {
    "生命力": 0x34, "集中力": 0x38, "持久力": 0x3C, "体力": 0x5C,
    "力量": 0x40, "敏捷": 0x44, "智力": 0x48, "信仰": 0x4C, "幸运": 0x50,
}
_EQUIPMENT = {
    "右手武器 1": (1, 0), "右手武器 2": (3, 0), "右手武器 3": (5, 0),
    "左手武器 1": (0, 0), "左手武器 2": (2, 0), "左手武器 3": (4, 0),
    "箭 1": (6, 0), "弩箭 1": (7, 0), "箭 2": (8, 0), "弩箭 2": (9, 0),
    "头部": (12, 1), "胸部": (13, 1), "手部": (14, 1), "腿部": (15, 1),
    "戒指 1": (17, 2), "戒指 2": (18, 2), "戒指 3": (19, 2), "戒指 4": (20, 2),
}
_ITEM_TYPES = {8: 0, 9: 1, 10: 2, 11: 4}
_COVENANTS = frozenset({10000, 10020, 10030, 10040, 10050, 10060, 10070, 10080, 10090})
GESTURE_NAMES = (
    "指向前方", "向上指", "向下指", "挥手", "招手", "呼叫", "欢迎", "称赞",
    "沉静意志", "开心跳跃", "喜悦", "高举双手狂喜", "欢呼", "赞美太阳", "致上谢意",
    "鞠躬", "郑重道谢", "贵族式鞠躬", "战前鞠躬", "不死队的礼仪", "暗月誓约鞠躬",
    "以剑立誓", "祈祷", "密探", "休息", "失意", "帕奇式坐法", "下跪", "干杯",
    "睡觉", "蜷曲", "伸展四肢", "踏上古龙道路",
)


def _u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def _decrypt(block):
    decryptor = Cipher(algorithms.AES(_KEY), modes.CBC(block[16:32])).decryptor()
    payload = decryptor.update(block[32:]) + decryptor.finalize()
    size = _u32(payload, 0)
    if size != len(payload) - 16:
        raise ValueError("《黑暗之魂 3》存档区块格式无法识别。")
    return payload[4:4 + size]


def _inventory(data, start, size, output):
    rows = memoryview(data)[start:start + size]
    for handle, item_id, quantity, _ in struct.iter_unpack("<IIII", rows):
        if (item_id not in (0, 110000, 0xFFFFFFFF) and 1 <= quantity <= 9999
                and _ITEM_TYPES.get(handle >> 28) == item_id >> 28):
            output[item_id] = output.get(item_id, 0) + quantity


def _equipment(data, player, handles):
    equipment = {}
    ids = struct.unpack_from("<22I", data, player + 0x264)
    worn = struct.unpack_from("<22I", data, player + 0x2BC)
    for label, (index, family) in _EQUIPMENT.items():
        item, handle = ids[index], worn[index]
        if item in (0, 110000, 0xFFFFFFFF) or item >> 28:
            continue
        item_id = (family << 28) | item
        # Ring handles embed the loose ID. Weapons and armour use the GaItem table.
        expected = (0x20000000 | (handle & 0x0FFFFFFF)) if handle >> 28 == 10 else handles.get(handle)
        if expected == item_id:
            equipment[label] = item_id
    covenant_id = ids[-1]
    if covenant_id in _COVENANTS and worn[-1] == (0xA0000000 | covenant_id):
        return equipment, covenant_id
    return equipment, None


def event_flag(flags: bytes | None, distance: int, bit: int) -> bool | None:
    if flags is None or not 0 <= distance < len(flags) or not 0 <= bit < 8:
        return None
    return bool(flags[distance] & (1 << bit))


def _character(data, info):
    player, handles = 0x6C, {}
    for _ in range(6144):
        handle, item_id = struct.unpack_from("<II", data, player)
        record_type = handle >> 28
        if record_type in (8, 9):
            handles[handle] = item_id
            player += 60
        else:
            player += 8

    attrs = {name: _u32(data, player + offset) for name, offset in _STATS.items()}
    level, souls = struct.unpack_from("<II", data, player + 0x60)
    if (not 1 <= level <= 802 or sum(attrs.values()) - 89 != level
            or any(not 1 <= value <= 99 for value in attrs.values())):
        return info
    ember = data[player + 0xF0]
    equipment, covenant_id = _equipment(data, player, handles)
    info.update(
        level=level, stats=attrs, souls=souls, hp=_u32(data, player + 0xC),
        fp=_u32(data, player + 0x18), stamina=_u32(data, player + 0x28),
        embered=bool(ember) if ember in (0, 1) else None, equipment=equipment, covenant_id=covenant_id,
    )
    sex, class_id = data[player + 0x9A], data[player + 0x9E]
    if sex in (0, 1):
        info["sex"] = sex
    if class_id < 10:
        info["class_id"] = class_id
    inventory = player + 0x31C
    items = {}
    _inventory(data, inventory, 0x7800, items)
    _inventory(data, inventory + 0x7804, 0x1000, items)
    info["inventory"] = items

    # The ten attunement records store a spell ID and a second word. Confirm
    # each spell is also present as a goods entry in the character's bag.
    spells = {}
    for index in range(10):
        spell = _u32(data, inventory + 0x880C + 8 * index)
        if (spell_id := 0x40000000 | spell) in items:
            spells[index + 1] = spell_id
    info["equipped_spells"] = spells

    counter = inventory + 0x8808 + 0x11C
    storage = counter + 4 + _u32(data, counter) * 8 + 0x18C + 4
    gesture_start = storage + 0x8800 + 0xC
    gesture_end = gesture_start + 0xA4
    if gesture_end + 4 > len(data):
        return info
    box = {}
    _inventory(data, storage, 0x7800, box)
    info["storage"] = box

    # Each gesture is an index paired with its state. The low bit marks unlock.
    gestures = []
    for index in range(len(GESTURE_NAMES)):
        state, gesture = struct.unpack_from("<HH", data, gesture_start + 4 * index)
        if gesture != index or state >> 1 != index + 1:
            break
        if state & 1:
            gestures.append(index)
    else:
        info["gestures"] = gestures

    cycle = gesture_end + 4 + _u32(data, gesture_end) * 4 + 0x92
    base = cycle + 0xBCC - 0x12
    flags = data[base:base + _FLAG_SIZE]
    sample = flags[:0x8000]
    if len(flags) == _FLAG_SIZE and sum(byte.bit_count() for byte in sample) * 100 <= len(sample) * 8:
        info["flags"] = flags
        # The game's loader restores GameDataMan's death count and then the
        # respawn entity after one intervening word. See NOTICE.txt.
        deaths, respawn_id = struct.unpack_from("<I4xi", flags, 0x5A)
        info["deaths"] = deaths
        if respawn_id > 0:
            info["respawn_id"] = respawn_id
        journeys_cleared = _u32(data, cycle)
        if journeys_cleared <= 99:
            info["journey"] = journeys_cleared + 1
    return info


def read_save(raw: bytes) -> tuple[list[dict], int | None]:
    if len(raw) < 0x1C0 or raw[:4] != b"BND4" or _u32(raw, 12) != 12:
        raise ValueError("无法识别《黑暗之魂 3》的 Steam 存档。")
    checksum_error = "《黑暗之魂 3》存档区块校验失败。"
    blocks = []
    archive = memoryview(raw)
    previous_end = 0x1C0
    for index in range(12):
        size, start = struct.unpack_from("<QI", raw, 0x48 + 0x20 * index)
        expected = 0xC0030 if index < 10 else (0x60030 if index == 10 else 0x100040)
        end = start + size
        if size != expected or start < previous_end or end > len(raw):
            raise ValueError("《黑暗之魂 3》存档区块不完整。")
        block = archive[start:end]
        checksum_ok = hashlib.md5(block[16:], usedforsecurity=False).digest() == block[:16]
        blocks.append(block if checksum_ok else None)
        previous_end = end

    if blocks[10] is None or blocks[11] is None:
        raise ValueError(checksum_error)
    menu = _decrypt(blocks[10])
    occupied = menu[_ROSTER:_ROSTER + 10]
    if any(byte not in (0, 1) for byte in occupied):
        raise ValueError("《黑暗之魂 3》存档槽列表无法识别。")
    if any(blocks[index] is None for index, used in enumerate(occupied) if not used):
        raise ValueError(checksum_error)
    steam_id = struct.unpack_from("<Q", menu, 4)[0]
    if steam_id >> 32 != 0x01100001 or steam_id & 0xFFFFFFFF == 0:
        steam_id = None
    slots = []
    for index, used in enumerate(occupied):
        if not used:
            continue
        descriptor = _ROSTER + 10 + index * 554
        name = menu[descriptor:descriptor + 32].decode("utf-16-le", errors="replace").split("\0", 1)[0]
        play_seconds = _u32(menu, descriptor + 38)
        slot = {"index": index, "name": name.strip() or f"存档槽 {index + 1}",
                "play_seconds": play_seconds, "flags": None}
        roster_level = _u32(menu, descriptor + 34)
        if 1 <= roster_level <= 802:
            slot["level"] = roster_level
        if blocks[index] is None:
            slot["detail_error"] = "角色存档区块校验失败。"
            slots.append(slot)
            continue
        data = _decrypt(blocks[index])
        map_id = tuple(data[4:8][::-1])
        if data[4:8] == menu[descriptor + 46:descriptor + 50] and map_id != (255, 255, 255, 255):
            slot["map_id"] = map_id
        slots.append(_character(data, slot))
    if slots and all(slot.get("detail_error") for slot in slots):
        raise ValueError(checksum_error)
    return slots, steam_id
