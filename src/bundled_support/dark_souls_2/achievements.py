"""Steam account achievements and character spell collection are distinct."""

import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from struct import error as StructError

import vdf

from steam import _steam_root

_APP_ID = "335300"
_CACHE_LIMIT = 2 * 1024 * 1024
_SPELL_GROUPS = ("魔法", "奇迹", "咒术", "暗术")


@lru_cache(maxsize=2)
def _catalog(filename):
    return json.loads(Path(__file__).with_name(filename).read_text(encoding="utf-8"))


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _achievement_cache(steam_id64):
    if type(steam_id64) is not int or steam_id64 >> 32 != 0x01100001:
        return {}
    account = steam_id64 & 0xFFFFFFFF
    root = _steam_root()
    if not account or root is None:
        return {}
    path = root / "appcache" / "stats" / f"UserGameStats_{account}_{_APP_ID}.bin"
    try:
        with path.open("rb") as stream:
            data = stream.read(_CACHE_LIMIT + 1)
        if len(data) <= _CACHE_LIMIT:
            return _mapping(_mapping(vdf.binary_loads(data)).get("cache"))
    except (OSError, EOFError, SyntaxError, TypeError, ValueError, StructError):
        pass
    return {}


def _unlock_time(value):
    if type(value) is int and 0 < value <= 0xFFFFFFFF:
        try:
            return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M")
        except (OSError, OverflowError, ValueError):
            pass
    return ""


def steam_achievements(steam_id64: int | None) -> list[dict]:
    cache = _achievement_cache(steam_id64)
    rows = []
    # Steam's shipped schema for app 335300 uses two contiguous bitmap groups.
    for index, (name, description) in enumerate(_catalog("achievement_names.json")):
        group, bit = divmod(index, 32)
        profile = _mapping(cache.get(str(group + 1)))
        bitmap = profile.get("data")
        known = type(bitmap) is int and -(1 << 31) <= bitmap <= 0xFFFFFFFF
        unlocked = bool(bitmap & (1 << bit)) if known else None
        dates = _mapping(profile.get("AchievementTimes"))
        rows.append({"id": f"ACHIEVEMENT_{index:02d}", "name": name, "description": description,
                     "target": 1, "value": int(unlocked) if known else None, "unlocked": unlocked,
                     "unlocked_at": _unlock_time(dates.get(str(bit))) if unlocked else ""})
    return rows


def spell_progress(owned_item_ids: set[int] | None, *, label=None) -> dict:
    if owned_item_ids is None:
        return {}
    spells = []
    achievements = []
    for index, (group, catalog) in enumerate(zip(_SPELL_GROUPS, _catalog("achievement_spells.json"), strict=True), 14):
        items = []
        for item_id, fallback, dlc, areas, hint in catalog:
            name = label(item_id) if label is not None else None
            if isinstance(name, dict):
                name = name.get("name")
            if not isinstance(name, str) or not name or name.startswith("未知物品"):
                name = fallback
            items.append({"name": name, "owned": item_id in owned_item_ids, "dlc": dlc,
                          "acquisition": {"hint": hint, "areas": areas}})
        collection = {"name": group, "items": items, "target": len(items), "value": sum(item["owned"] for item in items)}
        spells.append(collection)
        achievement_name = _catalog("achievement_names.json")[index][0]
        achievements.append({**collection, "name": achievement_name, "achievement_id": f"ACHIEVEMENT_{index:02d}",
                             "steam_only_unlock": True})
    return {"spell_collection": spells, "achievement_collections": achievements}
