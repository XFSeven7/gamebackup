"""Read Steam Scholar of the First Sin saves. Format sources are in NOTICE.txt."""

import hashlib
import json
import struct
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .achievements import spell_progress
from .character import character_details, item_label
from .npc import npc_evidence
from .route import route_details, route_progress
from .world import world_progress

_KEY = bytes.fromhex("599F9B699640A55236EE2D70835EC744")
_BLOCK_SIZES = (0x1AB0,) + (0x1B2E0,) * 10 + (0x7A8D0,) * 10 + (0x200030, 0x33E0)
_STATS = ("生命力", "持久力", "体力", "记忆力", "力量", "敏捷", "智力", "信仰", "适应力")
_CLASSES = {1: "战士", 2: "骑士", 4: "山贼", 6: "圣职", 7: "魔法师", 8: "探险家", 9: "剑士", 10: "一无所有者"}

_FIRES = json.loads(Path(__file__).with_name("bonfires.json").read_text(encoding="utf-8"))
_FIRE_IDS = b"".join(struct.pack("<H", int(code, 16)) for code, _, _ in _FIRES)

# The final field is a legacy world offset used only when the map index is absent.
_BOSSES = (
    ("last_giant", "最后的巨人", "巨人陨落之森", 0x185E),
    ("pursuer", "咒缚者", "巨人陨落之森", None),
    ("dragonrider", "龙骑兵", "海德巨火塔", None),
    ("old_dragonslayer", "古老猎龙人", "青之圣堂", None),
    ("flexile_sentry", "放逐执行者", "密港", None),
    ("ruin_sentinels", "茫然卫兵", "遗忘囚笼", None),
    ("belfry_gargoyles", "钟楼石像鬼", "月亮钟楼", None),
    ("lost_sinner", "遗忘的罪人", "罪人塔", None),
    ("executioners_chariot", "刑吏查略特", "狩猎森林", 0x65C9),
    ("skeleton_lords", "骷髅王", "狩猎森林", None),
    ("covetous_demon", "贪婪恶魔", "堆土塔", None),
    ("mytha", "毒妃米妲", "堆土塔", None),
    ("smelter_demon", "熔铁恶魔", "熔铁城", None),
    ("old_iron_king", "老铁王", "熔铁城", None),
    ("royal_rat_vanguard", "鼠王先锋", "圣人墓地", None),
    ("rotten", "腐败物", "黑溪谷", 0x70DC),
    ("najka", "蝎子纳吉卡", "虚影森林", None),
    ("royal_rat_authority", "鼠王的试炼", "法洛斯门径", None),
    ("prowling_magus", "徘徊的术士和信徒", "辉石镇盖多勒", None),
    ("freja", "公爵的佛雷迪亚", "辉石镇盖多勒", None),
    ("twin_dragonriders", "双龙骑兵", "王城多兰古雷格", None),
    ("looking_glass_knight", "镜之骑士", "王城多兰古雷格", None),
    ("demon_of_song", "歌唱恶魔", "阿玛那祭坛", None),
    ("velstadt", "王盾韦施塔德", "不死灵庙", 0xDF77),
    ("vendrick", "汎克拉德", "不死灵庙", None),
    ("guardian_dragon", "卫龙", "安第尔之馆", None),
    ("ancient_dragon", "古龙", "龙祭坛", None),
    ("giant_lord", "巨人王", "巨人记忆", 0xB336),
    ("darklurker", "黑暗潜伏者", "远古暗穴", 0x116C0),
    ("throne_duo", "王座监视者与王座守护者", "渴望王座", None),
    ("nashandra", "杜娜湘卓", "渴望王座", None),
    ("aldia", "原罪学者安第尔", "渴望王座", None),
    ("graverobbers", "盗墓者三人组", "深渊之冠", None),
    ("elana", "污秽女王艾蕾娜", "深渊之冠", None),
    ("sinh", "沉睡之龙辛", "深渊之冠", None),
    ("blue_smelter_demon", "蓝色熔铁恶魔", "铁之古王的王冠", None),
    ("fume_knight", "烟之骑士", "铁之古王的王冠", None),
    ("alonne", "骑士亚伦", "铁之古王的王冠", None),
    ("aava", "王宠艾娃", "白王的王冠", None),
    ("ivory_king", "灼白王", "白王的王冠", None),
    ("lud_zallen", "王宠鲁德与扎伦", "白王的王冠", None),
)


def _blocks(raw):
    if len(raw) < 64 + 32 * len(_BLOCK_SIZES) or raw[:4] != b"BND4" or struct.unpack_from("<I", raw, 12)[0] != len(_BLOCK_SIZES):
        raise ValueError("无法识别《黑暗之魂 2：原罪学者》的 Steam 存档。")
    previous_end = 64 + 32 * len(_BLOCK_SIZES)
    archive = memoryview(raw)
    for index, expected in enumerate(_BLOCK_SIZES):
        size, start = struct.unpack_from("<QI", raw, 72 + index * 32)
        end = start + size
        if size != expected or start < previous_end or end > len(raw):
            raise ValueError("《黑暗之魂 2：原罪学者》存档区块不完整。")
        yield archive[start:end]
        previous_end = end


def _decrypt(block, expected):
    if hashlib.md5(block[16:], usedforsecurity=False).digest() != block[:16]:
        return None
    cipher = Cipher(algorithms.AES(_KEY), modes.CBC(block[16:32])).decryptor()
    payload = cipher.update(block[32:]) + cipher.finalize()
    if struct.unpack_from("<I", payload)[0] == expected:
        return payload[4:4 + expected]
    return None


def _name(raw):
    return raw.decode("utf-16-le", errors="replace").split("\0", 1)[0].strip()


def _bonfires(world):
    if world is None or (start := world.find(_FIRE_IDS + b"\0\0")) < 0 or start % 2:
        return None
    flags = world[start + 0x200:start + 0x200 + len(_FIRES)]
    if len(flags) != len(_FIRES) or any(flag not in (0, 1) for flag in flags):
        return None
    return [{"id": code, "area": area, "name": name, "discovered": bool(flag)}
            for (code, area, name), flag in zip(_FIRES, flags)]


def _owner(roster):
    folder = roster[53:69].lower()
    if folder.startswith(b"01100001") and all(value in b"0123456789abcdef" for value in folder):
        account = int(folder, 16)
        if account & 0xFFFFFFFF:
            return account
    return None


def read_save(raw):
    return read_archive(raw)[0]


def read_archive(raw, *, details=True):
    blocks = list(_blocks(raw))
    roster = _decrypt(blocks[0], 0x1A84)
    if roster is None:
        raise ValueError("《黑暗之魂 2：原罪学者》角色列表校验失败。")
    slots = []
    for index in range(10):
        base = 1286 + 496 * index
        name = _name(roster[base:base + 32])
        seconds, level, class_id = struct.unpack_from("<I4xHH", roster, base + 66)
        prologue = not name and (level, class_id) == (1, 10)
        if not name and not prologue:
            continue
        player = _decrypt(blocks[1 + index], 111292)
        attrs = struct.unpack_from("<9H", player, 32) if player is not None else ()
        player_level = struct.unpack_from("<H", player, 56)[0] if player is not None else None
        if prologue and (attrs != (1,) * 9 or player_level != 1 or player[1024] != 10
                         or _name(player[960:992])):
            continue
        facts = {"角色": name or "尚未命名"}
        if 1 <= level <= 838:
            facts["等级"] = level
        world = None
        character = {}
        if player is not None and _name(player[960:992]) == name:
            if prologue or (all(1 <= val <= 99 for val in attrs) and sum(attrs) - 53 == player_level):
                facts.update(zip(_STATS, attrs))
                facts["等级"] = player_level
            facts["持有灵魂"], facts["灵魂记忆"] = struct.unpack_from("<II", player, 60)
            journey = struct.unpack_from("<H", player, 1028)[0]
            if journey:
                facts["当前周目"] = journey
            deaths = struct.unpack_from("<I", player, 104)[0]
            mirror = struct.unpack_from("<I", player, 184)[0]
            # The third copy observed at +7272 saturates at 255.
            if deaths == mirror:
                facts["死亡次数"] = deaths
            if name and (starting_class := _CLASSES.get(player[1024])):
                facts["出身"] = starting_class
            if details:
                character = character_details(player, prologue=prologue)
                facts.update(character.pop("facts", {}))
                character.update(spell_progress(character.pop("_owned_item_ids", None), label=item_label))
            world = _decrypt(blocks[11 + index], 501928)
        progress = world_progress(world, _BOSSES, _bonfires(world), journey=facts.get("当前周目"),
                                  item_label=item_label if details else None, details=details)
        if details:
            world_details = progress["world_progress"]
            area = world_details.get("last_rested")
            if area:
                facts["上次休息篝火"] = f"{area['area']} · {area['name']}"
            if (fires := world_details.get("bonfires")) is not None:
                facts["已点燃篝火"] = sum(fire["discovered"] is True for fire in fires)
                facts["篝火总数"] = len(fires)
            if (collected := world_details.get("great_souls")) is not None:
                facts["本周目大灵魂"] = f"{collected}/4"
            if (ending := world_details.get("credits_seen")) is not None:
                facts["本周目结局"] = "已有结局记录" if ending else "尚无结局记录"
            route = route_progress(world_details, progress["boss_progress"])
            progress.update(route)
            progress.update(route_details(progress["boss_progress"], route["region_route_progress"],
                                          route["region_route_next"], npc_evidence(world)))
        hours, remaining = divmod(seconds, 3600)
        minutes, seconds_part = divmod(remaining, 60)
        slots.append({"index": index, "name": name, "seconds": seconds,
                      "label": f"存档槽 {index + 1} · {name or '尚未命名'}",
                      "play_time": f"{hours}:{minutes:02d}:{seconds_part:02d}", "facts": facts,
                      **character, **progress})
    return slots, _owner(roster)
