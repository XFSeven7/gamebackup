"""托盘 + 主窗口入口。"""

from __future__ import annotations

import ctypes
import inspect
import os
import shutil
import sys
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from functools import wraps
from hashlib import sha256
from pathlib import Path

from PIL import Image
from dulwich.object_store import iter_tree_contents
from dulwich.objects import S_ISGITLINK
from dulwich.repo import Repo
import webview
import pystray

from backup import add_folder, backup_once, dir_nbytes, fork_branch, format_bytes, remove_item as drop_managed, repo_dir, restore, save_now as do_save_now
from config import AppConfig, find_item, load, save
from fingerprint import folder_revision
from game_support import GameSupport, GameSupportRegistry
from npc_archive import NpcArchive
from paths import WEBVIEW2_HELP, ui_index, webview2_installed
from recap import build_recap, recap_html
from recap_generic import build_story as build_generic_story
from recap_image import render_long_image
from recap_story import story_html
from scheduler import Scheduler
from state_export import format_game_state
from steam import _steam_root, scan_installed_games, steam_display_name, steam_game_icon
from storage import backup_root, default_backup_root, lock_backup_instance, migrate_backup
from store import (
    add_tag, branch_exists, commit_manual, delete_line, delete_node as drop_node, filter_auto_nodes,
    graph, init_repo, latest_backup_time, put_note, reclaim_backup_space, rename_line,
    simplification_candidates, simplify_history,
)
from sync import mirror_exceeds_size
from updater import check_release, stage_release, start_installer

DEFAULT_ROOT = default_backup_root()
ROOT = backup_root(DEFAULT_ROOT)
UI = ui_index()
ICON_PATH = UI.with_name("gamebackup.ico")
APP_VERSION = "v1.1.35"
APP_TITLE = f"存档助手 {APP_VERSION}"
LARGE_SAVE_FOLDER_BYTES = 500 * 1024**2


def _icon_image() -> Image.Image:
    with Image.open(ICON_PATH, formats=["ICO"]) as icon:
        return icon.ico.getimage((64, 64)).convert("RGBA")


def _short_path(path: str, keep: int = 42) -> str:
    if len(path) <= keep:
        return path
    return path[:12] + "..." + path[-(keep - 15) :]


def _data_operation(method):
    @wraps(method)
    def run(self, *args, **kwargs):
        with self._scheduler.data_lock:
            return method(self, *args, **kwargs)
    return run


class Api:
    def __init__(self, scheduler: Scheduler, quit_app=None, exiting: threading.Event | None = None):
        self._scheduler = scheduler
        self._pause_all = False
        self._quit_app = quit_app
        self._exiting = exiting if exiting is not None else threading.Event()
        self._update_lock = threading.Lock()
        self._support_update_lock = threading.Lock()
        self._release = None
        self._update_work = None
        self._update_status = {"phase": "idle", "received": 0}
        self._recap_status = {"phase": "", "fraction": 0.0}
        self._boss_indexing: set[tuple[Path, str, str]] = set()
        self._boss_index_failed: dict[tuple[Path, str, str], set[str]] = {}
        self._npc_archive = NpcArchive(DEFAULT_ROOT.with_name(DEFAULT_ROOT.name + "-cache") / "dark-souls-npc",
                                       exiting=self._exiting)

    def npc_portraits(self, game="1") -> dict:
        return self._npc_archive.portraits(game)

    def download_npc_archive(self, game="1") -> dict:
        return self._npc_archive.download(game)

    def npc_dialogue(self, url) -> dict | None:
        return self._npc_archive.dialogue(url)

    def check_update(self) -> dict:
        if (self._quit_app is None or not getattr(sys, "frozen", False)
                or Path(sys.executable).name.lower() != "gamebackup.exe"):
            return {"error": "请使用正式发布的 Windows 版检查软件更新。"}
        with self._update_lock:
            ready = self._update_work is not None
            if not ready:
                try:
                    self._release = check_release(APP_VERSION)
                except (OSError, ValueError):
                    return {"error": "暂时无法检查更新，请稍后重试。"}
            release = self._release
            return {
                "current": APP_VERSION,
                "release": {"version": release.version, "notes": release.notes, "size": release.size}
                if release else None,
                "ready": ready,
            }

    def app_version(self) -> str:
        return APP_VERSION

    def update_progress(self) -> dict:
        return self._update_status

    def update_ready(self) -> None:
        signal = os.environ.pop("GAMEBACKUP_UPDATE_READY", None)
        if signal and getattr(sys, "frozen", False):
            ready = Path(signal)
            if (ready.name == "ready" and ready.parent.name.startswith(".gamebackup-update-")
                    and ready.parent.parent == Path(sys.executable).resolve().parent):
                ready.touch(exist_ok=False)

    def download_update(self) -> dict:
        if not self._update_lock.acquire(blocking=False):
            return {"ok": False, "error": "正在处理更新。"}
        work = None
        try:
            if not self._release or self._update_work:
                return {"ok": False, "error": "没有待下载的更新。"}
            install = Path(sys.executable).resolve().parent
            work = Path(tempfile.mkdtemp(prefix=".gamebackup-update-", dir=install))

            def report(phase, received):
                if self._exiting.is_set():
                    raise InterruptedError("应用已退出。")
                self._update_status = {"phase": phase, "received": received}

            report("downloading", 0)
            stage_release(self._release, work, report)
            self._update_work = work
            return {"ok": True}
        except Exception as error:
            if work:
                shutil.rmtree(work, ignore_errors=True)
            return {"ok": False, "error": f"无法准备更新。\n{error}"}
        finally:
            self._update_lock.release()

    def install_update(self) -> dict:
        with self._scheduler.data_lock, self._update_lock:
            work = self._update_work
            if work is None or self._exiting.is_set():
                return {"ok": False, "error": "没有可安装的更新。"}
            try:
                install = work.parent
                internal = install / "_internal"
                if internal.resolve() != internal or Path(sys._MEIPASS).resolve() != internal:
                    raise ValueError("当前应用目录不支持自动替换，请手动更新。")
                if any(path.resolve().is_relative_to(work) for path in (ROOT, DEFAULT_ROOT)):
                    return {"ok": False, "retry_install": True,
                            "error": "备份位置位于更新目录内，请先将备份迁移到其他目录。"}
                data_paths = (ROOT, DEFAULT_ROOT, *(Path(item.path) for item in load(ROOT).items))
                if any(path.resolve().is_relative_to(internal) for path in data_paths):
                    raise ValueError("程序组件目录内有备份或正在跟踪的存档，请将数据移出 _internal 后重试。")
                start_installer(install, work)
            except (OSError, ValueError) as error:
                self._update_work = None
                shutil.rmtree(work, ignore_errors=True)
                return {"ok": False, "error": f"无法启动安装。\n{error}"}
            self._update_work = None
        self._quit_app()
        return {"ok": True}

    def _discard_update(self):
        with self._update_lock:
            if self._update_work and not any(
                path.resolve().is_relative_to(self._update_work) for path in (ROOT, DEFAULT_ROOT)
            ):
                shutil.rmtree(self._update_work, ignore_errors=True)
                self._update_work = None

    @_data_operation
    def backup_location(self) -> dict:
        return {"path": str(ROOT)}

    def game_support(self) -> list[dict]:
        return self._scheduler.support.describe()

    def check_support_update(self) -> dict:
        scheduler = self._scheduler
        with self._support_update_lock:
            if self._exiting.is_set():
                return {"updated": [], "failed": []}
            try:
                packs, failed = scheduler.support.stage_updates()
                with scheduler.data_lock:
                    if not self._exiting.is_set() and scheduler.support.activate(packs):
                        scheduler.generation += 1
                        return {"updated": [pack.info() for pack in packs], "failed": failed}
            except (OSError, ValueError):
                return {"error": "暂时无法检查插件更新，请稍后重试。"}
            return {"updated": [], "failed": failed}

    @_data_operation
    def move_backup_location(self, path: str) -> dict:
        global ROOT
        try:
            destination = Path(path)
            if not destination.is_absolute():
                raise ValueError("请选择备份文件夹。")
            destination = destination.resolve()
            warning = migrate_backup(ROOT, destination, default_root=DEFAULT_ROOT)
        except (OSError, ValueError) as error:
            return {"ok": False, "error": f"迁移未完成，仍在使用原目录。\n{error}"}
        ROOT = destination
        self._scheduler.root = destination
        return {"ok": True, "path": str(destination), "warning": warning}

    @_data_operation
    def list_items(self) -> list[dict]:
        cfg = load(ROOT)
        steam_root = _steam_root() if cfg.items else None
        out = []
        for it in cfg.items:
            row = asdict(it)
            path = Path(it.path)
            support = self._scheduler.support.for_item(it)
            app_id = it.steam_app_id
            if not app_id and support:
                app_id = next(iter(support.steam_app_ids), "2584270" if support.id == "mortal_shell" else "")
            row["available"] = path.is_dir()
            row["summary_supported"] = support is not None
            row["display_name"] = support.name if support and it.name == path.name else steam_display_name(app_id, it.name)
            row["icon"] = steam_game_icon(steam_root, app_id)
            row["path_short"] = _short_path(it.path)
            repo = repo_dir(ROOT, it.id)
            nbytes = dir_nbytes(repo)
            row["size_bytes"] = nbytes
            row["size_text"] = format_bytes(nbytes)
            updated = latest_backup_time(repo)
            out.append(((updated is not None, updated or 0), row))
        out.sort(key=lambda entry: entry[0], reverse=True)
        return [row for _, row in out]

    def scan_steam_games(self) -> list[dict[str, str]]:
        games = scan_installed_games()
        steam_root = _steam_root() if games else None
        for game in games:
            game["display_name"] = steam_display_name(game["app_id"], game["name"])
            game["icon"] = steam_game_icon(steam_root, game["app_id"])
        return games

    def pick_folder(self, directory: str = "") -> str:
        wins = webview.windows
        if not wins:
            return ""
        result = wins[0].create_file_dialog(webview.FOLDER_DIALOG, directory=directory)
        if not result:
            return ""
        return str(result[0])

    @_data_operation
    def add_folder(self, path: str, name: str, steam_app_id: str = "", allow_large_folder: bool = False) -> dict:
        p = Path(path)
        if not path or not p.is_dir():
            return {"ok": False, "error": "找不到这个文件夹"}
        try:
            selected = p.resolve()
            if selected == Path(selected.anchor):
                return {"ok": False, "error": "不能选择盘符根目录，请选择实际存档所在的文件夹。"}
            backup_dir = ROOT.resolve()
            if selected.is_relative_to(backup_dir) or backup_dir.is_relative_to(selected):
                return {"ok": False, "error": "存档文件夹不能与备份目录重叠"}
            if steam_app_id:
                games = scan_installed_games()
                game = next((game for game in games if game["app_id"] == steam_app_id), None)
                if not game:
                    return {"ok": False, "error": "找不到这个 Steam 游戏，请刷新列表后重试"}
                if any(Path(entry["path"]).resolve().is_relative_to(selected) for entry in games):
                    return {"ok": False, "error": "选中的是游戏安装目录或其上级，请改选实际存档所在的文件夹"}
                for other in games:
                    if other["app_id"] == steam_app_id or not other.get("save_path"):
                        continue
                    other_save = Path(other["save_path"])
                    if selected.is_relative_to(other_save) or other_save.is_relative_to(selected):
                        return {"ok": False, "error": f"所选目录与「{other['name']}」的存档重叠，请重新选择。"}
            if allow_large_folder is not True:
                try:
                    if mirror_exceeds_size(selected, LARGE_SAVE_FOLDER_BYTES):
                        return {"ok": False, "confirm_large_folder": str(selected)}
                except (OSError, RuntimeError):
                    return {"ok": False, "error": "无法检查存档文件夹的大小，请检查目录权限或选择其他文件夹。"}
            item = add_folder(ROOT, selected, name.strip() or p.name, steam_app_id)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "item": asdict(item)}

    @_data_operation
    def open_item_folder(self, item_id: str) -> dict:
        item = find_item(load(ROOT), item_id)
        if not item:
            return {"ok": False, "error": "没有找到这份存档"}
        folder = Path(item.path)
        if not folder.is_dir():
            return {"ok": False, "error": "找不到这个存档文件夹"}
        try:
            os.startfile(folder)
        except OSError as e:
            return {"ok": False, "error": f"无法打开存档文件夹\n{e}"}
        return {"ok": True}

    @_data_operation
    def rename_item(self, item_id: str, name: str) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        it.name = name.strip() or it.name
        save(ROOT, cfg)
        return {"ok": True}

    def recap_progress(self) -> dict:
        return dict(self._recap_status)

    def _report_recap(self, fraction: float, phase: str) -> None:
        self._recap_status = {"phase": phase, "fraction": round(min(1.0, max(0.0, fraction)), 3)}

    def game_recap(self, item_id: str, target: str | None = None, slot_index: int | None = None) -> dict:
        """以所选存档为终点生成游戏总结。"""
        self._report_recap(0.0, "读取所选存档")
        with self._scheduler.data_lock:
            item = find_item(load(ROOT), item_id)
            if item is None:
                return {"ok": False, "error": "没有找到这份存档"}
            repo = repo_dir(ROOT, item.id)
            has_history = (repo / ".git").is_dir()
            try:
                history = graph(repo, hide_auto=False, current_line=item.current_line) if has_history else {
                    "nodes": [], "current_id": "",
                }
                by_id = {node["id"]: node for node in history["nodes"]}
                commit_id = history["current_id"] if target in (None, "live") else target
                if target != "live" and commit_id not in by_id:
                    return {"ok": False, "error": "找不到选中的备份，请刷新后重试。"}
                ancestors = set()
                pending = [commit_id] if commit_id in by_id else []
                while pending:
                    node_id = pending.pop()
                    if node_id in ancestors or node_id not in by_id:
                        continue
                    ancestors.add(node_id)
                    pending.extend(by_id[node_id]["parents"])
                nodes = [node for node in history["nodes"] if node["id"] in ancestors]
                support = self._scheduler.support.for_item(item)
                repo_bytes = dir_nbytes(repo)
                if target == "live":
                    with self._live_snapshot(item) as (snapshot, live_id, _):
                        live_node = {"id": live_id, "time": int(datetime.now().timestamp())}
                        return self._render_recap(item, support, snapshot, repo, nodes, live_node,
                                                  repo_bytes, "游戏当前存档", slot_index)
                node = by_id[commit_id]
                stamp = datetime.fromtimestamp(node["time"]).strftime("%Y-%m-%d %H:%M:%S")
                source = f"{'当前备份' if commit_id == history['current_id'] else '历史备份'} · {stamp}"
                return self._render_recap(item, support, repo, repo, nodes, node, repo_bytes, source, slot_index)
            except (OSError, ValueError, KeyError) as error:
                return {"ok": False, "error": f"读取所选存档失败：{error}"}

    def _render_recap(self, item, support, snapshot, repo, nodes, endpoint, repo_bytes, source, slot_index):
        name = support.name if support else item.name
        app_id = item.steam_app_id or (next(iter(support.steam_app_ids), "") if support else "")
        icon = steam_game_icon(_steam_root(), app_id)
        story = None
        summary = None
        if support is not None:
            frames = [endpoint, *({**node, "time": min(node["time"], endpoint["time"])}
                                  for node in nodes if node["id"] != endpoint["id"])]
            builder = getattr(support.module, "build_story", None)
            parameters = inspect.signature(builder).parameters if builder is not None else {}
            if "endpoint" in parameters and (slot_index is None or "slot_index" in parameters):
                index = support.module.load_index(repo, cache_version=support.version)
                options = {"slot_index": slot_index} if "slot_index" in parameters else {}
                story = builder(snapshot, frames, index, progress=self._report_recap,
                                endpoint=endpoint["id"], **options)
            else:
                story = build_generic_story(support, snapshot, frames, ROOT / "tools", name,
                                            progress=self._report_recap, endpoint=endpoint["id"], slot_index=slot_index)
            if story is None:
                summary = support.module.summarize(snapshot, endpoint["id"], ROOT / "tools")
                if slot_index is not None:
                    slots = [slot for slot in summary.get("slots") or [] if slot.get("index") == slot_index]
                    if not slots:
                        return {"ok": False, "error": f"这份存档里读不到存档槽 {slot_index + 1}。请重新选择槽位。"}
                    summary = {**summary, "slots": slots}
        self._report_recap(0.97, "生成页面")
        if story is not None:
            receipt = {"backups": len(nodes), "repo_size": format_bytes(repo_bytes), "source": source,
                       "generated_at": datetime.now().strftime("%Y-%m-%d"), "icon": icon}
            if slot_index is not None:
                receipt["slot"] = str(slot_index + 1)
            return {"ok": True, "html": story_html(story, receipt), "name": f"{name} {story['character']}"}
        with Repo(str(snapshot)) as history_repo:
            tree = history_repo[endpoint["id"].encode("ascii")].tree
            save_bytes = sum(history_repo[entry.sha].raw_length()
                             for entry in iter_tree_contents(history_repo.object_store, tree)
                             if not S_ISGITLINK(entry.mode))
        recap = build_recap(name, nodes, repo_bytes, save_bytes, format_bytes, summary, source, datetime.now())
        recap["icon"] = icon
        recap["summary_available"] = support is not None
        return {"ok": True, "html": recap_html(recap), "name": name}

    def save_game_recap(self, html: str, name: str) -> dict:
        if not webview.windows:
            return {"ok": False, "error": "找不到存档助手窗口。"}
        safe = "".join(c for c in name if c not in '\/:*?"<>|').strip() or "游戏"
        selection = webview.windows[0].create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=f"{safe} 游戏总结.html",
            file_types=("网页文件 (*.html)",),
        )
        if not selection:
            return {"ok": True, "cancelled": True}
        path = Path(selection if isinstance(selection, str) else selection[0])
        try:
            path.write_text(html, encoding="utf-8")
        except OSError as error:
            return {"ok": False, "error": f"无法保存文件：{error}"}
        return {"ok": True, "name": path.name}

    def save_game_recap_image(self, html: str, name: str) -> dict:
        if not webview.windows:
            return {"ok": False, "error": "找不到存档助手窗口。"}
        safe = "".join(c for c in name if c not in '\/:*?"<>|').strip() or "游戏"
        selection = webview.windows[0].create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=f"{safe} 游戏总结.png",
            file_types=("PNG 图片 (*.png)",),
        )
        if not selection:
            return {"ok": True, "cancelled": True}
        path = Path(selection if isinstance(selection, str) else selection[0])
        try:
            render_long_image(html, path)
        except (OSError, RuntimeError) as error:
            return {"ok": False, "error": str(error)}
        return {"ok": True, "name": path.name}

    @_data_operation
    def remove_item(self, item_id: str) -> dict:
        try:
            drop_managed(ROOT, item_id)
            return {"ok": True}
        except KeyError:
            return {"ok": False, "error": "没有找到这份存档"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @_data_operation
    def graph(self, item_id: str, hide_auto: bool) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        repo = repo_dir(ROOT, it.id)
        if not (repo / ".git").exists():
            return {"ok": False, "error": "这份存档还没备份过"}
        support = self._scheduler.support.for_item(it)
        indexed = support is not None and support.has_index
        g = graph(repo, hide_auto=bool(hide_auto) and not indexed, current_line=it.current_line)
        if indexed:
            g["boss_indexing"] = self._index_boss_nodes(repo, g["nodes"], support)
            g = filter_auto_nodes(g, bool(hide_auto))
        g["ok"] = True
        g["item_name"] = it.name
        g["summary_supported"] = support is not None
        g["boss_progress_supported"] = indexed
        if support is not None:
            g["support_version"] = support.version
            g["support_layout"] = support.layout
        return g

    def _index_boss_nodes(self, repo: Path, nodes: list[dict], support: GameSupport,
                          *, for_simplification: bool = False) -> bool:
        key = (repo, support.id, support.version)
        index = support.module.load_index(repo, cache_version=support.version)
        missing = support.module.annotate_nodes(repo, nodes, index)
        if key in self._boss_indexing:
            return True
        tools_dir = ROOT / "tools"
        pending = missing - self._boss_index_failed.get(key, set())
        if not pending or not support.index_available(tools_dir) or self._exiting.is_set():
            if for_simplification and missing and not any(node.get("progress_unverified") for node in nodes):
                raise ValueError("部分进度无法识别，请更新游戏解析包后重试。")
            return False
        self._boss_indexing.add(key)
        threading.Thread(target=self._scan_boss_nodes, args=(key, tools_dir, pending, support), daemon=True).start()
        return True

    def _scan_boss_nodes(self, key, tools_dir: Path, missing: set[str], support: GameSupport) -> None:
        repo, _, version = key
        decoded = {}
        try:
            decoded = support.module.scan_index(repo, tools_dir, missing, self._exiting.is_set)
        except (OSError, ValueError):
            pass
        finally:
            with self._scheduler.data_lock:
                if decoded and ROOT == tools_dir.parent and (repo / ".git").is_dir():
                    try:
                        index = support.module.load_index(repo, cache_version=version)
                        index.update(decoded)
                        support.module.save_index(repo, index, cache_version=version)
                    except OSError:
                        decoded = {}
                self._boss_index_failed.setdefault(key, set()).update(missing - decoded.keys())
                self._boss_indexing.discard(key)
                self._scheduler.generation += 1

    @_data_operation
    def node_summary(self, item_id: str, commit_id: str) -> dict:
        it = find_item(load(ROOT), item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        support = self._scheduler.support.for_item(it)
        if support is None:
            return {"ok": False, "error": "这个游戏暂不支持存档摘要"}
        repo = repo_dir(ROOT, it.id)
        try:
            summary = support.module.summarize(repo, commit_id, ROOT / "tools")
            self._add_boss_journeys(support, repo, repo, commit_id.lower(), summary)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, **summary, "support_layout": support.layout}

    @_data_operation
    def live_summary(self, item_id: str) -> dict:
        item = find_item(load(ROOT), item_id)
        if item is None:
            return {"ok": False, "error": "没有找到这份存档"}
        support = self._scheduler.support.for_item(item)
        if support is None:
            return {"ok": False, "error": "这个游戏暂不支持存档摘要"}
        try:
            with self._live_snapshot(item) as (snapshot, commit_id, revision):
                summary = support.module.summarize(snapshot, commit_id, ROOT / "tools")
                self._add_boss_journeys(support, snapshot, repo_dir(ROOT, item.id), commit_id, summary)
            return {"ok": True, **summary, "support_layout": support.layout, "game_name": support.name,
                    "revision": revision if self.live_summary_is_current(item_id, revision) else None}
        except (OSError, ValueError) as error:
            return {"ok": False, "error": str(error)}

    @contextmanager
    def _live_snapshot(self, item):
        live = Path(item.path)
        if not live.is_dir():
            raise ValueError("找不到游戏当前的存档文件夹")
        revision = folder_revision(live)
        with tempfile.TemporaryDirectory(prefix="gamebackup-live-") as directory:
            scratch = Path(directory)
            snapshot = repo_dir(scratch, item.id)
            shutil.copytree(live, snapshot, ignore=shutil.ignore_patterns(".git"), symlinks=True)
            if folder_revision(live) != revision:
                raise ValueError("游戏正在写入存档，请稍后刷新。")
            save(scratch, AppConfig(items=[item]))
            init_repo(snapshot)
            backup = repo_dir(ROOT, item.id)
            if (backup / ".git").is_dir():
                with Repo(str(backup)) as history, Repo(str(snapshot)) as temporary:
                    if b"HEAD" in history.refs:
                        temporary.object_store.add_alternate_path(history.object_store.path)
                        temporary.refs[b"refs/heads/main"] = history.head()
            yield snapshot, commit_manual(snapshot, "读取游戏当前存档"), revision

    def _add_boss_journeys(self, support, repo, index_repo, commit_id, summary):
        if attach := getattr(support.module, "attach_boss_journeys", None):
            index = support.module.load_index(index_repo, cache_version=support.version)
            attach(repo, commit_id, summary, index)

    @_data_operation
    def mark_boss_arrival(self, item_id: str, slot_index: int, journey: int, boss: str) -> dict:
        item = find_item(load(ROOT), item_id)
        support = self._scheduler.support.for_item(item) if item else None
        mark = getattr(support.module, "mark_boss_arrival", None) if support else None
        if mark is None:
            return {"ok": False, "error": "这份存档暂不支持记录挑战起点。"}
        try:
            live = Path(item.path)
            revision = folder_revision(live)
            with tempfile.TemporaryDirectory(prefix="gamebackup-boss-") as directory:
                snapshot = Path(directory) / "save"
                shutil.copytree(live, snapshot, ignore=shutil.ignore_patterns(".git"))
                if folder_revision(live) != revision:
                    return {"ok": False, "error": "游戏正在写入存档，请稍后重试。"}
                message = mark(snapshot, slot_index, journey, boss)
                result = do_save_now(ROOT, item, message=message, snapshot=snapshot)
            if result["ok"]:
                self._scheduler.generation += 1
            return result
        except (OSError, ValueError) as error:
            return {"ok": False, "error": str(error)}

    def live_summary_is_current(self, item_id: str, revision: str) -> bool:
        try:
            item = find_item(load(ROOT), item_id)
            return item is not None and folder_revision(Path(item.path)) == revision
        except (OSError, ValueError):
            return False

    def export_game_state(self, item_id: str, slot_index: int) -> dict:
        summary = self.live_summary(item_id)
        if not summary["ok"]:
            return summary
        if not summary["revision"]:
            return {"ok": False, "error": "读取期间游戏存档发生变化，请稍后重试。"}
        try:
            captured_at = datetime.now().astimezone().isoformat(timespec="seconds")
            text = format_game_state(summary["game_name"], summary, slot_index, captured_at)
        except ValueError as error:
            return {"ok": False, "error": str(error)}
        return {"ok": True, "text": text}

    def save_game_state_export(self, text: str) -> dict:
        if not webview.windows:
            return {"ok": False, "error": "找不到存档助手窗口。"}
        selection = webview.windows[0].create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename="游戏当前状态.md",
            file_types=("Markdown 文件 (*.md)",),
        )
        if not selection:
            return {"ok": True, "cancelled": True}
        path = Path(selection if isinstance(selection, str) else selection[0])
        try:
            path.write_text(text, encoding="utf-8")
        except OSError as error:
            return {"ok": False, "error": f"无法保存文件：{error}"}
        return {"ok": True, "name": path.name}

    @_data_operation
    def restore(self, item_id: str, commit_id: str, fork: bool) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        try:
            restore(ROOT, it, commit_id, fork=bool(fork))
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @_data_operation
    def create_line(self, item_id: str, commit_id: str, name: str) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        name = name.strip() or ("新进度")
        try:
            fork_branch(ROOT, it, commit_id, name)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @_data_operation
    def tag(self, item_id: str, commit_id: str, name: str) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        name = name.strip()
        if not name:
            return {"ok": False, "error": "请起个名字"}
        try:
            add_tag(repo_dir(ROOT, it.id), commit_id, name)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @_data_operation
    def set_note(self, item_id: str, commit_id: str, text: str) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        try:
            put_note(repo_dir(ROOT, it.id), commit_id, text)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @_data_operation
    def rename_line(self, item_id: str, old: str, new: str) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        new = new.strip()
        if not new:
            return {"ok": False, "error": "请输入名字"}
        try:
            rename_line(repo_dir(ROOT, it.id), old, new)
            if it.current_line == old:
                it.current_line = new
                save(ROOT, cfg)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @_data_operation
    def delete_line(self, item_id: str, name: str) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        try:
            delete_line(repo_dir(ROOT, it.id), name)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    @_data_operation
    def delete_node(self, item_id: str, commit_id: str) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        try:
            drop_node(repo_dir(ROOT, it.id), commit_id)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        if not branch_exists(repo_dir(ROOT, it.id), it.current_line):
            it.current_line = "main"
            save(ROOT, cfg)
        return {"ok": True}

    @_data_operation
    def simplify_graph(self, item_id: str, expected_plan: str | None = None) -> dict:
        item = find_item(load(ROOT), item_id)
        if not item:
            return {"ok": False, "error": "没有找到这份存档"}
        path = repo_dir(ROOT, item.id)
        try:
            history = graph(path, hide_auto=False, current_line=item.current_line)
            support = self._scheduler.support.for_item(item)
            if support and support.has_index and self._index_boss_nodes(
                path, history["nodes"], support, for_simplification=True,
            ):
                return {"ok": False, "error": "正在识别存档进展，完成后再简化分支。"}
            candidates = simplification_candidates(history)
            refs = sorted(f"{line['name']} {line['tip']}" for line in history["lines"])
            plan = sha256("\n".join([history["current_id"], *refs, *sorted(candidates)]).encode("utf-8")).hexdigest()
            if expected_plan is None:
                return {"ok": True, "count": len(candidates), "plan": plan,
                        "reclaimable": bool(candidates) or reclaim_backup_space(path, dry_run=True),
                        "unverified": any(node.get("progress_unverified") for node in history["nodes"])}
            if expected_plan != plan:
                return {"ok": False, "error": "分支历史已变化，请重新预览。"}
            if candidates:
                simplify_history(path, history, candidates)
            before = dir_nbytes(path)
            warning = None
            try:
                reclaim_backup_space(path)
            except Exception:
                warning = "空间未能完全回收，可以再次点击「简化分支」重试。"
            reclaimed = max(0, before - dir_nbytes(path))
            self._scheduler.generation += 1
            return {"ok": True, "count": len(candidates), "reclaimed_bytes": reclaimed, "warning": warning}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    @_data_operation
    def pause_item(self, item_id: str, paused: bool) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        it.paused = bool(paused)
        save(ROOT, cfg)
        return {"ok": True}

    def pause_all(self, paused: bool) -> dict:
        self._pause_all = bool(paused)
        self._scheduler.set_pause_all(self._pause_all)
        return {"ok": True, "paused": self._pause_all}

    @_data_operation
    def backup_now(self, item_id: str) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        return {"ok": True, **backup_once(ROOT, it)}

    @_data_operation
    def save_now(self, item_id: str) -> dict:
        cfg = load(ROOT)
        it = find_item(cfg, item_id)
        if not it:
            return {"ok": False, "error": "没有找到这份存档"}
        return do_save_now(ROOT, it)

    def graph_rev(self) -> dict:
        return {"rev": self._scheduler.generation}


def main() -> None:
    if not webview2_installed():
        ctypes.windll.user32.MessageBoxW(None, WEBVIEW2_HELP, APP_TITLE, 0x10)
        return
    global ROOT
    with lock_backup_instance(DEFAULT_ROOT):
        ROOT = backup_root(DEFAULT_ROOT)
        if ROOT != DEFAULT_ROOT and not ROOT.is_dir():
            raise ValueError(f"备份目录暂不可用，请连接存放备份的磁盘后重试。\n{ROOT}")
        _run_app()


def _refresh_game_support(api: Api, exiting: threading.Event) -> None:
    while not exiting.is_set():
        api.check_support_update()
        exiting.wait(6 * 60 * 60)


def _run_app() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    support_dir = DEFAULT_ROOT.with_name(DEFAULT_ROOT.name + "-support")
    scheduler = Scheduler(ROOT, support=GameSupportRegistry(support_dir))
    exiting = threading.Event()
    scheduler.start()

    def quit_app(_icon=None, _item=None):
        if not exiting.is_set():
            exiting.set()
            window.destroy()

    api = Api(scheduler, quit_app, exiting)
    threading.Thread(target=_refresh_game_support, args=(api, exiting), daemon=True).start()
    window = webview.create_window(APP_TITLE, str(UI), js_api=api, width=1100, height=720)

    def on_window_closing(sender, event):
        if not exiting.is_set() and event.CloseReason.ToString() == "UserClosing":
            event.Cancel = True
            sender.Hide()

    def bind_window_closing(window):
        window.native.FormClosing += on_window_closing

    window.events.before_show += bind_window_closing

    def show_window(_icon, _item):
        if not exiting.is_set():
            window.show()
            window.restore()

    menu = pystray.Menu(
        pystray.MenuItem("打开窗口", show_window, default=True),
        pystray.MenuItem("暂停自动备份", lambda _i, _j: api.pause_all(True)),
        pystray.MenuItem("继续自动备份", lambda _i, _j: api.pause_all(False)),
        pystray.MenuItem("退出", quit_app),
    )
    icon = pystray.Icon("gamebackup", _icon_image(), APP_TITLE, menu)
    tray_thread = threading.Thread(target=icon.run, daemon=True)
    tray_thread.start()

    try:
        webview.start(icon=str(ICON_PATH))
    finally:
        exiting.set()
        scheduler.stop()
        icon.stop()
        tray_thread.join(timeout=5)
        api._discard_update()


if __name__ == "__main__":
    main()
