"""一次备份、添加文件夹、回档。"""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from config import ManagedFolder, find_item, load, new_id, save
from event_backup import poll_event_backup
from fingerprint import fingerprint
from game_support import GameSupport
from store import commit_auto, commit_manual, create_line, fork_node, graph, init_repo, reset_to, worktree_has_changes
from sync import mirror


def repo_dir(root: Path, item_id: str) -> Path:
    return Path(root) / "repos" / item_id


def dir_nbytes(path: Path) -> int:
    path = Path(path)
    if not path.is_dir():
        return 0
    total = 0
    for p in path.rglob("*"):
        try:
            if p.is_file() and not p.is_symlink():
                total += p.stat().st_size
        except OSError:
            continue
    return total


def format_bytes(n: int) -> str:
    n = max(0, int(n))
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    if n < 1024 * 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    return f"{n / (1024 * 1024 * 1024):.1f} GB"


def _write_item(root: Path, item: ManagedFolder) -> None:
    cfg = load(root)
    for i, it in enumerate(cfg.items):
        if it.id == item.id:
            item.steam_app_id = it.steam_app_id
            cfg.items[i] = item
            save(root, cfg)
            return
    cfg.items.append(item)
    save(root, cfg)


def add_folder(root: Path, live_path: Path, name: str, steam_app_id: str = "") -> ManagedFolder:
    root = Path(root)
    live_path = Path(live_path).resolve()
    cfg = load(root)
    if steam_app_id:
        linked = next((it for it in cfg.items if it.steam_app_id == steam_app_id), None)
        if linked:
            return linked
        for it in cfg.items:
            if Path(it.path) == live_path:
                if it.steam_app_id:
                    raise ValueError(f"这个目录已由「{it.name}」跟踪，请为「{name}」选择自己的存档目录。")
                it.steam_app_id = steam_app_id
                save(root, cfg)
                return it
    item = ManagedFolder(
        id=new_id(), name=name or live_path.name, path=str(live_path), steam_app_id=steam_app_id,
    )
    init_repo(repo_dir(root, item.id))
    cfg.items.append(item)
    save(root, cfg)
    backup_once(root, item)
    # backup_once 会写回指纹，重新读
    cfg = load(root)
    found = find_item(cfg, item.id)
    return found if found else item


def remove_item(root: Path, item_id: str) -> None:
    """去掉管理项和备份历史。游戏原存档文件夹一律不删。"""
    root = Path(root).resolve()
    cfg = load(root)
    it = find_item(cfg, item_id)
    if not it:
        raise KeyError(item_id)
    repos = (root / "repos").resolve()
    repo = repo_dir(root, it.id).resolve()
    if repo.parent != repos or repo.name != it.id:
        raise ValueError("备份目录不合法")
    if repo.exists():
        shutil.rmtree(repo)
    cfg.items = [x for x in cfg.items if x.id != it.id]
    save(root, cfg)


def backup_once(root: Path, item: ManagedFolder, *, support: GameSupport | None = None) -> dict:
    live = Path(item.path)
    if item.paused:
        return {"skipped": True, "reason": "paused"}
    if not live.is_dir():
        return {"skipped": True, "reason": "missing"}
    try:
        fp = fingerprint(live)
    except OSError as e:
        return {"skipped": True, "reason": str(e)}
    repo = repo_dir(root, item.id)
    try:
        if support is not None and support.available(root / "tools"):
            result = poll_event_backup(root, repo, live, support, fp, item.last_fingerprint)
            if result is not None:
                if not result["skipped"]:
                    item.last_fingerprint = fp
                    _write_item(root, item)
                return result
        if fp == item.last_fingerprint:
            return {"skipped": True, "reason": "unchanged"}
        mirror(live, repo)
        if not worktree_has_changes(repo):
            item.last_fingerprint = fp
            _write_item(root, item)
            return {"skipped": True, "reason": "unchanged"}
        commit_auto(repo)
        item.last_fingerprint = fp
        _write_item(root, item)
        return {"skipped": False, "reason": "ok"}
    except OSError as e:
        return {"skipped": True, "reason": str(e)}


def save_now(root: Path, item: ManagedFolder, *, message: str | None = None, snapshot: Path | None = None) -> dict:
    """立刻把当前游戏目录存成一版，暂停自动备份时也能用。"""
    live = snapshot if snapshot is not None else Path(item.path)
    if not live.is_dir():
        return {"ok": False, "error": "找不到这个文件夹"}
    repo = repo_dir(root, item.id)
    try:
        mirror(live, repo)
        if message is None and not worktree_has_changes(repo):
            item.last_fingerprint = fingerprint(live)
            _write_item(root, item)
            return {"ok": True, "skipped": True, "reason": "unchanged"}
        stamp = datetime.now().strftime("%H:%M:%S")
        commit_manual(repo, message or f"手动保存 {stamp}")
        item.last_fingerprint = fingerprint(live)
        _write_item(root, item)
        return {"ok": True, "skipped": False, "reason": "ok"}
    except OSError as e:
        return {"ok": False, "error": str(e)}


def restore(root: Path, item: ManagedFolder, commit_id: str, fork: bool) -> None:
    backup_once(root, item)
    repo = repo_dir(root, item.id)
    cfg = load(root)
    fresh = find_item(cfg, item.id) or item
    if fork:
        g = graph(repo, hide_auto=False, current_line=fresh.current_line)
        tip = g["current_id"]
        if tip:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            create_line(repo, tip, f"换档前-{stamp}")
    reset_to(repo, commit_id, line=fresh.current_line)
    live = Path(fresh.path)
    mirror(repo, live)
    fresh.last_fingerprint = fingerprint(live)
    item.last_fingerprint = fresh.last_fingerprint
    item.current_line = fresh.current_line
    _write_item(root, fresh)


def fork_branch(root: Path, item: ManagedFolder, commit_id: str, name: str) -> str:
    """复制选中节点并切换到新分支。"""
    backup_once(root, item)
    cfg = load(root)
    fresh = find_item(cfg, item.id) or item
    repo = repo_dir(root, fresh.id)
    _cid, branch = fork_node(repo, commit_id, name)
    live = Path(fresh.path)
    mirror(repo, live)
    fresh.current_line = branch
    item.current_line = branch
    fresh.last_fingerprint = fingerprint(live)
    item.last_fingerprint = fresh.last_fingerprint
    _write_item(root, fresh)
    return branch
