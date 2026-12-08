"""Summarize a Dark Souls Remastered backup without opening the live save."""

import json
import re
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from dulwich.errors import NotGitRepository
from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo

from config import load
from steam import _steam_root
from .journeys import boss_arrival_message, build_death_timeline, build_journeys

from .region_route import REGION_ROUTE
from .save import read_save
from .steam_stats import steam_achievements

_SAVE = b"DRAKS0005.sl2"
_DIRECTORY = "dark souls remastered"


def _account_name(name):
    if name.isascii() and name.isdecimal() and len(name) <= 10 and 0 < int(name) <= 0xFFFFFFFF:
        return int(name)
    return None


def _backup_account(repo):
    try:
        folder = next(Path(item.path) for item in load(repo.parent.parent).items if item.id == repo.name)
    except (StopIteration, OSError, ValueError):
        return None
    return _account_name(folder.name) if folder.parent.name.casefold() == _DIRECTORY else None


def _entry(history, commit):
    if not isinstance(commit, Commit):
        raise ValueError("找不到这个存档节点。")
    root = history[commit.tree]
    if isinstance(root, Tree):
        if _SAVE in root:
            return root[_SAVE][1], None
        matches = []
        for entry in root.items():
            account = _account_name(entry.path.decode("ascii", "replace"))
            if account is None:
                continue
            folder = history[entry.sha]
            if isinstance(folder, Tree) and _SAVE in folder:
                matches.append((folder[_SAVE][1], account))
        if len(matches) == 1:
            return matches[0]
        if matches:
            raise ValueError("这个备份包含多个账号的存档，请单独跟踪其中一个账号文件夹。")
    raise ValueError("这个节点里没有找到 DRAKS0005.sl2。")


@lru_cache(maxsize=24)
def _snapshot(repo, blob_id):
    with Repo(str(repo)) as history:
        blob = history[blob_id]
        if not isinstance(blob, Blob):
            raise ValueError("该节点没有可读取的角色存档。")
        return read_save(blob.data)


def _changes(slot, old):
    changes = []
    former_journey = old["facts"].get("当前周目")
    journey = slot["facts"].get("当前周目")
    for label, after in {**slot["facts"], "游玩时长": slot["play_time"]}.items():
        before = old["play_time"] if label == "游玩时长" else old["facts"].get(label)
        if label == "上一周目结局" and after != "未记录" and former_journey is not None and journey == former_journey + 1:
            changes.append({"label": "本次结局", "before": "无", "after": after})
        elif before is not None and before != after:
            changes.append({"label": label, "before": before, "after": after})
    if defeated := _new_bosses(slot, old):
        changes.append({"label": "新击败 Boss", "before": "无", "after": "、".join(defeated)})
    changes.extend(_character_changes(slot, old))
    return changes


def _character_changes(slot, old):
    def item_names(rows):
        return {row["slot"]: f"{row['name']} (DLC)" if row.get("dlc") else row.get("name") for row in rows}

    for key, label in (("equipment", "装备"), ("spells", "法术记忆")):
        before = (old.get("loadout") or {}).get(key)
        after = (slot.get("loadout") or {}).get(key)
        if before is None or after is None:
            continue
        previous = item_names(before)
        current = item_names(after)
        for position in dict.fromkeys((*previous, *current)):
            former, name = previous.get(position), current.get(position)
            if former != name:
                yield {"label": f"{label} · {position}", "before": former or "无", "after": name or "无"}

    previous_covenants, covenants = old.get("covenants"), slot.get("covenants")
    if previous_covenants is not None and covenants is not None:
        former = next((row["name"] for row in previous_covenants if row["active"]), "无")
        active = next((row["name"] for row in covenants if row["active"]), "无")
        if former != active:
            yield {"label": "当前誓约", "before": former, "after": active}
        previous = {row["name"]: row for row in previous_covenants}
        for row in covenants:
            if (prior := previous.get(row["name"])) is None:
                continue
            for key, label in (("offerings", "献祭"), ("rank", "誓约阶级")):
                if prior[key] is not None and row[key] is not None and prior[key] != row[key]:
                    yield {"label": f"{label} · {row['name']}", "before": prior[key], "after": row[key]}

    old_gestures = {row["name"]: row["unlocked"] for row in old.get("gestures") or []}
    learned = [row["name"] for row in slot.get("gestures") or [] if row["unlocked"] and old_gestures.get(row["name"]) is False]
    if learned:
        yield {"label": "新学动作", "before": "无", "after": "、".join(learned)}

    if not _same_journey(slot, old):
        return
    old_world = old.get("world_progress") or {}
    world = slot.get("world_progress") or {}
    if old_world.get("areas") is not None:
        visited = {row["id"] for row in old_world["areas"]}
        discovered = [row["name"] for row in world.get("areas") or [] if row["id"] not in visited]
        if discovered:
            yield {"label": "新增到访区域", "before": "无", "after": "、".join(discovered)}
    previous_fires = {(row.get("area"), row["name"]): row for row in old_world.get("bonfires") or []}
    for row in world.get("bonfires") or []:
        if (prior := previous_fires.get((row.get("area"), row["name"]))) is None:
            continue
        if prior.get("discovered") is False and row.get("discovered") is True:
            yield {"label": f"点燃 · {row['name']}", "before": "未点燃", "after": "已点燃"}
        if prior.get("warp_unlocked") is False and row.get("warp_unlocked") is True:
            yield {"label": f"传送 · {row['name']}", "before": "未解锁", "after": "已解锁"}
        if type(prior.get("kindling")) is int and type(row.get("kindling")) is int and prior["kindling"] != row["kindling"]:
            yield {"label": f"注火 · {row['name']}", "before": prior["kindling"], "after": row["kindling"]}

    previous_chats = {row["name"]: row.get("dialogue") for row in old.get("npc_quests") or [] if row["supported"]}
    for row in slot.get("npc_quests") or []:
        before = previous_chats.get(row["name"])
        after = row.get("dialogue")
        if row["name"] in previous_chats and after and before != after:
            yield {"label": f"对话 · {row['name']}", "before": before or "未确认", "after": after}


def _same_journey(slot, old):
    journey = slot["facts"].get("当前周目")
    return journey is not None and journey == old["facts"].get("当前周目")


def _new_bosses(slot, old):
    if not _same_journey(slot, old):
        return []
    alive = {row["name"] for row in old["boss_progress"] or [] if not row["unlocked"]}
    return [row["name"] for row in slot["boss_progress"] or [] if row["unlocked"] and row["name"] in alive]


def _same_character(slot, old):
    return old is not None and old["label"] == slot["label"] and old["seconds"] <= slot["seconds"]


def summarize(repo: Path, commit_id: str, _tools_dir: Path) -> dict:
    if not re.fullmatch(r"[0-9a-fA-F]{40}", commit_id):
        raise ValueError("找不到这个存档节点。")
    previous = {}
    repo = repo.resolve()
    try:
        with Repo(str(repo)) as history:
            commit = history[commit_id.lower().encode("ascii")]
            blob, account = _entry(history, commit)
            slots = _snapshot(repo, blob)
            if commit.parents:
                try:
                    older_blob, older_account = _entry(history, history[commit.parents[0]])
                    if account == older_account:
                        previous = {slot["index"]: slot for slot in _snapshot(repo, older_blob)}
                except (OSError, KeyError, ValueError):
                    pass
    except (OSError, KeyError, NotGitRepository) as error:
        raise ValueError("无法打开《黑暗之魂：重制版》的这份备份。") from error
    result = []
    for slot in slots:
        old = previous.get(slot["index"])
        if not _same_character(slot, old):
            old = None
        result.append({**slot, "has_previous": old is not None, "changes": _changes(slot, old) if old else []})
    return {"slots": result, "region_route": REGION_ROUTE,
            "achievements": steam_achievements(_steam_root(), account or _backup_account(repo))}


def _index_path(repo, cache_version):
    if cache_version is not None and not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", cache_version):
        raise ValueError("存档进度索引版本无效。")
    return repo / ".git" / f"gamebackup-dsr-boss-v2-{cache_version or 'builtin'}.json"


def attach_boss_journeys(repo, commit_id, summary, index):
    with Repo(str(repo)) as history:
        commit = history[commit_id.encode("ascii")]
        _, account = _entry(history, commit)
        line = [({slot["index"]: slot for slot in summary["slots"]}, commit.message)]
        while commit.parents:
            try:
                commit = history[commit.parents[0]]
                blob, prior_account = _entry(history, commit)
            except (KeyError, OSError, ValueError):
                break
            if prior_account != account:
                break
            slots = index.get(blob.decode("ascii"), [])
            line.append(({slot["index"]: slot for slot in slots}, commit.message))

    for slot in summary["slots"]:
        samples = []
        newer = slot
        for slots, message in line:
            older = slots.get(slot["index"])
            if slots and not _same_character(newer, older):
                break
            if older is not None:
                newer = older
            samples.append((older, message.decode("utf-8", "replace").strip()))
        samples.reverse()
        slot["boss_journeys"] = build_journeys(samples)
        slot["boss_death_timeline"] = build_death_timeline([row for row, _ in samples])


def mark_boss_arrival(live, slot_index, journey, boss):
    file = live / _SAVE.decode("ascii")
    files = [file] if file.is_file() else list(live.glob("*/DRAKS0005.sl2"))
    if len(files) != 1:
        raise ValueError("未找到唯一的黑魂重制版存档。")
    slot = next((row for row in read_save(files[0].read_bytes(), boss_only=True) if row["index"] == slot_index), None)
    if (slot is None or slot["facts"].get("当前周目") != journey or "死亡次数" not in slot["facts"]
            or not any(row["name"] == boss and not row["unlocked"] for row in slot["boss_progress"] or [])):
        raise ValueError("当前存档已变化或无法读取挑战起点，请刷新后重试。")
    return boss_arrival_message(slot_index, journey, boss)


def load_index(repo, *, cache_version=None):
    try:
        entries = json.loads(_index_path(repo, cache_version).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(entries, dict):
        return {}
    return {blob: slots for blob, slots in entries.items() if isinstance(slots, list) and all(
        isinstance(slot, dict) and type(slot.get("index")) is int and isinstance(slot.get("label"), str)
        and type(slot.get("seconds")) is int and isinstance(slot.get("facts"), dict)
        and isinstance(slot.get("boss_progress"), list) and all(
            isinstance(boss, dict) and isinstance(boss.get("name"), str) and type(boss.get("unlocked")) is bool
            for boss in slot["boss_progress"])
        for slot in slots)}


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
    needed = set()
    for node in nodes:
        child = entries.get(node["id"])
        parent = entries.get(node["parents"][0]) if node["parents"] else None
        if child:
            needed.add(child[0])
        if not node["parents"]:
            continue
        if not child or not parent or child[1] != parent[1]:
            node["progress_unverified"] = True
            continue
        if child[0] == parent[0]:
            continue
        needed.update((child[0], parent[0]))
        if child[0] not in index or parent[0] not in index:
            node["progress_unverified"] = True
        previous = {slot["index"]: slot for slot in index.get(parent[0], [])}
        names = {}
        for slot in index.get(child[0], []):
            old = previous.get(slot["index"])
            if _same_character(slot, old):
                names.update(dict.fromkeys(_new_bosses(slot, old)))
        if names:
            node["boss_milestone"] = {"names": list(names), "defeated": list(names)}
    return needed - index.keys()


def scan_index(repo, _tools_dir, missing, should_stop):
    index = {}
    with Repo(str(repo)) as history:
        for blob_id in missing:
            if should_stop():
                break
            try:
                blob = history[blob_id.encode("ascii")]
                if isinstance(blob, Blob):
                    index[blob_id] = [slot for slot in read_save(blob.data, boss_only=True)
                                      if slot["boss_progress"] is not None and "当前周目" in slot["facts"]]
            except (KeyError, OSError, ValueError):
                continue
    return index


def available(_tools_dir):
    return False


def read_event_state(_snapshot, _tools_dir):
    return None


def major_events(_before, _after):
    return []


try:  # 放在末尾以避免循环导入；旧版应用没有 recap_engine 时，只是不提供旅途回顾，不影响其他功能
    from .recap import build_story  # noqa: E402,F401
except ImportError:
    pass
