"""Read the base-game and expansion boss defeat flags by encounter."""

import json
from collections import Counter
from functools import cache
from pathlib import Path


@cache
def _catalog():
    groups = json.loads(Path(__file__).with_name("bosses.json").read_text(encoding="utf-8"))
    names = Counter(name for group in groups for _, name, _, _ in group["encounters"])
    return tuple((markers, name, location, area, group["name"], group["dlc"], names[name] > 1)
                 for group in groups for markers, name, location, area in group["encounters"])


def boss_progress(flags=None, *, expansion=False):
    progress = []
    for markers, name, location, area, group, dlc, repeated in _catalog():
        states = []
        if flags is not None and (not dlc or expansion):
            for flag, block in markers:
                byte, bit = divmod(flag % 1000, 8)
                offset = block * 125 + byte if block is not None else len(flags)
                states.append(bool(flags[offset] & (0x80 >> bit)) if offset < len(flags) else None)
        unlocked = True if True in states else False if states and None not in states else None
        row = {"id": markers[0][0], "name": name, "location": location, "group": group, "route_area": area,
               "dlc": dlc, "unlocked": unlocked}
        if repeated and location:
            row["display_name"] = f"{name}（{location}）"
        progress.append(row)
    return progress


def boss_facts(progress, dlc):
    rows = [row for row in progress if row["dlc"] is dlc and row["unlocked"] is not None]
    if not rows:
        return {}
    label = "黄金树幽影" if dlc else "本体"
    defeated = [row.get("display_name") or row["name"] for row in rows if row["unlocked"]]
    names = "、".join(defeated[:8]) or "无"
    if len(defeated) > 8:
        names += f" 等 {len(defeated)} 位"
    return {f"{label}首领（本周目）": f"{len(defeated)}/{len(rows)}", f"{label}已击败": names}
