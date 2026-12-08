"""生成 README 截图用的虚构旅途回顾（角色和数据都是编的，不来自任何真实存档）。

用法：python docs/readme-demo/demo_recap.py 输出.html
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from recap_engine import build_core  # noqa: E402
from recap_story import story_html  # noqa: E402

BOSSES = [
    ("不死院恶魔", "北方不死院", 3), ("牛头恶魔", "城外不死镇（上层）", 9), ("钟之石像鬼", "不死教区", 14),
    ("羊头恶魔", "城外不死镇（下层）", 6), ("贪食魔龙", "底层", 4), ("月光蝶", "黑森林庭院", 11),
    ("巨狼希夫", "黑森林庭院", 21), ("混沌魔女克拉格", "病村", 17), ("小隆德四王", "小隆德遗迹", 38),
    ("钢铁巨偶", "塞恩古城", 49), ("龙骑士奥恩斯坦与杀戮者史莫", "亚诺尔隆德", 27), ("乌薪王葛温", "最初之火", 31),
]
STATS = ("体力", "记忆力", "持久力", "力量", "敏捷", "抗性", "智力", "信仰")


def build() -> dict:
    rng = random.Random(11)
    start = datetime(2026, 2, 6, 21, 10)
    samples, wins, deaths, seconds, level = [], {}, 0, 0, 6
    stats = dict(zip(STATS, (11, 8, 12, 13, 13, 11, 9, 9)))
    clock = start
    queue = list(BOSSES)
    weapons = ["长剑 +0", "黑骑士剑 +3", "黑骑士戟 +5"]
    while queue:
        samples.append({"time": int(clock.timestamp()), "seconds": seconds, "deaths": deaths, "level": level,
                        "journey": 1, "ending": None, "wins": dict(wins), "total": len(BOSSES), "stats": dict(stats),
                        "hands": {weapons[min(len(wins) // 4, 2)], "图纹盾 +2"}})
        step = rng.randint(6, 15) * 60
        seconds += step
        deaths += rng.randint(0, 4)
        if rng.random() < 0.22 and queue:
            name, group, cost = queue.pop(0)
            deaths += cost
            wins[name] = {"group": group, "achievement": False}
            level += rng.randint(3, 9)
            key = rng.choice(STATS)
            stats[key] = min(60, stats[key] + rng.randint(3, 9))
        clock += timedelta(minutes=step // 60 + 2)
        if rng.random() < 0.12:
            clock += timedelta(hours=rng.choice((9, 14, 20)))
    samples.append({**samples[-1], "time": int(clock.timestamp()), "seconds": seconds, "deaths": deaths,
                    "level": level, "wins": dict(wins), "stats": dict(stats)})
    core = build_core(samples, STATS)
    achievements = {
        "platinum": None, "total": 41, "unlocked": 27, "dated": 27, "busiest_day": {"date": "2026-02-09", "count": 6},
        "first": None,
        "recent": [{"time": "2026-02-12 23:40", "name": "龙之锻造", "description": "取得第一把龙武器"},
                   {"time": "2026-02-13 00:18", "name": "大魔法师", "description": "取得所有的咒术"}],
    }
    return {**core, "campfire": True, "game": "黑暗之魂：重制版", "character": "无名的不死人",
            "regions": None, "collected": None, "covenants": [], "losses": [], "achievements": achievements}


def main() -> None:
    receipt = {"backups": 187, "repo_size": "212 MB", "generated_at": "2026-02-14", "icon": ""}
    Path(sys.argv[1]).write_text(story_html(build(), receipt), encoding="utf-8")


if __name__ == "__main__":
    main()
