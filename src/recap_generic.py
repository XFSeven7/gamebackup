"""没有专用时间线解析的游戏，用各游戏的存档摘要拼出旅途回顾。

只有一份备份、或者备份是玩到一半才开始时也能生成：缺少历史的部分直接不展示，
并在页面里说明，不用推测补上。
"""

from __future__ import annotations

import re
import time as clock
from collections import defaultdict
from datetime import datetime

from dulwich.repo import Repo

from recap_engine import build_core, fmt

BUDGET_SECONDS = 40
MAX_SNAPSHOTS = 80
MAX_HIGHLIGHTS = 12

STATS = {
    "elden_ring": ("生命力", "集中力", "耐力", "力气", "灵巧", "智力", "信仰", "感应"),
    "dark_souls_2": ("生命力", "持久力", "体力", "记忆力", "力量", "敏捷", "智力", "信仰", "适应力"),
    "dark_souls_3": ("生命力", "集中力", "持久力", "体力", "力量", "敏捷", "智力", "信仰", "运气"),
}
# 这些字段已经在别的页面展示，不再重复放进「角色亮点」。
USED_FACTS = {"等级", "死亡次数", "当前周目", "上一周目结局", "角色", "猎人"}
CHARACTER_FACTS = ("角色", "猎人")
SLOT_HIGHLIGHTS = (("chapter", "章节"), ("location", "所在地点"), ("goal", "当前目标"),
                   ("difficulty", "难度"), ("souls", "魂"))
_TAG = re.compile(r"</?(?:ICON|COLOR)\b[^>]*>", re.I)


def _seconds(slot):
    value = slot.get("seconds")
    if isinstance(value, int):
        return value
    parts = str(slot.get("play_time") or "").split(":")
    if len(parts) == 3 and all(part.strip().isdigit() for part in parts):
        hours, minutes, seconds = (int(part) for part in parts)
        return hours * 3600 + minutes * 60 + seconds
    return None


def _journey(facts):
    match = re.search(r"\d+", str(facts.get("当前周目") or ""))
    return int(match.group()) if match else 1


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _wins(rows):
    wins = {}
    for row in rows or []:
        if row.get("unlocked") is True:
            wins[row.get("display_name") or row["name"]] = {"group": row.get("group") or row.get("location"),
                                                           "achievement": False}
    return wins


def _sample(game, moment, slot):
    facts = slot.get("facts") or {}
    seconds = _seconds(slot)
    if seconds is None:
        return None
    stats = {key: facts[key] for key in STATS.get(game, ()) if _int(facts.get(key)) is not None}
    rows = slot.get("boss_progress")
    return {
        "time": moment, "seconds": seconds, "deaths": _int(facts.get("死亡次数")), "level": _int(facts.get("等级")),
        "journey": _journey(facts), "ending": facts.get("上一周目结局"), "wins": _wins(rows),
        "total": len(rows) if rows else 0, "stats": stats, "hands": set(),
        "facts": facts, "slot": slot,
    }


def _highlights(game, sample):
    slot, facts = sample["slot"], sample["facts"]
    rows = []
    for key, label in SLOT_HIGHLIGHTS:
        value = slot.get(key)
        if value not in (None, ""):
            rows.append((label, _TAG.sub("", str(value)).strip()))
    stat_names = set(STATS.get(game, ()))
    for key, value in facts.items():
        if key in USED_FACTS or key in stat_names or isinstance(value, bool):
            continue
        text = str(value)
        if isinstance(value, (int, float)) or 0 < len(text) <= 18:
            rows.append((key, f"{value:,}" if isinstance(value, int) else text))
    return [{"label": k, "value": v} for k, v in rows[:MAX_HIGHLIGHTS] if v]


def _bisect_order(count):
    """先取首尾，再逐步对半取中点：时间不够时，已处理的快照也大致均匀覆盖整段历史。"""
    if count <= 2:
        return list(range(count))
    order, queue, seen = [0, count - 1], [(0, count - 1)], {0, count - 1}
    while queue:
        low, high = queue.pop(0)
        middle = (low + high) // 2
        if middle not in seen:
            seen.add(middle)
            order.append(middle)
        if middle - low > 1:
            queue.append((low, middle))
        if high - middle > 1:
            queue.append((middle, high))
    return order


def _distinct_nodes(repo, nodes, endpoint=None):
    """按时间排序，相邻内容完全相同的备份只留第一份。"""
    result, last_tree = [], None
    with Repo(str(repo)) as history:
        for node in sorted(reversed(nodes), key=lambda n: n["time"]):
            try:
                tree = history[node["id"].encode("ascii")].tree
            except (KeyError, ValueError):
                continue
            if tree != last_tree or node["id"] == endpoint:
                result.append(node)
            last_tree = tree
    return result


def _achievements(rows):
    rows = [r for r in rows or [] if isinstance(r.get("unlocked"), bool)]
    if not rows:
        return None
    done = sorted((r for r in rows if r["unlocked"] and r.get("unlocked_at")), key=lambda r: r["unlocked_at"])
    unlocked = sum(r["unlocked"] for r in rows)
    days = defaultdict(int)
    for row in done:
        days[row["unlocked_at"][:10]] += 1
    busiest = max(days.items(), key=lambda kv: kv[1], default=None)
    platinum = None
    if unlocked == len(rows):
        platinum = {"name": done[-1]["name"] if done else None, "time": done[-1]["unlocked_at"] if done else None,
                    "dated": len(done) == len(rows), "first": done[0]["unlocked_at"] if done else None}
    return {
        "platinum": platinum, "total": len(rows), "unlocked": unlocked, "dated": len(done),
        "recent": [{"time": r["unlocked_at"], "name": r["name"], "description": r.get("description") or ""}
                   for r in done[-12:]],
        "first": {"time": done[0]["unlocked_at"], "name": done[0]["name"]} if done else None,
        "busiest_day": {"date": busiest[0], "count": busiest[1]} if busiest and busiest[1] > 1 else None,
    }


def build_story(support, repo, nodes, tools_dir, game_name, *, budget=BUDGET_SECONDS, now=clock.monotonic,
                progress=None, endpoint=None, slot_index=None):
    distinct = _distinct_nodes(repo, nodes, endpoint)
    if not distinct or (endpoint is not None and distinct[-1]["id"] != endpoint):
        return None
    started = now()
    summaries = {}
    target = min(len(distinct), MAX_SNAPSHOTS)
    for position in _bisect_order(len(distinct)):
        if len(summaries) >= MAX_SNAPSHOTS or (len(summaries) >= 2 and now() - started > budget):
            break
        if progress:
            # 备份太多时会按时间上限提前收尾，进度取「已解析比例」和「已用时间比例」中较大的一个。
            done = max(len(summaries) / target, min(1.0, (now() - started) / budget))
            progress(0.05 + 0.85 * done, "解析存档")
        try:
            summaries[position] = support.module.summarize(repo, distinct[position]["id"], tools_dir)
        except (OSError, ValueError, KeyError):
            continue
    if not summaries or (endpoint is not None and len(distinct) - 1 not in summaries):
        return None
    complete = len(summaries) == len(distinct)
    if progress:
        progress(0.93, "整理时间线")

    seconds_by_label = defaultdict(int)
    candidates = []
    for position in sorted(summaries):
        moment = distinct[position]["time"]
        for slot in summaries[position].get("slots") or []:
            if slot_index is not None and slot.get("index") != slot_index:
                continue
            sample = _sample(support.id, moment, slot)
            if sample is None:
                continue
            candidates.append((position, slot.get("label"), sample))
            seconds_by_label[slot.get("label")] = max(seconds_by_label[slot.get("label")], sample["seconds"])
    if not candidates:
        return None
    if endpoint is not None:
        final = [row for row in candidates if row[0] == len(distinct) - 1]
        if not final:
            return None
        _, label, last = max(final, key=lambda row: row[2]["seconds"])
    else:
        label = max(seconds_by_label, key=seconds_by_label.get)
        last = None

    samples, top = [], 0
    for _, key, sample in candidates:
        if key != label or sample["seconds"] < top or (last is not None and sample["seconds"] > last["seconds"]):
            continue  # 回档得到的旧进度不计入时间线
        top = sample["seconds"]
        samples.append(sample)
    last_summary = summaries[max(summaries)]
    last = samples[-1]
    core = build_core(samples, STATS.get(support.id, ()), dense=complete or len(samples) >= len(distinct) * 0.8)

    facts = last["facts"]
    name = next((str(facts[key]) for key in CHARACTER_FACTS if facts.get(key)), None)
    if name is None and label:
        tail = str(label).split(" · ", 1)[-1]
        name = tail if tail != label and tail else game_name
    count = next((v for k, v in facts.items() if k in ("击败 Boss", "大型怪物讨伐") and _int(v) is not None), None)
    if not core["bosses_done"] and count:
        core["bosses_done"] = count
    return {
        **core, "game": game_name, "character": name or game_name,
        "highlights": _highlights(support.id, last),
        "coverage": {"snapshots": len(summaries), "distinct": len(distinct), "complete": complete},
        "regions": None, "collected": None, "covenants": [], "losses": [],
        "achievements": _achievements(last_summary.get("achievements")),
    }
