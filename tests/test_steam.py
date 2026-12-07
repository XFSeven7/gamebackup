import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import vdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from steam import scan_installed_games, steam_game_icon, steam_display_name
from app import Api
from config import load
from scheduler import Scheduler


class SteamScanTest(unittest.TestCase):
    def test_localizes_known_steam_title_without_replacing_custom_name(self):
        self.assertEqual(steam_display_name("570940", "DARK SOULS™: REMASTERED"), "黑暗之魂：重制版")
        self.assertEqual(steam_display_name("570940", "No Death Run"), "No Death Run")
        self.assertEqual(steam_display_name("100", "Game"), "Game")

    def test_reads_small_cached_steam_game_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "appcache" / "librarycache" / "570940"
            cache.mkdir(parents=True)
            (cache / ("a" * 40 + ".jpg")).write_bytes(bytes.fromhex("ffd8ffe0"))
            self.assertEqual(steam_game_icon(root, "570940"), "data:image/jpeg;base64,/9j/4A==")
            self.assertEqual(steam_game_icon(root, "0"), "")
            self.assertEqual(steam_game_icon(root, ".."), "")

    def test_tracking_rejects_installation_and_other_games_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "backup"
            game_dir = Path(tmp) / "library" / "Game"
            game_dir.mkdir(parents=True)
            saves = game_dir / "SaveGames"
            saves.mkdir()
            (saves / "game.sav").write_bytes(b"progress")
            game = {"app_id": "100", "name": "Game", "path": str(game_dir)}
            other = Path(tmp) / "OtherGame" / "Saves"
            other.mkdir(parents=True)
            (other / "other.sav").write_bytes(b"other progress")
            other_game = {
                "app_id": "200", "name": "Other Game",
                "path": str(game_dir.parent / "OtherGame"), "save_path": str(other),
            }
            api = Api(Scheduler(root))

            with patch("app.ROOT", root), patch("app.scan_installed_games", return_value=[game, other_game]):
                for folder in (game_dir, game_dir.parent):
                    self.assertFalse(api.add_folder(str(folder), "Game", "100")["ok"])
                for folder in (other, other.parent):
                    rejected = api.add_folder(str(folder), "Game", "100")
                    self.assertFalse(rejected["ok"])
                    self.assertIn("Other Game", rejected["error"])
                self.assertEqual(load(root).items, [])
                self.assertTrue(api.add_folder(str(saves), "Game", "100")["ok"])

    def test_scans_multiple_libraries_and_skips_stale_or_broken_manifests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Steam"
            second = Path(tmp) / "Library With Spaces"
            legacy = Path(tmp) / "Legacy Library"
            for library in (root, second, legacy):
                (library / "steamapps").mkdir(parents=True)
            (root / "steamapps" / "libraryfolders.vdf").write_text(
                vdf.dumps({"libraryfolders": {"0": {"path": str(root)}, "1": {"path": str(second)}}},
                          pretty=True),
                encoding="utf-8-sig",
            )
            (root / "config").mkdir()
            (root / "config" / "libraryfolders.vdf").write_text(
                vdf.dumps({"LibraryFolders": {"2": str(legacy)}}, pretty=True), encoding="utf-8",
            )

            def make_manifest(library, app_id, name, installed=True):
                steamapps = library / "steamapps"
                folder = f"Game {app_id}"
                (steamapps / f"appmanifest_{app_id}.acf").write_text(
                    vdf.dumps({"AppState": {"appID": app_id, "name": name, "installdir": folder}},
                              pretty=True),
                    encoding="utf-8",
                )
                path = steamapps / "common" / folder
                if installed:
                    path.mkdir(parents=True)
                return str(path)

            first_path = make_manifest(root, "100", "Alpha")
            second_path = make_manifest(second, "200", '测试 "游戏"')
            legacy_path = make_manifest(legacy, "300", "Legacy")
            shared_first = make_manifest(root, "600", "Shared A")
            shared_second = make_manifest(root, "700", "Shared B")
            roaming = Path(tmp) / "Roaming"
            save_dirs = []
            for account, app_id, relative, location in (
                ("42", "100", "win64_save/slot.bin", root / "userdata" / "42" / "100" / "remote"),
                ("42", "200", "GameSave/slot.sav", roaming),
                ("42", "300", "save/slot.bin", root / "userdata" / "42" / "300" / "remote"),
                ("43", "300", "save/slot.bin", root / "userdata" / "43" / "300" / "remote"),
            ):
                file = location / relative
                file.parent.mkdir(parents=True)
                file.write_bytes(b"progress")
                save_dirs.append(str(file.parent))
                cache = root / "userdata" / account / app_id / "remotecache.vdf"
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(vdf.dumps({app_id: {relative: {"size": "8"}}}, pretty=True), encoding="utf-8")
            shared_file = roaming / "Shared" / "slot.sav"
            shared_file.parent.mkdir()
            shared_file.write_bytes(b"progress")
            for app_id in ("600", "700"):
                cache = root / "userdata" / "42" / app_id / "remotecache.vdf"
                cache.parent.mkdir()
                cache.write_text(
                    vdf.dumps({app_id: {"Shared/slot.sav": {"size": "8"}}}, pretty=True), encoding="utf-8",
                )
            make_manifest(second, "100", "Duplicate")
            make_manifest(second, "400", "Uninstalled", installed=False)
            make_manifest(legacy, "228980", "Steamworks Common Redistributables")
            (root / "steamapps" / "appmanifest_500.acf").write_text('"AppState"\n{', encoding="utf-8")

            with patch("steam._steam_root", return_value=root), patch.dict("os.environ", APPDATA=str(roaming)):
                games = scan_installed_games()
            self.assertEqual(games, [
                {"app_id": "100", "name": "Alpha", "path": first_path, "save_path": save_dirs[0]},
                {"app_id": "300", "name": "Legacy", "path": legacy_path, "save_path": ""},
                {"app_id": "600", "name": "Shared A", "path": shared_first, "save_path": ""},
                {"app_id": "700", "name": "Shared B", "path": shared_second, "save_path": ""},
                {"app_id": "200", "name": '测试 "游戏"', "path": second_path, "save_path": save_dirs[1]},
            ])

    def test_finds_dark_souls_iii_local_save_without_steam_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Steam"
            install_path = root / "steamapps" / "common" / "DARK SOULS III"
            install_path.mkdir(parents=True)
            (root / "steamapps" / "appmanifest_374320.acf").write_text(
                vdf.dumps({"AppState": {"appid": "374320", "name": "DARK SOULS III",
                                        "installdir": install_path.name}}), encoding="utf-8",
            )
            roaming = Path(tmp) / "Roaming"
            first = roaming / "DarkSoulsIII" / "011000010000002a"
            second = first.with_name("011000010000002b")
            first.mkdir(parents=True)
            second.mkdir()
            (second / "DS30000.sl2.bak").write_bytes(b"backup")

            with patch("steam._steam_root", return_value=root), patch.dict("os.environ", APPDATA=str(roaming)):
                self.assertEqual(scan_installed_games()[0]["save_path"], "")
                (first / "DS30000.sl2").write_bytes(b"progress")
                self.assertEqual(scan_installed_games()[0]["save_path"], str(first.resolve()))
                (second / "DS30000.sl2").write_bytes(b"other progress")
                self.assertEqual(scan_installed_games()[0]["save_path"], "")

    def test_finds_local_dark_souls_ii_saves_by_edition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Steam"
            steamapps = root / "steamapps"
            for app_id, name in (
                ("236430", "DARK SOULS II"),
                ("335300", "DARK SOULS II Scholar of the First Sin"),
            ):
                (steamapps / "common" / name).mkdir(parents=True)
                (steamapps / f"appmanifest_{app_id}.acf").write_text(
                    vdf.dumps({"AppState": {"appid": app_id, "name": name, "installdir": name}}),
                    encoding="utf-8",
                )

            roaming = Path(tmp) / "Roaming"
            save_root = roaming / "DarkSoulsII"
            original = save_root / "011000010000002a"
            scholar = save_root / "011000010000002b"
            original.mkdir(parents=True)
            scholar.mkdir()
            (save_root / "GraphicsConfig_SOFS.xml").write_text("<config />", encoding="utf-8")
            (scholar / "DS2SOFS0000.sl2.bak").write_bytes(b"backup")

            with patch("steam._steam_root", return_value=root), patch.dict("os.environ", APPDATA=str(roaming)):
                paths = {game["app_id"]: game["save_path"] for game in scan_installed_games()}
                self.assertEqual(paths, {"236430": "", "335300": ""})

                (original / "DARKSII0000.sl2").write_bytes(b"original progress")
                (scholar / "DS2SOFS0000.sl2").write_bytes(b"scholar progress")
                paths = {game["app_id"]: game["save_path"] for game in scan_installed_games()}
                self.assertEqual(paths, {"236430": str(original.resolve()), "335300": str(scholar.resolve())})

                (original / "DS2SOFS0000.sl2").write_bytes(b"another scholar save")
                paths = {game["app_id"]: game["save_path"] for game in scan_installed_games()}
                self.assertEqual(paths, {"236430": str(original.resolve()), "335300": ""})

    def test_no_steam_installation_returns_empty_list(self):
        with patch("steam._steam_root", return_value=None):
            self.assertEqual(scan_installed_games(), [])
