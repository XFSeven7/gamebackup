"""各游戏共用的旅途回顾引擎：把按时间排列的存档快照整理成故事数据。

快照是 dict：time、seconds、deaths、level、journey、ending、wins{名称: {group, achievement}}、total、stats、hands。
死亡、等级、Boss 等字段缺失时用 None 或空值，对应的内容就不会出现在报告里，不会用推测补上。
"""

import re
from collections import defaultdict
from datetime import datetime

SESSION_GAP = 45 * 60
SERIES_POINTS = 160
_PLUS = re.compile(r"\s*\+\d+$")


def fmt(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


_fmt = fmt


def build_core(samples, stat_names=(), dense=True):
    """samples 已按时间排序且游玩时长不回退；dense=False 表示快照是稀疏抽样，不推断游玩节奏。"""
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
                 for k in stat_names if k in last["stats"]]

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

    return {
        "first": _fmt(first["time"]), "last": _fmt(last["time"]), "points": len(samples),
        "span_days": (days[-1] - days[0]).days + 1, "active_days": len(days), "best_streak": best,
        "seconds": last["seconds"], "deaths": last["deaths"],
        "deaths_before_record": first["deaths"], "seconds_before_record": first["seconds"],
        "level_start": first["level"], "level_end": last["level"],
        "journey": last["journey"], "bosses_total": last["total"],
        "bosses_done": len(last["wins"]), "bosses_recorded": len(boss_events),
        "defeated": [{"name": n, "group": w.get("group")} for n, w in last["wins"].items()],
        "journeys": journey_rows,
        "dense": dense,
        "sessions": len(sessions) if dense else None,
        "longest_session": {"seconds": longest[0], "start": _fmt(longest[1])} if dense else None,
        "worst_day": {"date": worst_day[0].isoformat(), "deaths": worst_day[1]} if dense and worst_day and worst_day[1] else None,
        "latest_night": latest_night if dense else None, "longest_day": longest_day if dense else None,
        "flawless": flawless, "hours": hours if dense else [0] * 24, "events": events,
        "hardest": hardest, "slowest": slowest, "series": series, "build": build, "weapons": weapons,
    }
