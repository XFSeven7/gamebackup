"""游戏总结报告：把一款游戏的备份历史和存档进度整理成一页可保存的年度报表式页面。"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from html import escape

_TAG = re.compile(r"</?(?:ICON|COLOR)\b[^>]*>", re.I)
GITHUB_URL = "https://github.com/XFSeven7/gamebackup"
THANKS_BEFORE, THANKS_LINK, THANKS_AFTER = "谢谢你，让", "存档助手", "一直守护你的存档。"
MAX_SLOTS = 6
MAX_MILESTONES = 12


def _day(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def history_stats(nodes: list[dict]) -> dict:
    """只用备份节点统计，适用于任意手动添加的存档目录。"""
    times = sorted(int(n["time"]) for n in nodes)
    stats = {"backups": len(nodes), "first": None, "last": None, "span_days": 0, "active_days": 0,
             "busiest_day": None, "auto": sum(bool(n.get("auto")) for n in nodes),
             "manual": sum(not n.get("auto") and not n.get("fork") for n in nodes),
             "forks": sum(bool(n.get("fork")) for n in nodes), "months": [], "milestones": []}
    if not times:
        return stats
    days = Counter(_day(t) for t in times)
    busiest, count = days.most_common(1)[0]
    months = Counter(_day(t)[:7] for t in times)
    first, last = datetime.fromtimestamp(times[0]), datetime.fromtimestamp(times[-1])
    stats.update(
        first=first.strftime("%Y-%m-%d %H:%M"), last=last.strftime("%Y-%m-%d %H:%M"),
        span_days=(last.date() - first.date()).days + 1, active_days=len(days),
        busiest_day={"date": busiest, "backups": count},
        months=[{"month": m, "backups": months[m]} for m in sorted(months)],
    )
    marked = [n for n in sorted(nodes, key=lambda n: n["time"]) if n.get("tags") or n.get("note")]
    stats["milestones"] = [
        {"time": datetime.fromtimestamp(n["time"]).strftime("%Y-%m-%d %H:%M"),
         "title": "、".join(n.get("tags") or []) or (n.get("message") or "").removeprefix("[fork]").strip(),
         "note": n.get("note") or ""}
        for n in marked[-MAX_MILESTONES:]
    ]
    return stats


def _slot_highlights(slot: dict) -> dict:
    bosses = slot.get("boss_progress") or []
    facts = {k: v for k, v in (slot.get("facts") or {}).items() if v not in (None, "")}
    for key, value in (("游玩时长", slot.get("play_time")), ("所在地点", slot.get("location")),
                       ("难度", _TAG.sub("", str(slot.get("difficulty") or "")))):
        if value:
            facts.setdefault(key, value)
    return {
        "label": slot.get("label") or "存档槽",
        "facts": {str(k): str(v) for k, v in facts.items()},
        "bosses_done": sum(row.get("unlocked") is True for row in bosses),
        "bosses_total": len(bosses),
        "npcs": sum(1 for row in slot.get("npc_quests") or [] if row.get("status")),
    }


def game_highlights(summary: dict | None) -> dict | None:
    """从游戏摘要中取出报告用的亮点；游戏不支持或读取失败时返回 None。"""
    if not summary:
        return None
    achievements = summary.get("achievements") or []
    labels = (summary.get("support_layout") or {}).get("labels") or {}
    return {
        "slots": [_slot_highlights(s) for s in (summary.get("slots") or [])[:MAX_SLOTS]],
        "boss_label": labels.get("boss", "Boss 进度"),
        "achievement_label": labels.get("achievementScope", "成就"),
        "achievements_unlocked": sum(row.get("unlocked") is True for row in achievements),
        "achievements_total": len(achievements),
        "achievements_known": any(isinstance(row.get("unlocked"), bool) for row in achievements),
    }


def build_recap(name: str, nodes: list[dict], repo_bytes: int, save_bytes: int, size_text,
                summary: dict | None, summary_source: str, generated_at: datetime) -> dict:
    return {
        "name": name,
        "generated_at": generated_at.strftime("%Y-%m-%d %H:%M"),
        "history": history_stats(nodes),
        "repo_size": size_text(repo_bytes),
        "save_size": size_text(save_bytes),
        "reclaimable": size_text(repo_bytes),
        "game": game_highlights(summary),
        "game_source": summary_source,
    }


_CSS = """
:root{color-scheme:light dark;--bg:#f4f1ea;--card:#fff;--text:#1d1b18;--muted:#6f6a60;--accent:#b4531f;--line:#e4ded2}
@media (prefers-color-scheme:dark){:root{--bg:#161412;--card:#201d1a;--text:#f0ebe2;--muted:#9a9488;--accent:#e08a52;--line:#33302b}}
*{box-sizing:border-box}body{margin:0;padding:24px 16px;background:var(--bg);color:var(--text);
font:15px/1.6 "Microsoft YaHei",system-ui,sans-serif}
main{max-width:760px;margin:0 auto}h1{margin:0;font-size:28px}h2{margin:28px 0 12px;font-size:18px}
.icon{border-radius:12px;margin-bottom:10px}
.sub{color:var(--muted);margin:4px 0 20px}
.hero{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card b{display:block;font-size:24px;white-space:nowrap;color:var(--accent);line-height:1.2}.card span{color:var(--muted);font-size:13px}
.bars{display:flex;align-items:flex-end;gap:4px;height:110px;padding:8px 0}
.bar{flex:0 1 44px;min-width:6px;background:var(--accent);border-radius:3px 3px 0 0;opacity:.85}
.axis{display:flex;justify-content:space-between;color:var(--muted);font-size:12px}
ul{margin:0;padding-left:20px}li{margin:4px 0}.muted{color:var(--muted)}
table{width:100%;border-collapse:collapse}td{padding:6px 0;border-bottom:1px solid var(--line);vertical-align:top}
td:first-child{color:var(--muted);width:34%}footer{margin-top:32px;color:var(--muted);font-size:12px}
.thanks{margin-top:18px;color:var(--muted);font-size:13px}.thanks a{color:var(--accent)}
"""


def thanks_sentence() -> str:
    """感谢语；「存档助手」是项目地址的链接。应用内由外层窗口接管点击，保存出的网页直接在浏览器打开。"""
    return (f'{escape(THANKS_BEFORE)}<a id="gh" href="{GITHUB_URL}" target="_blank" rel="noopener noreferrer" '
            f'title="{escape(GITHUB_URL)}">{escape(THANKS_LINK)}</a>{escape(THANKS_AFTER)}')


def thanks_html() -> str:
    return f'<p class="thanks">{thanks_sentence()}</p>'


LINK_SCRIPT = (
    "(function(){var a=document.getElementById('gh');if(!a||window.parent===window)return;"
    "a.addEventListener('click',function(e){e.preventDefault();window.parent.postMessage({gamebackupOpen:'repository'},'*')})})();"
)


def _card(value, caption) -> str:
    return f'<div class="card"><b>{escape(str(value))}</b><span>{escape(caption)}</span></div>'


def recap_html(recap: dict) -> str:
    h, game = recap["history"], recap["game"]
    icon = recap.get("icon")
    parts = [(f'<img class="icon" src="{escape(icon, quote=True)}" alt="" width="48" height="48">' if icon else "")
             + f"<h1>{escape(recap['name'])} · 游戏总结</h1>",
             f'<p class="sub">生成于 {escape(recap["generated_at"])}'
             + (f" · 游玩记录 {escape(h['first'][:10])} 至 {escape(h['last'][:10])}" if h["first"] else "")
             + (f" · {escape(recap['game_source'])}" if recap["game_source"] else "")
             + "</p>"]
    cards = [_card(h["backups"], "份备份"), _card(h["active_days"], "个有存档的日子"),
             _card(h["span_days"], "天跨度"), _card(recap["repo_size"], "备份占用")]
    if h["busiest_day"]:
        cards.append(_card(h["busiest_day"]["date"][5:] if h["busiest_day"]["date"][:4] == h["last"][:4] else h["busiest_day"]["date"], f"最勤的一天（{h['busiest_day']['backups']} 份）"))
    cards.append(_card(f"{h['manual']} / {h['auto']}", "手动 / 自动备份"))
    parts.append(f'<div class="hero">{"".join(cards)}</div>')

    if game:
        for slot in game["slots"]:
            rows = list(slot["facts"].items())
            if slot["bosses_total"]:
                rows.append((game["boss_label"], f"{slot['bosses_done']} / {slot['bosses_total']}"))
            if slot["npcs"]:
                rows.append(("已记录的 NPC 支线", str(slot["npcs"])))
            table = "".join(f"<tr><td>{escape(k)}</td><td>{escape(v)}</td></tr>" for k, v in rows)
            parts.append(f"<h2>{escape(slot['label'])}</h2><div class=\"card\"><table>{table}</table></div>")
        if game["achievements_known"]:
            parts.append(f"<h2>{escape(game['achievement_label'])}</h2><div class=\"card\"><b>"
                         f"{game['achievements_unlocked']} / {game['achievements_total']}</b>"
                         f"<span>已确认解锁</span></div>")
    elif recap.get("summary_available"):
        parts.append('<p class="muted">这份存档暂无可展示的游戏进度。</p>')
    else:
        parts.append('<p class="muted">这个游戏暂无专用解析，报告只包含备份历史统计。</p>')

    if h["months"]:
        top = max(m["backups"] for m in h["months"])
        bars = "".join(f'<div class="bar" title="{m["month"]}：{m["backups"]} 份" '
                       f'style="height:{max(4, round(m["backups"] / top * 100))}%"></div>' for m in h["months"][-24:])
        parts.append(f'<h2>每月备份</h2><div class="card"><div class="bars">{bars}</div><div class="axis">'
                     f'<span>{escape(h["months"][-24:][0]["month"])}</span><span>{escape(h["months"][-1]["month"])}</span></div></div>')
    if h["milestones"]:
        items = "".join(f"<li><b>{escape(m['title'] or '标记节点')}</b> <span class=\"muted\">{escape(m['time'])}</span>"
                        + (f"<br>{escape(m['note'])}" if m["note"] else "") + "</li>" for m in h["milestones"])
        parts.append(f"<h2>你标记过的时刻</h2><div class=\"card\"><ul>{items}</ul></div>")
    parts.append(f'<footer>所选存档 {escape(recap["save_size"])}，备份历史占用 {escape(recap["repo_size"])}。'
                 "由存档助手生成。</footer>" + thanks_html())
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{escape(recap['name'])} 游戏总结</title><style>{_CSS}</style></head>"
            f"<body><main>{''.join(parts)}</main><script>{LINK_SCRIPT}</script></body></html>")
