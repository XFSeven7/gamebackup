"""Read current and archived Dark Souls III progress through the support API."""

import json
import re
from functools import lru_cache, partial
from pathlib import Path
from tempfile import TemporaryDirectory

from dulwich.errors import NotGitRepository
from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo

from .achievements import steam_achievements
from .items import achievement_collections, grouped_items, item_label, spell_collection
from .progress import boss_rows, build_progress, npc_rows, respawn_name
from .quest_routes import quest_routes
from .route import region_route, route_progress
from .save import GESTURE_NAMES, event_flag, read_save


_SAVE = b"ds30000.sl2"
_ACCOUNT = re.compile(rb"01100001[0-9a-f]{8}", re.IGNORECASE)
_CLASSES = ("骑士", "佣兵", "战士", "传令兵", "盗贼", "刺客", "魔法师", "咒术师", "圣职", "一无所有者")
# Map IDs can cover multiple named in-game areas.
# https://gist.github.com/Meowmaritus/37f98fb436bfb4492464c542f3a94803
_MAPS = {
    (30, 0): "洛斯里克高墙／妖王庭院", (30, 1): "洛斯里克城", (31, 0): "不死聚落", (32, 0): "古龙顶端",
    (33, 0): "活祭品之路／法兰要塞", (34, 1): "大书库", (35, 0): "幽邃教堂", (37, 0): "冷冽谷的伊鲁席尔／亚诺尔隆德",
    (38, 0): "卡萨斯地下墓地／熏烟湖", (39, 0): "伊鲁席尔地下监牢／罪业之都", (40, 0): "灰烬墓地／传火祭祀场／无主墓地",
    (41, 0): "初始火炉／无火祭祀场", (45, 0): "艾雷德尔的绘画世界", (50, 0): "聚集地", (51, 0): "环印城", (51, 1): "费莲诺尔的寝房",
}


def _save_entry(tree):
    if isinstance(tree, Tree):
        return next((entry.sha for entry in tree.items() if entry.path.lower() == _SAVE), None)
    return None


def _entry(history, commit):
    if not isinstance(commit, Commit):
        raise ValueError("找不到这个存档节点。")
    root = history[commit.tree]
    if blob := _save_entry(root):
        return blob, None
    matches = []
    if isinstance(root, Tree):
        for entry in root.items():
            if _ACCOUNT.fullmatch(entry.path) and (blob := _save_entry(history[entry.sha])):
                matches.append((blob, int(entry.path, 16)))
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError("这份备份包含多个账号的魂 3 存档，请单独跟踪其中一个账号文件夹。")
    raise ValueError("该节点没有 DS30000.sl2 存档。")


@lru_cache(maxsize=12)
def _parse(repo, blob_id):
    with Repo(str(repo)) as history:
        blob = history[blob_id]
    if not isinstance(blob, Blob):
        raise ValueError("该节点没有可读取的《黑暗之魂 3》存档。")
    return read_save(blob.data)


def _identity(slot):
    return {"index": slot["index"], "name": slot["name"], "seconds": slot["play_seconds"],
            "journey": slot.get("journey")}


def _slot_summary(slot):
    summary = _identity(slot)
    hours, remainder = divmod(summary["seconds"], 3600)
    minutes, seconds = divmod(remainder, 60)
    facts = {label: slot[key] for key, label in (
        ("level", "等级"), ("journey", "当前周目"), ("souls", "持有灵魂"), ("hp", "生命值上限"),
        ("fp", "专注值上限"), ("stamina", "精力上限"), ("deaths", "死亡次数"), ("detail_error", "角色详情"),
    ) if slot.get(key) is not None}
    if (class_id := slot.get("class_id")) is not None:
        facts["出身"] = _CLASSES[class_id]
    if (sex := slot.get("sex")) is not None:
        facts["性别"] = "男" if sex else "女"
    if (embered := slot.get("embered")) is not None:
        facts["余火状态"] = "余火已燃" if embered else "未使用余火"
    if (map_id := slot.get("map_id")) is not None:
        facts["存档地图"] = _MAPS.get(map_id[:2]) or "m" + "_".join(f"{part:02d}" for part in map_id)
    if (respawn := slot.get("respawn_id")) is not None:
        facts["最后复活点"] = respawn_name(respawn)
    facts.update(slot.get("stats", {}))
    summary.update(label=f"存档槽 {slot['index'] + 1} · {slot['name']}", play_time=f"{hours}:{minutes:02d}:{seconds:02d}",
                   facts=facts)

    inventory, storage = slot.get("inventory"), slot.get("storage")
    if inventory is not None or storage is not None:
        summary["inventory"] = {"pouch": grouped_items(inventory), "box": grouped_items(storage)}
    if (spells := spell_collection(inventory, storage)) is not None:
        summary["spell_collection"] = spells
        summary["achievement_collections"] = achievement_collections(spells, inventory, storage)
    if (gestures := slot.get("gestures")) is not None:
        unlocked = set(gestures)
        summary["gestures"] = [{"name": name, "unlocked": index in unlocked}
                               for index, name in enumerate(GESTURE_NAMES)]
    equipment, attunement = slot.get("equipment"), slot.get("equipped_spells")
    if equipment is not None or attunement is not None:
        summary["loadout"] = {
            "equipment": [{"slot": name, **item_label(item)} for name, item in equipment.items()]
            if equipment is not None else None,
            "spells": [{"slot": f"记忆栏 {index}", **item_label(item)} for index, item in attunement.items()]
            if attunement is not None else None,
        }
    flag_at = partial(event_flag, slot.get("flags"))
    if slot.get("flags") is not None:
        progress = build_progress(flag_at, covenant_id=slot.get("covenant_id"))
        facts.update(progress.pop("facts"))
        summary.update(progress)
        summary.update(route_progress(progress["boss_progress"]))
    else:
        summary["npc_quests"] = npc_rows(flag_at)
    summary["npc_quest_routes"] = quest_routes(flag_at, summary.get("boss_progress", []),
                                              summary.get("region_route_progress", {}), summary.get("region_route_next"))
    return summary


def _same_character(slot, old):
    return old is not None and old["name"] == slot["name"] and old["seconds"] <= slot["seconds"]


def _new_bosses(slot, old):
    if slot["journey"] is None or slot["journey"] != old["journey"]:
        return []
    alive = {row["id"] for row in old.get("boss_progress", []) if row["unlocked"] is False}
    return [row["name"] for row in slot.get("boss_progress", []) if row["unlocked"] is True and row["id"] in alive]


def _changes(slot, old):
    changes = []

    def change(label, before, after):
        if before is not None and after is not None and before != after:
            changes.append({"label": label, "before": before, "after": after})

    change("游玩时长", old["play_time"], slot["play_time"])
    for label, after in slot["facts"].items():
        change(label, old["facts"].get(label), after)
    if defeated := _new_bosses(slot, old):
        change("新击败 Boss", "无", "、".join(defeated))
    for key, title in (("equipment", "装备"), ("spells", "法术记忆")):
        before = (old.get("loadout") or {}).get(key)
        after = (slot.get("loadout") or {}).get(key)
        if before is not None and after is not None:
            previous = {row["slot"]: row["name"] for row in before}
            current = {row["slot"]: row["name"] for row in after}
            for label in dict.fromkeys((*previous, *current)):
                change(f"{title} · {label}", previous.get(label, "无"), current.get(label, "无"))
    known_gestures = {gesture["name"] for gesture in old.get("gestures", []) if not gesture["unlocked"]}
    learned = [gesture["name"] for gesture in slot.get("gestures", [])
               if gesture["unlocked"] and gesture["name"] in known_gestures]
    if learned:
        change("新学动作", "无", "、".join(learned))
    if slot["journey"] is not None and slot["journey"] == old["journey"]:
        previous = {fire["id"] for fire in old.get("world_progress", {}).get("bonfires", [])
                    if fire["discovered"] is False}
        fires = [fire["name"] for fire in slot.get("world_progress", {}).get("bonfires", [])
                 if fire["discovered"] is True and fire["id"] in previous]
        if fires:
            change("新点燃篝火", "无", "、".join(fires))
        pickups = {area["id"]: area["value"] for area in old.get("exploration_collections", [])}
        for area in slot.get("exploration_collections", []):
            change(f"拾取 · {area['name']}", pickups.get(area["id"]), area["value"])
        quests = {npc["id"]: npc["status"] or "未确认" for npc in old.get("npc_quests", [])}
        for npc in slot.get("npc_quests", []):
            change(f"支线 · {npc['name']}", quests.get(npc["id"]), npc["status"])
        conversations = {npc["id"]: npc.get("dialogue") for npc in old.get("npc_quests", [])}
        for npc in slot.get("npc_quests", []):
            before, after = conversations.get(npc["id"]), npc.get("dialogue")
            if before is not None and after:
                change(f"对话 · {npc['name']}", before or "未确认", after)
    return changes


def summarize(repo: Path, commit_id: str, _tools_dir: Path) -> dict:
    if not re.fullmatch(r"[0-9a-fA-F]{40}", commit_id):
        raise ValueError("找不到这个存档节点。")
    repo = repo.resolve()
    previous = {}
    try:
        with Repo(str(repo)) as history:
            commit = history[commit_id.lower().encode("ascii")]
            blob, folder_account = _entry(history, commit)
            raw_slots, account = _parse(repo, blob)
            owner = account or folder_account
            if commit.parents:
                try:
                    parent_blob, parent_folder = _entry(history, history[commit.parents[0]])
                    prior_slots, parent_account = _parse(repo, parent_blob)
                    if owner == (parent_account or parent_folder):
                        previous = {slot["index"]: _slot_summary(slot) for slot in prior_slots}
                except (KeyError, OSError, ValueError):
                    pass
    except (KeyError, OSError, NotGitRepository) as error:
        raise ValueError("无法打开《黑暗之魂 3》的这份备份。") from error

    slots = []
    for raw_slot in raw_slots:
        slot = _slot_summary(raw_slot)
        old = previous.get(slot["index"])
        same = _same_character(slot, old)
        slots.append({**slot, "has_previous": same, "changes": _changes(slot, old) if same else []})
    return {"slots": slots, "region_route": region_route(), "achievements": steam_achievements(owner)}


def _index_path(repo, cache_version):
    if cache_version is not None and not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", cache_version):
        raise ValueError("存档进度索引版本无效。")
    return repo / ".git" / f"gamebackup-ds3-boss-{cache_version or 'builtin'}.json"


def _valid_index_entry(row):
    if not isinstance(row, dict) or "account" not in row or not isinstance(row.get("slots"), list):
        return False
    for slot in row["slots"]:
        if (not isinstance(slot, dict) or not isinstance(slot.get("index"), int)
                or not isinstance(slot.get("name"), str) or not isinstance(slot.get("seconds"), int)
                or not isinstance(slot.get("journey"), int) or not isinstance(slot.get("boss_progress"), list)):
            return False
        if not all(isinstance(boss, dict) and isinstance(boss.get("id"), str) and isinstance(boss.get("name"), str)
                   and type(boss.get("unlocked")) is bool for boss in slot["boss_progress"]):
            return False
    return True


def load_index(repo, *, cache_version=None):
    try:
        data = json.loads(_index_path(repo, cache_version).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: row for key, row in data.items() if _valid_index_entry(row)}


def save_index(repo, index, *, cache_version=None):
    path = _index_path(repo, cache_version)
    with TemporaryDirectory(prefix="boss-index-", dir=path.parent) as directory:
        pending = Path(directory) / path.name
        pending.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        pending.replace(path)


def index_available(_tools_dir):
    return True


def annotate_nodes(repo, nodes, index):
    entries = {}
    with Repo(str(repo)) as history:
        for node in nodes:
            try:
                blob, account = _entry(history, history[node["id"].encode("ascii")])
                entries[node["id"]] = (blob.decode("ascii"), account)
            except (KeyError, OSError, ValueError):
                continue
    missing = set()
    for node in nodes:
        if not node["parents"]:
            continue
        child, parent = entries.get(node["id"]), entries.get(node["parents"][0])
        if not child or not parent:
            node["progress_unverified"] = True
            continue
        if child == parent:
            continue
        current, earlier = index.get(child[0]), index.get(parent[0])
        if current is None or earlier is None:
            missing.update(key for key, _ in (child, parent) if key not in index)
            node["progress_unverified"] = True
            continue
        if (current["account"] or child[1]) != (earlier["account"] or parent[1]):
            node["progress_unverified"] = True
            continue
        if current.get("partial") or earlier.get("partial"):
            node["progress_unverified"] = True
        previous = {slot["index"]: slot for slot in earlier["slots"]}
        names = {}
        for slot in current["slots"]:
            old = previous.get(slot["index"])
            if _same_character(slot, old):
                names.update(dict.fromkeys(_new_bosses(slot, old)))
        if names:
            node["boss_milestone"] = {"names": list(names), "defeated": list(names)}
    return missing


def scan_index(repo, _tools_dir, missing, should_stop):
    index = {}
    with Repo(str(repo)) as history:
        for blob_id in missing:
            if should_stop():
                break
            try:
                blob = history[blob_id.encode("ascii")]
                if not isinstance(blob, Blob):
                    continue
                slots, account = read_save(blob.data)
                verified = [slot for slot in slots if slot["flags"] is not None and slot.get("journey") is not None]
                index[blob_id] = {"account": account, "partial": len(verified) < len(slots), "slots": [
                    {**_identity(slot), "boss_progress": boss_rows(partial(event_flag, slot["flags"]))}
                    for slot in verified
                ]}
            except (KeyError, OSError, ValueError):
                continue
    return index


def available(_tools_dir):
    return False


def read_event_state(_snapshot, _tools_dir):
    return None


def major_events(_before, _after):
    return []
