"""Current and archived Scholar of the First Sin progress."""

import re
from collections import OrderedDict

from dulwich.errors import NotGitRepository
from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo

from .save import read_save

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


def _snapshot(history, blob_id):
    # Live previews create a new temporary repository each time. Its ancestors
    # retain their original content hashes, so the decoded summaries are reusable.
    if blob_id in _SNAPSHOTS:
        _SNAPSHOTS.move_to_end(blob_id)
        return _SNAPSHOTS[blob_id]
    blob = history[blob_id]
    if not isinstance(blob, Blob):
        raise ValueError("该节点没有可读取的《黑暗之魂 2：原罪学者》存档。")
    slots = {slot["index"]: slot for slot in read_save(blob.data)}
    _SNAPSHOTS[blob_id] = slots
    if len(_SNAPSHOTS) > 128:
        _SNAPSHOTS.popitem(last=False)
    return slots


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
    pending = {row["id"] for row in older["boss_progress"] if row["unlocked"] is False}
    return [row["name"] for row in newer["boss_progress"] if row["unlocked"] is True and row["id"] in pending]


def _changes(older, newer):
    changes = []
    for label, after in {"游玩时长": newer["play_time"], **newer["facts"]}.items():
        before = older["play_time"] if label == "游玩时长" else older["facts"].get(label)
        if before is not None and after != before:
            changes.append({"label": label, "before": before, "after": after})
    if defeated := _new_bosses(older, newer):
        changes.append({"label": "新击败 Boss", "before": "无", "after": "、".join(defeated)})
    if (journey := older["facts"].get("当前周目")) is not None and journey == newer["facts"].get("当前周目"):
        previous = {row["id"] for row in older["world_progress"]["bonfires"] or [] if row["discovered"] is False}
        if fires := [row["name"] for row in newer["world_progress"]["bonfires"] or []
                     if row["discovered"] is True and row["id"] in previous]:
            changes.append({"label": "新点燃篝火", "before": "无", "after": "、".join(fires)})
    return changes


def _death_timeline(samples, history_complete):
    points = [(-1, "角色开始", 0)]
    seen = {}
    last_readable = None
    for position, slot in enumerate(samples):
        journey = slot["facts"].get("当前周目")
        deaths = slot["facts"].get("死亡次数")
        victories = {boss["name"] for boss in slot["boss_progress"] if boss["unlocked"] is True}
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
            slots = _snapshot(history, blob)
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
                    old = _snapshot(history, old_blob)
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
    return {"slots": result}


def available(_tools_dir):
    return False


def read_event_state(_snapshot, _tools_dir):
    return None


def major_events(_before, _after):
    return []
