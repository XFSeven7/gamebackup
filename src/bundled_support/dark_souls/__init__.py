"""Summarize a Dark Souls Remastered backup without opening the live save."""

import re
from functools import lru_cache
from pathlib import Path

from dulwich.errors import NotGitRepository
from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo

from config import load
from steam import _steam_root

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
    for label, after in {**slot["facts"], "游玩时长": slot["play_time"]}.items():
        before = old["play_time"] if label == "游玩时长" else old["facts"].get(label)
        if before is not None and before != after:
            changes.append({"label": label, "before": before, "after": after})
    journey = slot["facts"].get("当前周目")
    if journey is not None and journey == old["facts"].get("当前周目"):
        alive = {row["name"] for row in old["boss_progress"] or [] if not row["unlocked"]}
        defeated = [row["name"] for row in slot["boss_progress"] or []
                    if row["unlocked"] and row["name"] in alive]
        if defeated:
            changes.append({"label": "新击败 Boss", "before": "无", "after": "、".join(defeated)})
    return changes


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
        if old and (old["label"] != slot["label"] or old["seconds"] > slot["seconds"]):
            old = None
        result.append({**slot, "has_previous": old is not None, "changes": _changes(slot, old) if old else []})
    return {"slots": result, "achievements": steam_achievements(_steam_root(), account or _backup_account(repo))}


def available(_tools_dir):
    return False


def read_event_state(_snapshot, _tools_dir):
    return None


def major_events(_before, _after):
    return []
