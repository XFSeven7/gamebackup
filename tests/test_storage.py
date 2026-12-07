import sys
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from backup import add_folder, repo_dir
from app import Api
from config import AppConfig, ManagedFolder, load, save
from scheduler import Scheduler
from storage import backup_root, lock_backup_instance, migrate_backup
from store import add_tag, graph, init_repo
from dulwich import porcelain
from dulwich.repo import Repo


class BackupLocationTest(unittest.TestCase):
    def test_add_folder_rejects_drive_root_before_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "backup"
            drive_root = Path(Path(directory).anchor)
            api = Api(Scheduler(root))
            with patch("app.ROOT", root), patch("app.add_folder") as create:
                for app_id, confirmed in (("", False), ("374320", True)):
                    result = api.add_folder(str(drive_root), "Game", app_id, confirmed)
                    self.assertFalse(result["ok"])
                    self.assertIn("根目录", result["error"])
                create.assert_not_called()

    def test_add_folder_requests_confirmation_before_backing_up_large_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "backup"
            live = Path(directory) / "live"
            nested = live / "slot"
            nested.mkdir(parents=True)
            (live / "profile.sav").write_bytes(b"abcd")
            (nested / "slot.sav").write_bytes(b"1234")
            api = Api(Scheduler(root))
            with patch("app.ROOT", root), patch("app.LARGE_SAVE_FOLDER_BYTES", 7):
                result = api.add_folder(str(live), "Game")
                self.assertFalse(result["ok"])
                self.assertEqual(result["confirm_large_folder"], str(live.resolve()))
                self.assertFalse(root.exists())
                self.assertTrue(api.add_folder(str(live), "Game", "", True)["ok"])
            self.assertEqual(len(load(root).items), 1)

            exact_root = Path(directory) / "exact"
            with patch("app.ROOT", exact_root), patch("app.LARGE_SAVE_FOLDER_BYTES", 8):
                self.assertTrue(api.add_folder(str(live), "Game")["ok"])

    def test_my_games_sorts_by_latest_backup_across_branches(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ids = ["first", "missing", "second", "tied"]
            save(root, AppConfig(items=[ManagedFolder(id=item_id, name=item_id, path=str(root / item_id))
                                        for item_id in ids]))

            def commit_at(item_id, timestamp):
                repo = repo_dir(root, item_id)
                return porcelain.commit(str(repo), message=b"backup", author=b"test <test@local>",
                                        commit_timestamp=timestamp)

            for item_id, timestamp in (("first", 100), ("second", 200), ("tied", 200)):
                init_repo(repo_dir(root, item_id))
                commit_at(item_id, timestamp)

            api = Api(Scheduler(root))
            with patch("app.ROOT", root), patch("app._steam_root", return_value=None):
                self.assertEqual([row["id"] for row in api.list_items()], ["second", "tied", "first", "missing"])
                with Repo(str(repo_dir(root, "first"))) as repo:
                    previous = repo.refs[b"refs/heads/main"]
                    repo.refs[b"refs/heads/another"] = commit_at("first", 300)
                    repo.refs[b"refs/heads/main"] = previous
                self.assertEqual([row["id"] for row in api.list_items()], ["first", "second", "tied", "missing"])

    def test_live_summary_reads_unbacked_save_without_changing_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "backup"
            live = Path(directory) / "live"
            live.mkdir()
            save_file = live / "game.sav"
            save_file.write_bytes(b"backed up")
            item = add_folder(root, live, "Game")
            repo = repo_dir(root, item.id)
            history = graph(repo, hide_auto=False, current_line="main")
            save_file.write_bytes(b"new live progress")

            def summarize(snapshot, commit_id, _):
                self.assertNotEqual(snapshot, repo)
                with Repo(str(snapshot)) as repository:
                    commit = repository[commit_id.encode("ascii")]
                    self.assertEqual(commit.parents, [history["current_id"].encode("ascii")])
                    blob = repository[repository[commit.tree][b"game.sav"][1]]
                    return {"slots": [{"index": 0, "label": "Player", "goal": blob.data.decode()}]}

            api = Api(Scheduler(root))
            support = SimpleNamespace(name="Game", module=SimpleNamespace(summarize=summarize), layout={})
            with patch("app.ROOT", root), patch.object(api._scheduler.support, "for_item", return_value=support):
                result = api.live_summary(item.id)
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["slots"][0]["goal"], "new live progress")
                self.assertTrue(api.live_summary_is_current(item.id, result["revision"]))
                save_file.write_bytes(b"newer live progress")
                self.assertFalse(api.live_summary_is_current(item.id, result["revision"]))
                exported = api.export_game_state(item.id, 0)
                self.assertTrue(exported["ok"], exported)
                self.assertIn("当前目标：newer live progress", exported["text"])
                self.assertNotIn("backed up", exported["text"])
            self.assertEqual(graph(repo, hide_auto=False, current_line="main"), history)

    def test_state_export_saves_utf8_to_selected_markdown_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "游戏状态.md"
            api = Api(Scheduler(Path(directory)))
            text = "# 游戏状态\n\n- 长剑 +10\n"
            window = SimpleNamespace(create_file_dialog=lambda *args, **kwargs: (str(path),))
            with patch("app.webview.windows", [window]):
                self.assertEqual(api.save_game_state_export(text), {"ok": True, "name": path.name})
            self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_moves_history_and_tools_and_preserves_live_saves(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            source = base / "old"
            target = base / "new"
            target.mkdir()
            live = base / "live"
            live.mkdir()
            save_file = live / "game.sav"
            save_file.write_bytes(b"progress")
            item = add_folder(source, live, "Game")
            repo = repo_dir(source, item.id)
            history = graph(repo, hide_auto=False, current_line="main")
            add_tag(repo, history["current_id"], "checkpoint")
            history = graph(repo, hide_auto=False, current_line="main")
            (source / "tools").mkdir()
            (source / "tools" / "catalog.tsv").write_bytes(b"catalog")

            self.assertIsNone(migrate_backup(source, target, default_root=source))

            self.assertEqual(backup_root(source), target)
            self.assertFalse(source.exists())
            self.assertEqual(save_file.read_bytes(), b"progress")
            self.assertEqual(load(target).items, [item])
            self.assertEqual((target / "tools" / "catalog.tsv").read_bytes(), b"catalog")
            self.assertEqual(graph(repo_dir(target, item.id), False, "main"), history)

            self.assertIsNone(migrate_backup(target, source, default_root=source))
            self.assertEqual(backup_root(source), source)
            self.assertFalse(target.exists())
            self.assertEqual(load(source).items, [item])

    def test_migration_rejects_nonempty_destination_and_live_save(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            source = base / "old"
            target = base / "new"
            target.mkdir()
            extra = target / "keep.txt"
            extra.write_text("keep", encoding="utf-8")
            live = base / "live"
            live.mkdir()
            add_folder(source, live, "Game")
            nested = live / "new"
            nested.mkdir()

            for destination in (target, nested, source / "new"):
                with self.assertRaises(ValueError):
                    migrate_backup(source, destination, default_root=source)
            self.assertEqual(extra.read_text(encoding="utf-8"), "keep")
            self.assertEqual(backup_root(source), source)
            self.assertTrue(source.is_dir())

    def test_location_write_failure_keeps_source_and_allows_retry(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            source = base / "old"
            target = base / "new"
            source.mkdir()
            target.mkdir()
            (source / "backup.bin").write_bytes(b"old")

            with patch("storage._write_location", side_effect=OSError("write failed")):
                with self.assertRaises(OSError):
                    migrate_backup(source, target, default_root=source)

            self.assertEqual(backup_root(source), source)
            self.assertEqual((source / "backup.bin").read_bytes(), b"old")
            self.assertEqual(list(target.iterdir()), [])
            self.assertIsNone(migrate_backup(source, target, default_root=source))
            self.assertEqual((target / "backup.bin").read_bytes(), b"old")

    def test_corrupt_copy_leaves_the_original_backup_active(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "old"
            target = Path(d) / "new"
            source.mkdir()
            target.mkdir()
            (source / "backup.bin").write_bytes(b"original")
            copytree = shutil.copytree

            def corrupt_copy(src, dst, **kwargs):
                copytree(src, dst, **kwargs)
                (dst / "backup.bin").write_bytes(b"modified")

            with patch("storage.shutil.copytree", side_effect=corrupt_copy):
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    migrate_backup(source, target, default_root=source)

            self.assertEqual(backup_root(source), source)
            self.assertEqual((source / "backup.bin").read_bytes(), b"original")
            self.assertEqual(list(target.iterdir()), [])

    def test_scheduler_continues_backing_up_to_moved_location(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            source = base / "old"
            target = base / "new"
            live = base / "live"
            live.mkdir()
            save_file = live / "game.sav"
            save_file.write_bytes(b"first")
            item = add_folder(source, live, "Game")
            scheduler = Scheduler(source)
            try:
                with patch("app.ROOT", source), patch("app.DEFAULT_ROOT", source):
                    self.assertTrue(Api(scheduler).move_backup_location(str(target))["ok"])
                    save_file.write_bytes(b"second")
                    scheduler._run()
                self.assertEqual((repo_dir(target, item.id) / save_file.name).read_bytes(), b"second")
                self.assertEqual(len(graph(repo_dir(target, item.id), False, "main")["nodes"]), 2)
                self.assertFalse(source.exists())
            finally:
                scheduler.stop()

    def test_two_instances_cannot_share_location_settings(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "gamebackup"
            with lock_backup_instance(root), self.assertRaises(ValueError):
                with lock_backup_instance(root):
                    self.fail("second instance acquired the lock")
            with lock_backup_instance(root):
                pass
