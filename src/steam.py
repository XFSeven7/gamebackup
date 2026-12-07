"""读取本机 Steam 库和已安装应用的清单。"""

from __future__ import annotations

import os
import re
import winreg
from base64 import b64encode
from collections import Counter
from pathlib import Path

import vdf


_DISPLAY_NAMES = {
    "335300": ("Dark Souls II: Scholar of the First Sin", "黑暗之魂 2：原罪学者"),
    "374320": ("Dark Souls III", "黑暗之魂 3"),
    "570940": ("Dark Souls: Remastered", "黑暗之魂：重制版"),
    "814380": ("Sekiro: Shadows Die Twice", "只狼：影逝二度"),
    "1245620": ("Elden Ring", "艾尔登法环"),
    "1340990": ("Rise of the Ronin", "浪人崛起"),
    "2246340": ("Monster Hunter Wilds", "怪物猎人：荒野"),
    "2584270": ("Mortal Shell II", "致命躯壳 2"),
    "2638890": ("Onimusha: Way of the Sword", "鬼武者：剑之道"),
    "3419430": ("Bongo Cat", "邦戈猫"),
    "5160800": ("Find The Needle", "大海捞针"),
}

_LOCAL_SAVE_FILES = {
    "236430": ("DarkSoulsII", "DARKSII0000.sl2"),
    "335300": ("DarkSoulsII", "DS2SOFS0000.sl2"),
    "374320": ("DarkSoulsIII", "DS30000.sl2"),
}


def _title_key(title: str) -> str:
    return "".join(char for char in title.casefold() if char.isalnum())


def steam_display_name(app_id: str, name: str) -> str:
    default = _DISPLAY_NAMES.get(app_id)
    if default and _title_key(name) == _title_key(default[0]):
        return default[1]
    return name


def steam_game_icon(root: Path | None, app_id: str) -> str:
    if root is None or not re.fullmatch(r"[0-9]{1,10}", app_id):
        return ""
    cache = root / "appcache" / "librarycache"
    candidates = [cache / f"{app_id}_icon.jpg"]
    try:
        candidates.extend(path for path in sorted((cache / app_id).glob("*.jpg"))
                          if re.fullmatch(r"[0-9a-f]{40}", path.stem))
        for path in candidates:
            try:
                with path.open("rb") as stream:
                    data = stream.read(65_537)
            except OSError:
                continue
            if len(data) <= 65_536 and data.startswith(b"\xff\xd8\xff"):
                return "data:image/jpeg;base64," + b64encode(data).decode("ascii")
    except OSError:
        pass
    return ""


def _steam_root() -> Path | None:
    key = r"Software\Valve\Steam"
    for hive, name, view in (
        (winreg.HKEY_CURRENT_USER, "SteamPath", 0),
        (winreg.HKEY_LOCAL_MACHINE, "InstallPath", winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_LOCAL_MACHINE, "InstallPath", winreg.KEY_WOW64_64KEY),
    ):
        try:
            with winreg.OpenKey(hive, key, access=winreg.KEY_READ | view) as registry:
                value, _ = winreg.QueryValueEx(registry, name)
        except OSError:
            continue
        if isinstance(value, str) and value:
            root = Path(os.path.expandvars(value))
            if root.is_absolute() and (root / "steamapps").is_dir():
                return root

    for name in ("ProgramFiles(x86)", "ProgramFiles"):
        if base := os.environ.get(name):
            root = Path(base) / "Steam"
            if (root / "steamapps").is_dir():
                return root
    return None


def _read_vdf(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8-sig") as file:
            return {key.lower(): value for key, value in vdf.load(file).items()}
    except (OSError, UnicodeError, SyntaxError):
        return {}


def _libraries(root: Path) -> set[Path]:
    libraries = {root}
    for directory in ("steamapps", "config"):
        folders = _read_vdf(root / directory / "libraryfolders.vdf").get("libraryfolders")
        if not isinstance(folders, dict):
            continue
        for key, entry in folders.items():
            if not key.isdecimal():
                continue
            path = entry.get("path") if isinstance(entry, dict) else entry
            if isinstance(path, str) and path and Path(path).is_absolute():
                libraries.add(Path(path))
    return libraries


def _save_folder(accounts: list[Path], app_id: str, install_path: Path) -> str:
    home = Path.home()
    bases = [home / "Documents", home / "Saved Games", home / "AppData" / "LocalLow", install_path]
    bases.extend(Path(value) for key in ("APPDATA", "LOCALAPPDATA") if (value := os.environ.get(key)))
    candidates = set()
    for account in accounts:
        app_data = account / app_id
        entries = _read_vdf(app_data / "remotecache.vdf").get(app_id)
        if not isinstance(entries, dict):
            continue
        files = [Path(name) for name, details in entries.items() if isinstance(details, dict)]
        remote = app_data / "remote"
        for base in (remote, *bases):
            try:
                base_path = base.resolve()
                parents = []
                for file in files:
                    if file.anchor or ".." in file.parts:
                        continue
                    local_file = base_path / file
                    if local_file.is_file():
                        resolved = local_file.resolve()
                        if resolved.is_relative_to(base_path):
                            parents.append(resolved.parent)
                if parents:
                    directory = Path(os.path.commonpath(parents))
                    if base == remote or directory != base_path:
                        candidates.add(directory)
            except OSError:
                continue
    if not candidates and app_id in _LOCAL_SAVE_FILES and (roaming := os.environ.get("APPDATA")):
        folder, filename = _LOCAL_SAVE_FILES[app_id]
        try:
            base = (Path(roaming) / folder).resolve()
            for file in base.glob(f"*/{filename}"):
                if file.is_file():
                    resolved = file.resolve()
                    if resolved.parent.parent == base and resolved.parent == file.parent:
                        candidates.add(resolved.parent)
        except OSError:
            return ""
    return str(candidates.pop()) if len(candidates) == 1 else ""


def scan_installed_games() -> list[dict[str, str]]:
    root = _steam_root()
    if root is None:
        return []
    try:
        accounts = [p for p in (root / "userdata").iterdir() if p.name.isdecimal() and p.is_dir()]
    except OSError:
        accounts = []

    games: dict[str, dict[str, str]] = {}
    for library in (root, *sorted(_libraries(root) - {root})):
        steamapps = library / "steamapps"
        try:
            manifests = list(steamapps.glob("appmanifest_*.acf"))
        except OSError:
            continue
        for manifest in manifests:
            app_id = manifest.stem.removeprefix("appmanifest_")
            if not app_id.isdecimal() or app_id == "228980" or app_id in games:
                continue
            state = _read_vdf(manifest).get("appstate")
            if not isinstance(state, dict):
                continue
            state = {key.lower(): value for key, value in state.items()}
            name = state.get("name")
            folder = state.get("installdir")
            if state.get("appid") != app_id or not isinstance(name, str) or not name.strip():
                continue
            if not isinstance(folder, str) or not folder or folder in (".", "..") or Path(folder).name != folder:
                continue
            install_path = steamapps / "common" / folder
            try:
                if install_path.is_dir():
                    games[app_id] = {
                        "app_id": app_id,
                        "name": name,
                        "path": str(install_path),
                        "save_path": _save_folder(accounts, app_id, install_path),
                    }
            except OSError:
                continue
    save_counts = Counter(Path(game["save_path"]) for game in games.values() if game["save_path"])
    for game in games.values():
        if game["save_path"] and save_counts[Path(game["save_path"])] > 1:
            game["save_path"] = ""
    return sorted(games.values(), key=lambda game: (game["name"].casefold(), game["path"]))
