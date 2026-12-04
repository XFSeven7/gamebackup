"""Read DARK SOULS III achievements for the save's Steam account."""

from datetime import datetime
from pathlib import Path
from struct import error as StructError

import vdf

from steam import _steam_root

_APP_ID = "374320"
_CACHE_LIMIT = 2 * 1024 * 1024


def _mapping(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _read(path: Path) -> dict:
    try:
        with path.open("rb") as stream:
            data = stream.read(_CACHE_LIMIT + 1)
        if len(data) <= _CACHE_LIMIT:
            return _mapping(vdf.binary_loads(data))
    except (OSError, SyntaxError, TypeError, ValueError, StructError):
        pass
    return {}


def _translated(value: object, fallback: str = "") -> str:
    if isinstance(value, dict):
        value = value.get("schinese") or value.get("english")
    return value if isinstance(value, str) and value else fallback


def _unlock_time(value: object) -> str:
    if type(value) is int and 0 < value <= 0xFFFFFFFF:
        try:
            return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M")
        except (OSError, OverflowError, ValueError):
            pass
    return ""


def steam_achievements(steam_id64: int | None) -> list[dict]:
    root = _steam_root()
    if root is None:
        return []
    stats = root / "appcache" / "stats"
    schema = _read(stats / f"UserGameStatsSchema_{_APP_ID}.bin")
    groups = _mapping(_mapping(schema.get(_APP_ID)).get("stats"))
    cache = {}
    if type(steam_id64) is int and steam_id64 >> 32 == 0x01100001:
        if account := steam_id64 & 0xFFFFFFFF:
            cache = _mapping(_read(stats / f"UserGameStats_{account}_{_APP_ID}.bin").get("cache"))

    rows = []
    for group_id, group in groups.items():
        profile = _mapping(cache.get(group_id))
        unlocked_bits = profile.get("data")
        times = _mapping(profile.get("AchievementTimes"))
        for bit, entry in _mapping(_mapping(group).get("bits")).items():
            if not bit.isascii() or not bit.isdecimal() or len(bit) > 2 or int(bit) > 31:
                continue
            entry = _mapping(entry)
            achievement_id = entry.get("name")
            if not isinstance(achievement_id, str) or not achievement_id:
                continue
            unlocked = bool(unlocked_bits & (1 << int(bit))) if type(unlocked_bits) is int else None
            display = _mapping(entry.get("display"))
            rows.append({
                "id": achievement_id,
                "name": _translated(display.get("name"), achievement_id),
                "description": _translated(display.get("desc")),
                "target": 1,
                "value": int(unlocked) if unlocked is not None else None,
                "unlocked": unlocked,
                "unlocked_at": _unlock_time(times.get(bit)) if unlocked else "",
            })
    return sorted(rows, key=lambda row: row["id"])
