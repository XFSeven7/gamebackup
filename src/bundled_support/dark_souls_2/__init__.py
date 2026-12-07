"""Current and archived Scholar of the First Sin progress."""

import json
import re
from collections import OrderedDict
from pathlib import Path
from tempfile import TemporaryDirectory

from dulwich.errors import NotGitRepository
from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo

from .achievements import steam_achievements
from .route import region_route
from .save import read_archive

_SAVE = b"ds2sofs0000.sl2"
_ACCOUNT = re.compile(rb"01100001[0-9a-f]{8}", re.IGNORECASE)
_SNAPSHOTS = OrderedDict()


def _entry(history, commit):
    if not isinstance(commit, Commit):
        raise ValueError("找不到这个存档节点。")
    root = history[commit.tree]
    if not isinstance(root, Tree):
        raise ValueError("该节点没有可读取的存档目录。")
    for entry in root.items():
        if entry.path.lower() == _SAVE:
            return entry.sha, None
    matches = []
    for entry in root.items():
        if not _ACCOUNT.fullmatch(entry.path):
            continue
        tree = history[entry.sha]
        if isinstance(tree, Tree):
            matches.extend((row.sha, entry.path.lower()) for row in tree.items() if row.path.lower() == _SAVE)
    if len(matches) != 1:
        raise ValueError("该节点没有唯一的 DS2SOFS0000.sl2 存档。")
    return matches[0]


def _snapshot(history, blob_id, *, details):
    # Live previews create a new temporary repository each time. Its ancestors
    # retain their original content hashes, so the decoded summaries are reusable.
    key = (blob_id, details)
    if key in _SNAPSHOTS:
        _SNAPSHOTS.move_to_end(key)
        return _SNAPSHOTS[key]
    blob = history[blob_id]
    if not isinstance(blob, Blob):
        raise ValueError("该节点没有可读取的《黑暗之魂 2：原罪学者》存档。")
    rows, owner = read_archive(blob.data, details=details)
    snapshot = {slot["index"]: slot for slot in rows}, owner
    _SNAPSHOTS[key] = snapshot
    if len(_SNAPSHOTS) > 128:
        _SNAPSHOTS.popitem(last=False)
    return snapshot


def _same_character(older, newer):
    if older is None or older["seconds"] > newer["seconds"]:
        return False
    if older["name"] and older["name"] != newer["name"]:
        return False
    for key in ("当前周目", "死亡次数", "灵魂记忆"):
        before, after = older["facts"].get(key), newer["facts"].get(key)
        if before is not None and after is not None and after < before:
            return False
    return True


def _new_bosses(older, newer):
    journey = older["facts"].get("当前周目")
    if journey is None or journey != newer["facts"].get("当前周目"):
        return []
    previous = {row["id"]: row for row in older["boss_progress"]}
    wins = []
    for row in newer["boss_progress"]:
        before = previous.get(row["id"])
        if before is None:
            continue
        old_count, count = before.get("defeats"), row.get("defeats")
        if old_count is not None and count is not None:
            defeated = count > old_count
        else:
            defeated = before["unlocked"] is False and row["unlocked"] is True
        if defeated:
            wins.append(row["name"])
    return wins


def _changes(older, newer):
    changes = []
    for label, after in {"游玩时长": newer["play_time"], **newer["facts"]}.items():
        before = older["play_time"] if label == "游玩时长" else older["facts"].get(label)
        if before is not None and after != before:
            changes.append({"label": label, "before": before, "after": after})
    if defeated := _new_bosses(older, newer):
        changes.append({"label": "新击败 Boss", "before": "无", "after": "、".join(defeated)})
    for key, label in (("equipment", "装备"), ("spells", "记忆法术")):
        before = (older.get("loadout") or {}).get(key)
        after = (newer.get("loadout") or {}).get(key)
        if before is None or after is None:
            continue
        old_items = {row["slot"]: row.get("name", "空") for row in before}
        new_items = {row["slot"]: row.get("name", "空") for row in after}
        for position in dict.fromkeys((*old_items, *new_items)):
            left, right = old_items.get(position, "空"), new_items.get(position, "空")
            if left != right:
                changes.append({"label": f"{label} · {position}", "before": left, "after": right})
    known = {row["name"] for row in older.get("gestures", ()) if row["unlocked"] is False}
    gestures = [row["name"] for row in newer.get("gestures", ()) if row["unlocked"] is True and row["name"] in known]
    if gestures:
        changes.append({"label": "新学动作", "before": "无", "after": "、".join(gestures)})
    if (journey := older["facts"].get("当前周目")) is not None and journey == newer["facts"].get("当前周目"):
        previous = {row["id"] for row in older["world_progress"]["bonfires"] or [] if row["discovered"] is False}
        if fires := [row["name"] for row in newer["world_progress"]["bonfires"] or []
                     if row["discovered"] is True and row["id"] in previous]:
            changes.append({"label": "新点燃篝火", "before": "无", "after": "、".join(fires)})
        old_areas = {row["id"]: row["value"] for row in older.get("exploration_collections", ())}
        for row in newer.get("exploration_collections", ()):
            before = old_areas.get(row["id"])
            if before is not None and before != row["value"]:
                changes.append({"label": f"拾取 · {row['name']}", "before": before, "after": row["value"]})
    return changes


def _death_timeline(samples, history_complete):
    points = [(-1, "角色开始", 0)]
    seen = {}
    last_readable = None
    for position, slot in enumerate(samples):
        journey = slot["facts"].get("当前周目")
        deaths = slot["facts"].get("死亡次数")
        victories = {boss["name"] for boss in slot["boss_progress"]
                     if boss["unlocked"] is True or journey == 1 and boss.get("ever_defeated") is True}
        if deaths is None:
            seen.setdefault(journey, set()).update(victories)
            continue
        label = None
        if last_readable is None and not history_complete:
            label = "历史中断后的首份可读备份"
        elif last_readable is not None:
            old_position, old_slot, old_journey, old_deaths = last_readable
            if deaths < old_deaths or (journey is not None and old_journey is not None and journey < old_journey):
                points = [points[0]]
                seen.clear()
                label = "历史中断后的首份可读备份"
            elif journey is not None and old_journey is not None and journey != old_journey:
                if points[-1][0] < old_position:
                    points.append((old_position, f"第 {old_journey} 周目末份可读备份", old_deaths))
                label = f"第 {journey} 周目首份可读备份"
            elif old_position == position - 1:
                first = [name for name in _new_bosses(old_slot, slot) if name not in seen.get(journey, ())]
                if first:
                    label = f"第 {journey} 周目首次确认击败{'、'.join(first)}"
                    victories.update(first)
        if label is not None:
            points.append((position, label, deaths))
        seen.setdefault(journey, set()).update(victories)
        last_readable = position, slot, journey, deaths
    if last_readable is None:
        return None
    position, _, _, deaths = last_readable
    if points[-1][0] < position:
        points.append((position, "所选存档" if position == len(samples) - 1 else "末份可读备份", deaths))
    return {"total": points[-1][2], "current": points[-1][0] == len(samples) - 1,
            "intervals": [{"start": a[1], "end": b[1], "count": b[2] - a[2]}
                          for a, b in zip(points, points[1:])]}


def summarize(repo, commit_id, _tools_dir):
    if not re.fullmatch(r"[0-9a-fA-F]{40}", commit_id):
        raise ValueError("找不到这个存档节点。")
    repo = repo.resolve()
    try:
        with Repo(str(repo)) as history:
            commit = history[commit_id.lower().encode("ascii")]
            blob, account = _entry(history, commit)
            slots, owner = _snapshot(history, blob, details=True)
            chains = {index: [slot] for index, slot in slots.items()}
            connected = set(chains)
            previous = {}
            first_parent = True
            while connected and commit.parents:
                try:
                    commit = history[commit.parents[0]]
                    old_blob, old_account = _entry(history, commit)
                    if old_account != account:
                        break
                    old, old_owner = _snapshot(history, old_blob, details=first_parent)
                    if old_owner != owner:
                        break
                except (KeyError, OSError, ValueError):
                    break
                if first_parent:
                    previous = old
                    first_parent = False
                if old_blob != blob:
                    for index in tuple(connected):
                        older = old.get(index)
                        if _same_character(older, chains[index][-1]):
                            chains[index].append(older)
                        else:
                            connected.remove(index)
                blob = old_blob
            complete = connected if not commit.parents else set()
    except (KeyError, OSError, NotGitRepository) as error:
        raise ValueError("无法打开《黑暗之魂 2：原罪学者》的这份备份。") from error

    result = []
    for index, slot in slots.items():
        chain = chains[index][::-1]
        journeys = {row["facts"]["当前周目"]: row["boss_progress"] for row in chain if "当前周目" in row["facts"]}
        old = previous.get(index)
        same = _same_character(old, slot)
        result.append({**slot, "has_previous": same, "changes": _changes(old, slot) if same else [],
                       "boss_journeys": [{"journey": number, "bosses": journeys[number]}
                                         for number in sorted(journeys, reverse=True)],
                       "boss_death_timeline": _death_timeline(chain, index in complete)})
    if owner is None and account is not None:
        owner = int(account, 16)
    return {"slots": result, "region_route": region_route(), "achievements": steam_achievements(owner)}


def _index_path(repo, cache_version):
    if cache_version is not None and not re.fullmatch(r"\d+\.\d+\.\d+", cache_version):
        raise ValueError("存档进度索引版本无效。")
    return repo / ".git" / f"gamebackup-ds2-boss-{cache_version or 'builtin'}.json"


def _valid_index_entry(row):
    if not isinstance(row, dict) or "owner" not in row or not isinstance(row.get("slots"), list):
        return False
    for slot in row["slots"]:
        if (not isinstance(slot, dict) or type(slot.get("index")) is not int
                or not isinstance(slot.get("name"), str) or type(slot.get("seconds")) is not int
                or not isinstance(slot.get("facts"), dict) or not isinstance(slot.get("boss_progress"), list)):
            return False
        if not all(isinstance(boss, dict) and isinstance(boss.get("name"), str)
                   and isinstance(boss.get("id"), str) and "unlocked" in boss
                   and (boss["unlocked"] is None or type(boss["unlocked"]) is bool)
                   and (boss.get("defeats") is None or type(boss["defeats"]) is int and boss["defeats"] >= 0)
                   for boss in slot["boss_progress"]):
            return False
        if any(type(value) is not int for value in slot["facts"].values()):
            return False
    return True


def load_index(repo, *, cache_version=None):
    try:
        index = json.loads(_index_path(repo, cache_version).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(index, dict):
        return {}
    return {blob: row for blob, row in index.items() if _valid_index_entry(row)}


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
                blob, folder = _entry(history, history[node["id"].encode("ascii")])
                entries[node["id"]] = blob.decode("ascii"), folder
            except (KeyError, OSError, ValueError):
                continue
    missing = set()
    for node in nodes:
        node.pop("progress_unverified", None)
        node.pop("boss_milestone", None)
        node.pop("progress_milestones", None)
        if not node["parents"]:
            continue
        child, parent = entries.get(node["id"]), entries.get(node["parents"][0])
        if child == parent and child is not None:
            continue
        if child is None or parent is None or child[1] != parent[1]:
            node["progress_unverified"] = True
            continue
        current, earlier = index.get(child[0]), index.get(parent[0])
        if current is None or earlier is None:
            missing.update(blob for blob, _ in (child, parent) if blob not in index)
            node["progress_unverified"] = True
            continue
        if current["owner"] != earlier["owner"]:
            node["progress_unverified"] = True
            continue
        if current.get("partial") or earlier.get("partial"):
            node["progress_unverified"] = True
        previous = {slot["index"]: slot for slot in earlier["slots"]}
        wins = {}
        journeys = set()
        for slot in current["slots"]:
            old = previous.get(slot["index"])
            if _same_character(old, slot):
                wins.update(dict.fromkeys(_new_bosses(old, slot)))
                before, after = old["facts"].get("当前周目"), slot["facts"].get("当前周目")
                if before is not None and after is not None and after > before:
                    journeys.add(after)
        if wins:
            node["boss_milestone"] = {"names": list(wins), "defeated": list(wins)}
        if journeys:
            node["progress_milestones"] = [{"kind": "journey", "text": f"进入第 {journey} 周目"}
                                           for journey in sorted(journeys)]
    return missing


def scan_index(repo, _tools_dir, missing, should_stop):
    found = {}
    with Repo(str(repo)) as history:
        for blob_id in sorted(missing):
            if should_stop():
                break
            try:
                blob = history[blob_id.encode("ascii")]
                if not isinstance(blob, Blob):
                    continue
                rows, owner = read_archive(blob.data, details=False)
            except (KeyError, OSError, ValueError):
                continue
            slots = [{"index": slot["index"], "name": slot["name"], "seconds": slot["seconds"],
                      "facts": {key: slot["facts"][key] for key in ("当前周目", "死亡次数", "灵魂记忆")
                                if key in slot["facts"]},
                      "boss_progress": [{key: boss.get(key) for key in ("id", "name", "unlocked", "defeats")}
                                        for boss in slot["boss_progress"]]}
                     for slot in rows]
            partial = any("当前周目" not in slot["facts"] or any(boss["unlocked"] is None and boss["defeats"] is None
                                                              for boss in slot["boss_progress"])
                          for slot in slots)
            found[blob_id] = {"owner": owner, "slots": slots, "partial": partial}
    return found


def available(_tools_dir):
    return False


def read_event_state(_snapshot, _tools_dir):
    return None


def major_events(_before, _after):
    return []
