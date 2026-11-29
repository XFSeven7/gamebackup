"""Local Steam achievement rows for app 570940."""

from datetime import datetime
from struct import error as StructError

import vdf

_APP = "570940"
_CACHE_ERRORS = (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError, StructError)


def _translated(value):
    if isinstance(value, dict):
        value = value.get("schinese") or value.get("english")
    return value if isinstance(value, str) else ""


def achievement_rows(schema, cache):
    rows = []
    for group, stat in schema.items():
        cached = cache.get(group, {})
        bits = cached.get("data")
        dates = cached.get("AchievementTimes", {})
        for slot, entry in stat.get("bits", {}).items():
            if not slot.isascii() or not slot.isdecimal() or len(slot) > 2 or int(slot) > 31:
                continue
            unlocked = bool(bits & (1 << int(slot))) if type(bits) is int else None
            display = entry.get("display", {})
            name = _translated(display.get("name")) or entry["name"]
            description = _translated(display.get("desc"))
            raw_date = dates.get(slot) if unlocked and isinstance(dates, dict) else None
            date = ""
            if type(raw_date) is int and 0 < raw_date <= 0xFFFFFFFF:
                try:
                    date = datetime.fromtimestamp(raw_date).strftime("%Y-%m-%d %H:%M")
                except (OSError, OverflowError, ValueError):
                    pass
            rows.append({
                "id": entry["name"], "name": name, "description": description, "unlocked": unlocked,
                "target": 1, "value": int(unlocked) if unlocked is not None else None, "unlocked_at": date,
            })
    return rows


def _read(path):
    with path.open("rb") as file:
        content = file.read(2_097_153)
    if len(content) > 2_097_152:
        raise ValueError("Steam 缓存大小超出预期。")
    return vdf.binary_loads(content)


def steam_achievements(root, account):
    if root is None:
        return []
    stats = root / "appcache" / "stats"
    try:
        schema = _read(stats / f"UserGameStatsSchema_{_APP}.bin")[_APP]["stats"]
    except _CACHE_ERRORS:
        return []
    cache = {}
    if account is not None:
        try:
            cache = _read(stats / f"UserGameStats_{account}_{_APP}.bin")["cache"]
        except _CACHE_ERRORS:
            pass
    try:
        return achievement_rows(schema, cache)
    except _CACHE_ERRORS:
        return []
