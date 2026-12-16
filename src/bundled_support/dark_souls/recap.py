"""把一个角色的备份历史整理成「游戏总结」故事：击败 Boss 的时刻、死亡与坎坷。

时间来自备份节点的提交时间，因此是「备份第一次记录到」的时刻；游玩时长、死亡次数、
等级和 Boss 状态都来自存档本身。读不到的内容保持缺失，不做推测。
"""

import re
from collections import defaultdict
from datetime import datetime

from dulwich.repo import Repo

from steam import _steam_root

from . import _backup_account, _entry
from recap_engine import build_core

from .save import read_save
from .steam_stats import steam_achievements

SESSION_GAP = 45 * 60
SERIES_POINTS = 160
HAND_SLOTS = ("右手武器 1", "左手武器 1", "右手武器 2", "左手武器 2")
STAT_NAMES = ("体力", "记忆力", "持久力", "力量", "敏捷", "抗性", "智力", "信仰")
NPC_LOST = ("已死亡", "已变成活尸")
_PLUS = re.compile(r"\s*\+\d+$")


def _points(repo, nodes, progress=None, endpoint=None):
    """按时间返回 (时间, 账号, 存档槽列表)，相邻重复的存档内容只解析一次。"""
    entries = []
    with Repo(str(repo)) as history:
        for node in sorted(reversed(nodes), key=lambda n: n["time"]):
            try:
                blob, account = _entry(history, history[node["id"].encode("ascii")])
            except (KeyError, OSError, ValueError):
                continue
            entries.append((node, blob.decode("ascii"), account))
        decoded = {}
        wanted = len({blob for _, blob, _ in entries})
        for _, blob_id, _ in entries:
            if blob_id in decoded:
                continue
            if progress:
                progress(0.05 + 0.85 * len(decoded) / max(1, wanted), f"解析存档 {len(decoded) + 1}/{wanted}")
            try:
                data = history[blob_id.encode("ascii")].data
                decoded[blob_id] = [s for s in read_save(data)
                                    if s["boss_progress"] is not None and "当前周目" in s["facts"]]
            except (KeyError, OSError, ValueError, AttributeError):
                decoded[blob_id] = []
    result, last = [], None
    if endpoint is not None and (not entries or entries[-1][0]["id"] != endpoint or not decoded[entries[-1][1]]):
        return []
    for node, blob, account in entries:
        if (blob != last or node["id"] == endpoint) and decoded.get(blob):
            result.append((node["time"], account, decoded[blob]))
        last = blob
    return result


def _fmt(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def _region(name):
    return name.split(" · ", 1)[0]


def _sample(time, slot):
    facts = slot["facts"]
    equipment = (slot.get("loadout") or {}).get("equipment") or []
    hands = {row["name"] for row in equipment if row["slot"] in HAND_SLOTS and row.get("name")}
    world = slot.get("world_progress") or {}
    covenants = slot.get("covenants") or []
    collections = slot.get("exploration_collections") or []
    return {
        "time": time, "seconds": slot["seconds"], "deaths": facts.get("死亡次数"),
        "level": facts.get("等级"), "journey": facts["当前周目"], "ending": facts.get("上一周目结局"),
        "wins": {b["name"]: b for b in slot["boss_progress"] if b["unlocked"]},
        "total": len(slot["boss_progress"]),
        "stats": {k: facts[k] for k in STAT_NAMES if k in facts},
        "hands": hands,
        "regions": {_region(a["name"]) for a in world.get("areas") or []} if world.get("areas") is not None else None,
        "fires": sum(b.get("discovered") is True for b in world.get("bonfires") or []) if world.get("bonfires") else None,
        "covenant": next((c["name"] for c in covenants if c.get("active")), None),
        "joined": {c["name"] for c in covenants if c.get("joined") is True},
        "ranks": {c["name"]: c["rank"] for c in covenants if c.get("rank") is not None},
        "npc": {r["name"]: r["status"] for r in slot.get("npc_quests") or [] if r.get("supported") and r.get("status")},
        "collected": (sum(c["value"] for c in collections), sum(c["target"] for c in collections)) if collections else None,
    }


def _achievements(repo, points):
    account = next((a for _, a, _ in points if a is not None), None) or _backup_account(repo)
    rows = steam_achievements(_steam_root(), account)
    done = sorted((r for r in rows if r["unlocked"] and r["unlocked_at"]), key=lambda r: r["unlocked_at"])
    if not rows:
        return None
    days = defaultdict(int)
    for row in done:
        days[row["unlocked_at"][:10]] += 1
    busiest = max(days.items(), key=lambda kv: kv[1], default=None)
    unlocked = sum(r["unlocked"] is True for r in rows)
    platinum = None
    if unlocked == len(rows):
        platinum = {"name": done[-1]["name"] if done else None, "time": done[-1]["unlocked_at"] if done else None,
                    "dated": len(done) == len(rows),
                    "first": done[0]["unlocked_at"] if done else None}
    return {
        "platinum": platinum,
        "total": len(rows), "unlocked": unlocked, "dated": len(done),
        "recent": [{"time": r["unlocked_at"], "name": r["name"], "description": r["description"]} for r in done[-12:]],
        "first": {"time": done[0]["unlocked_at"], "name": done[0]["name"]} if done else None,
        "busiest_day": {"date": busiest[0], "count": busiest[1]} if busiest and busiest[1] > 1 else None,
    }


def build_story(repo, nodes, index=None, progress=None, *, endpoint=None, slot_index=None):
    points = _points(repo, nodes, progress) if endpoint is None else _points(repo, nodes, progress, endpoint)
    if progress:
        progress(0.93, "整理时间线")
    if not points:
        return None
    if slot_index is not None:
        points = [(time, account, [slot for slot in slots if slot.get("index") == slot_index])
                  for time, account, slots in points]
        if not points[-1][2]:
            return None
    seconds_by_label = defaultdict(int)
    for _, _, slots in points:
        for slot in slots:
            seconds_by_label[slot["label"]] = max(seconds_by_label[slot["label"]], slot["seconds"])
    final = max(points[-1][2], key=lambda slot: slot["seconds"]) if endpoint is not None else None
    label = final["label"] if final else max(seconds_by_label, key=seconds_by_label.get)

    samples, top = [], 0
    for time, _, slots in points:
        slot = next((s for s in slots if s["label"] == label), None)
        if slot is None or slot["seconds"] < top or (final and slot["seconds"] > final["seconds"]):
            continue  # 回档得到的旧进度不计入时间线
        top = slot["seconds"]
        samples.append(_sample(time, slot))
    if not samples:
        return None

    core = build_core(samples, STAT_NAMES)
    first, last = samples[0], samples[-1]

    # 足迹：只用记录开始时所在的周目，避免新周目重置后的区域混入
    base_journey = first["journey"]
    walk = [s for s in samples if s["journey"] == base_journey and s["regions"] is not None]
    regions = None
    if walk:
        seen_regions = set(walk[0]["regions"])
        arrivals = []
        for s in walk[1:]:
            for region in sorted(s["regions"] - seen_regions):
                arrivals.append({"region": region, "time": _fmt(s["time"])})
            seen_regions |= s["regions"]
        fires = [s["fires"] for s in walk if s["fires"] is not None]
        regions = {"journey": base_journey, "before_record": len(walk[0]["regions"]), "arrivals": arrivals,
                   "total": len(seen_regions), "fires": fires[-1] if fires else None,
                   "fires_start": fires[0] if fires else None}
    collected = next((s["collected"] for s in reversed(walk) if s["collected"]), None) if walk else None

    covenant_events = []
    seen_covenants = {samples[0]["covenant"]} if samples[0]["covenant"] else set()
    for old, new in zip(samples, samples[1:]):
        if new["covenant"] and new["covenant"] != old["covenant"]:
            verb = "回到" if new["covenant"] in seen_covenants else "加入"
            seen_covenants.add(new["covenant"])
            covenant_events.append({"time": _fmt(new["time"]), "text": f"{verb} {new['covenant']}"})
        for name, rank in new["ranks"].items():
            before = old["ranks"].get(name)
            if before is not None and rank > before:
                covenant_events.append({"time": _fmt(new["time"]), "text": f"{name} 升到 {rank} 阶"})

    losses = []
    lost_at = {}
    for old, new in zip(samples, samples[1:]):
        if new["journey"] != old["journey"]:
            lost_at.clear()
            continue
        for name, status in new["npc"].items():
            if status in NPC_LOST and old["npc"].get(name) not in NPC_LOST and old["npc"]:
                lost_at[name] = (status, _fmt(new["time"]))
    for name, status in last["npc"].items():
        if status in NPC_LOST:
            known = lost_at.get(name)
            losses.append({"name": name, "status": status, "time": known[1] if known and known[0] == status else None})

    return {
        **core, "campfire": True, "game": "黑暗之魂：重制版", "character": label.split(" · ", 1)[-1],
        "regions": regions,
        "collected": {"value": collected[0], "target": collected[1]} if collected else None,
        "covenants": covenant_events, "losses": losses,
        "achievements": _achievements(repo, points[::-1] if endpoint is not None else points),
    }
