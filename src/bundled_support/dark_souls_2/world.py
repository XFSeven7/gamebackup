"""Read Scholar world records anchored to the bonfire ID array."""

import json
import struct
from pathlib import Path


def _table(name):
    return json.loads(Path(__file__).with_name(name + ".json").read_text(encoding="utf-8"))


_FIRES = _table("bonfires")
_FIRE_IDS = tuple(int(row[0], 16) for row in _FIRES)
_FIRE_SIGNATURE = struct.pack(f"<{len(_FIRE_IDS) + 1}H", *_FIRE_IDS, 0)
_BOSSES = _table("world_bosses")
_PICKUPS = _table("world_pickups")
_MAP_AREAS = {
    1002: ("betwixt", "一线天森林"), 1004: ("majula", "如蜜"),
    1010: ("forest", "巨人陨落之森"), 1014: ("tseldora", "辉石镇盖多勒"),
    1015: ("aldia", "安第尔之馆"), 1016: ("bastille", "遗忘囚笼"),
    1017: ("harvest", "流油谷／堆土塔"), 1018: ("wharf", "密港"),
    1019: ("iron", "熔铁城"), 1023: ("huntsman", "狩猎森林／不死刑场"),
    1025: ("gulch", "废渊／黑溪谷"), 1027: ("shrine", "卫龙巢穴／龙祭坛"),
    1029: ("parapet", "如蜜 · 通往如蜜的路"), 1030: ("heide_path", "通往海德巨火塔的路"),
    1031: ("heide", "海德巨火塔／青之圣堂"), 1032: ("shaded", "虚影森林／冬之庙"),
    1033: ("pharros", "法洛斯门径"), 1034: ("saints", "圣人墓地"),
    2010: ("memories", "巨人记忆"), 2011: ("amana", "阿玛那祭坛"),
    2021: ("castle", "王城多兰古雷格／渴望王座"), 2024: ("crypt", "不死灵庙"),
    2026: ("dragon_memory", "古龙的记忆"), 4003: ("dark", "远古暗穴"),
    5035: ("shulva", "圣壁之都萨尔瓦"), 5036: ("brume", "黑雾之塔"),
    5037: ("loyce", "冻土艾斯·洛耶斯"),
}
_MAP_RECORD_SIZE = 0xB10
_OBJECT_RECORD_SIZE = 0xC08
_OBJECT_SLOT_COUNT = 42


def _anchor(data):
    if data is None:
        return None
    start = data.find(_FIRE_SIGNATURE)
    return start if start >= 0 and start % 2 == 0 else None


def _map_codes(data, anchor):
    first = anchor - 0x282A8
    if first < 0:
        return []
    maps = []
    for offset in range(first, anchor, _MAP_RECORD_SIZE):
        value = struct.unpack_from("<I", data, offset)[0]
        if value & 0xFFFF or value >> 24 not in (10, 20, 40, 50):
            break
        if value in maps:
            return []
        maps.append(value)
    return maps


def _flag(data, anchor, maps, flag_id, *, mirror=False):
    if 100000 <= flag_id < 120000:
        relative_id = flag_id - 100000
        offset = anchor - 0x1598 + relative_id // 8
        if mirror:
            offset += 0x604C
    else:
        region, relative_id = divmod(flag_id, 1_000_000)
        major, minor = divmod(region, 100)
        map_id = major * 10 << 24 | minor << 16
        if relative_id >= 200 or map_id not in maps:
            return None
        offset = anchor - 0xBD0 + 25 * maps.index(map_id) + relative_id // 8
    if not 0 <= offset < len(data):
        return None
    return bool(data[offset] & (0x80 >> (relative_id % 8)))


def event_flag(data, flag_id):
    """A stored world flag, with None for an unrecognized layout or flag."""
    return event_flags(data, (flag_id,)).get(flag_id)


def event_flags(data, flag_ids):
    """Read a set of flags using the same validated map index."""
    anchor = _anchor(data)
    if anchor is None or not (maps := _map_codes(data, anchor)):
        return {}
    return {flag_id: _flag(data, anchor, maps, flag_id) for flag_id in flag_ids}


def _boss_record(data, anchor, maps, key):
    flag_id, lifetime_flag, defeat_id, fire = _BOSSES[key]
    pending = {"unlocked": None, "defeats": None, "ever_defeated": None, "bonfire_id": fire}
    current = _flag(data, anchor, maps, flag_id)
    survived = _flag(data, anchor, maps, lifetime_flag)
    mirrored = _flag(data, anchor, maps, lifetime_flag, mirror=True)
    offset = anchor - 0x7B4 + 4 * defeat_id
    copy = offset + 0x604C
    if not (0 <= offset and copy + 4 <= len(data)):
        return pending
    total = struct.unpack_from("<I", data, offset)[0]
    if (struct.unpack_from("<I", data, copy)[0] != total or survived is None
            or survived != mirrored or bool(total) != survived or (current and not survived)):
        return pending
    if current is None and not survived:
        current = False
    row = {**pending, "unlocked": current, "defeats": total, "ever_defeated": survived}
    if current is False and survived:
        row["detail"] = f"当前未击败 · 曾击败 {total} 次"
    elif current is None and survived:
        row["detail"] = f"当前未确认 · 曾击败 {total} 次"
    elif current:
        row["detail"] = f"已击败 · 共 {total} 次"
    return row


def _treasure_state(value):
    items = value & 0x3FF
    remaining = value >> 10 & 0x3FF
    if not items or remaining & ~items:
        return None
    flags = value & ~0xFFFFF
    if flags not in (0x100000, 0x1100000):
        return None
    if flags == 0x1100000 and remaining:
        return None
    if flags == 0x100000 and not remaining:
        return None
    return items, flags == 0x1100000, 0 < remaining < items


def _treasure_name(instance, mask, item_label):
    lot = _PICKUPS.get(str(instance), ())
    names = []
    if item_label is not None:
        for index, item in enumerate(lot):
            if item is None or not mask & (1 << index):
                continue
            item_id, amount = item
            name = item_label(item_id)["name"]
            names.append(f"{name} ×{amount}" if amount > 1 else name)
    return "、".join(names) or f"拾取点 {instance}"


def _object_records(data, header, maps):
    block = header + 4
    count = struct.unpack_from("<I", data, header)[0]
    end = block + count * _OBJECT_RECORD_SIZE
    if not 1 <= count <= _OBJECT_SLOT_COUNT or end > len(data):
        return []
    records = {}
    for offset in range(block, end, _OBJECT_RECORD_SIZE):
        map_id, objects = struct.unpack_from("<II", data, offset)
        if map_id == 0xFFFFFFFF and objects == 0:
            continue
        if map_id not in maps or objects > 192 or map_id in records:
            return []
        records[map_id] = offset
    return list(records.items())


def _find_object_records(data, anchor, maps):
    header = anchor + 0x6C5C
    if header + 4 > len(data):
        return []
    maps = set(maps)
    if records := _object_records(data, header, maps):
        return records

    # An active-map update can be serialized before these persistent blocks.
    # Confirm the whole map table, since its slot count alone can occur in that update.
    capacity = struct.pack("<I", _OBJECT_SLOT_COUNT)
    limit = len(data) - _OBJECT_SLOT_COUNT * _OBJECT_RECORD_SIZE
    match = []
    while (header := data.find(capacity, header + 4, limit)) >= 0:
        if (header - anchor) % 4 or not (records := _object_records(data, header, maps)):
            continue
        if match:
            return []
        match = records
    return match


def _exploration(data, anchor, maps, item_label):
    explored, groups = [], []
    for map_id, offset in _find_object_records(data, anchor, maps):
        area_code = (map_id >> 24) * 100 + (map_id >> 16 & 0xFF)
        area_id, area = _MAP_AREAS.get(area_code, (f"map{area_code}", f"区域 {area_code}"))
        explored.append({"id": area_id, "name": area})
        ids = struct.unpack_from("<192I", data, offset + 0x608)
        values = struct.unpack_from("<192I", data, offset + 0x908)
        items = []
        for instance, value in sorted(zip(ids, values)):
            if instance // 10000 != area_code or (state := _treasure_state(value)) is None:
                continue
            mask, taken, partial = state
            item = {"id": instance, "name": _treasure_name(instance, mask, item_label), "owned": taken}
            if partial:
                item["partial"] = True
            items.append(item)
        if items:
            groups.append({"id": area_id, "name": area, "items": items,
                           "value": sum(item["owned"] for item in items), "target": len(items)})
    return explored, groups


def world_progress(data, bosses, fires, *, journey=None, item_label=None, details=True):
    anchor = _anchor(data)
    maps = _map_codes(data, anchor) if anchor is not None else []
    current = []
    for key, name, group, legacy_offset in bosses:
        row = {"id": key, "name": name, "group": group, "unlocked": None}
        if maps and key in _BOSSES:
            row.update(_boss_record(data, anchor, maps, key))
        elif data is not None and legacy_offset is not None and legacy_offset < len(data) and data[legacy_offset] in (0, 1):
            row["unlocked"] = bool(data[legacy_offset])
        current.append(row)
    world = {"bonfires": fires}
    explored, collections = [], []
    if maps and details:
        explored, collections = _exploration(data, anchor, maps, item_label)
        world["areas"] = explored
        world["great_souls"] = sum(_flag(data, anchor, maps, flag) is True for flag in range(102080, 102084))
        world["credits_seen"] = _flag(data, anchor, maps, 221000094)
    if details and fires and anchor is not None and anchor + 0xC08 <= len(data):
        ascetics = dict(zip(_FIRE_IDS, data[anchor + 0x300:anchor + 0x300 + len(_FIRE_IDS)]))
        last_rested = struct.unpack_from("<I", data, anchor + 0xC04)[0]
        enriched = []
        for fire in fires:
            enriched_fire = dict(fire)
            code = int(fire["id"], 16)
            if fire["discovered"] and journey is not None and code in ascetics:
                enriched_fire.update(intensity=min(journey + ascetics[code], 99), ascetics=ascetics[code])
            if code == last_rested and fire["discovered"]:
                world["last_rested"] = enriched_fire
            enriched.append(enriched_fire)
        world["bonfires"] = enriched
    history = [{"id": row["id"], "name": row["name"], "unlocked": row.get("ever_defeated")}
               for row in current if row.get("ever_defeated") is not None]
    return {"boss_progress": current, "boss_history": history,
            "world_progress": world, "exploration_collections": collections}
