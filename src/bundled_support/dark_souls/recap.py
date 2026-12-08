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
from .save import read_save
from .steam_stats import steam_achievements

SESSION_GAP = 45 * 60
SERIES_POINTS = 160
HAND_SLOTS = ("右手武器 1", "左手武器 1", "右手武器 2", "左手武器 2")
STAT_NAMES = ("体力", "记忆力", "持久力", "力量", "敏捷", "抗性", "智力", "信仰")
NPC_LOST = ("已死亡", "已变成活尸")
_PLUS = re.compile(r"\s*\+\d+$")


def _points(repo, nodes):
    """按时间返回 (时间, 账号, 存档槽列表)，相邻重复的存档内容只解析一次。"""
    entries = []
    with Repo(str(repo)) as history:
        for node in sorted(nodes, key=lambda n: n["time"]):
            try:
                blob, account = _entry(history, history[node["id"].encode("ascii")])
            except (KeyError, OSError, ValueError):
                continue
            entries.append((node["time"], blob.decode("ascii"), account))
        decoded = {}
        for _, blob_id, _ in entries:
            if blob_id in decoded:
                continue
            try:
                data = history[blob_id.encode("ascii")].data
                decoded[blob_id] = [s for s in read_save(data)
                                    if s["boss_progress"] is not None and "当前周目" in s["facts"]]
            except (KeyError, OSError, ValueError, AttributeError):
                decoded[blob_id] = []
    result, last = [], None
    for time, blob, account in entries:
        if blob != last and decoded.get(blob):
            result.append((time, account, decoded[blob]))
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


def build_story(repo, nodes, index=None):
    points = _points(repo, nodes)
    if not points:
        return None
    seconds_by_label = defaultdict(int)
    for _, _, slots in points:
        for slot in slots:
            seconds_by_label[slot["label"]] = max(seconds_by_label[slot["label"]], slot["seconds"])
    label = max(seconds_by_label, key=seconds_by_label.get)

    samples, top = [], 0
    for time, _, slots in points:
        slot = next((s for s in slots if s["label"] == label), None)
        if slot is None or slot["seconds"] < top:
            continue  # 回档得到的旧进度不计入时间线
        top = slot["seconds"]
        samples.append(_sample(time, slot))
    if not samples:
        return None

    events, journeys = [], []
    mark = {}
    previous = None
    for s in samples:
        j = s["journey"]
        if previous is None or j != previous["journey"]:
            if previous is not None:
                journeys[-1]["end"] = previous
                journeys[-1]["ending"] = s["ending"] if s["ending"] != "未记录" else None
            journeys.append({"journey": j, "start": s, "end": s, "ending": None})
            mark[j] = {"deaths": s["deaths"], "seconds": s["seconds"]}
            if previous is not None:
                events.append({"kind": "journey", "time": _fmt(s["time"]), "journey": j,
                               "deaths": s["deaths"], "ending": s["ending"]})
        elif previous is not None:
            new = [name for name in s["wins"] if name not in previous["wins"]]
            for name in new:
                boss = s["wins"][name]
                base = mark[j]
                events.append({
                    "kind": "boss", "time": _fmt(s["time"]), "ts": s["time"], "journey": j, "name": name,
                    "group": boss.get("group"), "achievement": bool(boss.get("achievement")),
                    "level": s["level"], "total_deaths": s["deaths"],
                    "deaths": (s["deaths"] - base["deaths"]) if None not in (s["deaths"], base["deaths"]) else None,
                    "took": s["seconds"] - base["seconds"], "at_hours": round(s["seconds"] / 3600, 2),
                    "shared": len(new) > 1,
                })
            if new:
                mark[j] = {"deaths": s["deaths"], "seconds": s["seconds"]}
        previous = s
    journeys[-1]["end"] = previous

    # 活跃日期、连续游玩、游玩时段、最晚的一夜、最长的一天、武器携带时间
    days = sorted({datetime.fromtimestamp(s["time"]).date() for s in samples})
    streak = best = 1
    for left, right in zip(days, days[1:]):
        streak = streak + 1 if (right - left).days == 1 else 1
        best = max(best, streak)
    hours = [0] * 24
    sessions, current = [], [samples[0]]
    death_days, play_days = defaultdict(int), defaultdict(int)
    carried = defaultdict(int)
    for left, right in zip(samples, samples[1:]):
        gap = right["time"] - left["time"]
        delta = right["seconds"] - left["seconds"]
        day = datetime.fromtimestamp(right["time"]).date()
        if gap <= SESSION_GAP and delta >= 0:
            hours[datetime.fromtimestamp(right["time"]).hour] += delta
            play_days[day] += delta
            for name in left["hands"]:
                carried[name] += delta
            current.append(right)
        else:
            sessions.append(current)
            current = [right]
        if None not in (left["deaths"], right["deaths"]) and right["deaths"] >= left["deaths"]:
            death_days[day] += right["deaths"] - left["deaths"]
    sessions.append(current)
    lengths = [(run[-1]["seconds"] - run[0]["seconds"], run[0]["time"]) for run in sessions]
    longest = max(lengths)
    worst_day = max(death_days.items(), key=lambda kv: kv[1], default=None)

    def lateness(sample):
        stamp = datetime.fromtimestamp(sample["time"])
        return (stamp.hour * 60 + stamp.minute - 360) % 1440

    late_run = max((run for run in sessions if len(run) > 1), key=lambda run: max(map(lateness, run)), default=None)
    latest_night = None
    if late_run:
        end = max(late_run, key=lateness)
        started = datetime.fromtimestamp(late_run[0]["time"])
        stopped = datetime.fromtimestamp(end["time"])
        gone = (late_run[-1]["deaths"] - late_run[0]["deaths"]
                if None not in (late_run[-1]["deaths"], late_run[0]["deaths"]) else None)
        latest_night = {"date": started.strftime("%Y-%m-%d"), "start": started.strftime("%H:%M"),
                        "end": stopped.strftime("%H:%M"), "hour": stopped.hour,
                        "seconds": late_run[-1]["seconds"] - late_run[0]["seconds"], "deaths": gone}
    longest_day = None
    if play_days:
        day, seconds = max(play_days.items(), key=lambda kv: kv[1])
        longest_day = {"date": day.isoformat(), "seconds": seconds, "deaths": death_days.get(day)}

    boss_events = [e for e in events if e["kind"] == "boss"]
    measurable = [e for e in boss_events if e["deaths"] is not None and not e["shared"]]
    hardest = max(measurable, key=lambda e: e["deaths"], default=None)
    slowest = max((e for e in boss_events if not e["shared"]), key=lambda e: e["took"], default=None)
    flawless = [{"name": e["name"], "time": e["time"], "journey": e["journey"]}
                for e in measurable if e["deaths"] == 0 and e["took"] > 0]

    step = max(1, len(samples) // SERIES_POINTS)
    series = [[round(s["seconds"] / 3600, 2), s["deaths"], s["level"]]
              for s in samples[::step] + ([samples[-1]] if (len(samples) - 1) % step else [])]
    first, last = samples[0], samples[-1]

    journey_rows = []
    for j in journeys:
        start, end = j["start"], j["end"]
        seconds = end["seconds"] - start["seconds"]
        deaths = (end["deaths"] - start["deaths"]) if None not in (end["deaths"], start["deaths"]) else None
        journey_rows.append({
            "journey": j["journey"], "bosses": len(end["wins"]), "deaths": deaths, "seconds": seconds,
            "ending": j["ending"], "level_start": start["level"], "level_end": end["level"],
            "from_record_start": start is first,
        })

    build = None
    if first["stats"] and last["stats"]:
        build = [{"name": k, "start": first["stats"].get(k), "end": last["stats"][k]}
                 for k in STAT_NAMES if k in last["stats"]]

    weapons = None
    if carried:
        grouped, reinforce = defaultdict(int), defaultdict(int)
        for name, seconds in carried.items():
            grouped[_PLUS.sub("", name)] += seconds
        for s_ in samples:
            for name in s_["hands"]:
                match = re.search(r"\+(\d+)$", name)
                base = _PLUS.sub("", name)
                reinforce[base] = max(reinforce[base], int(match.group(1)) if match else 0)
        seen = {}
        for s in samples:
            for name in s["hands"]:
                seen.setdefault(_PLUS.sub("", name), s["time"])
        ranked = sorted(grouped.items(), key=lambda kv: -kv[1])[:5]
        weapons = {"top": [{"name": n, "seconds": sec, "plus": reinforce[n], "first": _fmt(seen[n])[:10]}
                           for n, sec in ranked],
                   "distinct": len(grouped)}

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
        "game": "黑暗之魂：重制版", "character": label.split(" · ", 1)[-1],
        "first": _fmt(first["time"]), "last": _fmt(last["time"]),
        "span_days": (days[-1] - days[0]).days + 1, "active_days": len(days), "best_streak": best,
        "seconds": last["seconds"], "deaths": last["deaths"],
        "deaths_before_record": first["deaths"], "seconds_before_record": first["seconds"],
        "level_start": first["level"], "level_end": last["level"],
        "journey": last["journey"], "bosses_total": last["total"],
        "bosses_done": len(last["wins"]), "bosses_recorded": len(boss_events),
        "journeys": journey_rows,
        "sessions": len(sessions), "longest_session": {"seconds": longest[0], "start": _fmt(longest[1])},
        "worst_day": {"date": worst_day[0].isoformat(), "deaths": worst_day[1]} if worst_day and worst_day[1] else None,
        "latest_night": latest_night, "longest_day": longest_day, "flawless": flawless,
        "hours": hours, "events": events, "hardest": hardest, "slowest": slowest,
        "series": series, "build": build, "weapons": weapons, "regions": regions,
        "collected": {"value": collected[0], "target": collected[1]} if collected else None,
        "covenants": covenant_events, "losses": losses,
        "achievements": _achievements(repo, points),
    }
