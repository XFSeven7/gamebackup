"""Boss progress and death-count intervals on a single backup lineage."""


def boss_arrival_message(slot_index, journey, boss):
    return f"开始挑战：{boss}（第 {journey} 周目，存档槽 {slot_index + 1}）"


def build_death_timeline(slots):
    points = [(-1, "角色开始", 0)]
    last = None
    previous = None
    for position, slot in enumerate(slots):
        facts = slot["facts"] if slot else {}
        deaths = facts.get("死亡次数")
        if deaths is None:
            continue
        journey = facts.get("当前周目")
        bosses = slot["boss_progress"]
        victories = [boss["name"] for boss in bosses or [] if boss["unlocked"]]
        readable = journey is not None and bosses is not None
        previous_journey = previous[2] if previous else None
        progress_reset = readable and previous_journey is not None and (
            journey < previous_journey
            or (journey == previous_journey and not set(previous[3]).issubset(victories))
        )
        if last and (deaths < last[1] or progress_reset):
            points = [points[0], (position, "记录中断后的首份可读备份", deaths)]
            previous = None
        last = position, deaths
        if not readable:
            continue

        if previous and journey != previous[2]:
            old_position, old_deaths, old_journey, _ = previous
            if points[-1][0] < old_position:
                points.append((old_position, f"第 {old_journey} 周目末份可读备份", old_deaths))
            points.append((position, f"第 {journey} 周目首份可读备份", deaths))
        elif previous:
            wins = [name for name in victories if name not in previous[3]]
            if wins:
                points.append((position, f"第 {journey} 周目首次确认击败{'、'.join(wins)}", deaths))
        elif position > points[-1][0] and (journey != 1 or victories):
            points.append((position, f"第 {journey} 周目首份可读备份", deaths))
        previous = position, deaths, journey, victories

    if last is None:
        return None
    current = last[0] == len(slots) - 1
    if points[-1][0] < last[0]:
        points.append((last[0], "所选存档" if current else "末份可读备份", last[1]))
    intervals = [{"start": start[1], "end": end[1], "count": end[2] - start[2]}
                 for start, end in zip(points, points[1:])]
    return {"total": last[1], "current": current, "intervals": intervals}


def build_journeys(samples):
    journeys = {}
    observations = {}
    counted_intervals = {}
    last_counter = (0, 0)
    continuous_counter = True
    previous = None
    previous_victory = None
    arrivals = {}
    for slot, message in samples:
        journey = slot["facts"].get("当前周目") if slot else None
        if journey is None or slot["boss_progress"] is None:
            previous = previous_victory = None
            arrivals.clear()
            continue

        bosses = slot["boss_progress"]
        deaths = slot["facts"].get("死亡次数")
        if deaths is not None:
            continuous_counter &= journey >= last_counter[0] and deaths >= last_counter[1]
            first, _ = observations.get(journey, (deaths, deaths))
            observations[journey] = (first, deaths)
            last_counter = (journey, deaths)
        victories = {boss["name"] for boss in bosses if boss["unlocked"]}
        row = journeys.setdefault(journey, {"journey": journey, "bosses": [], "deaths": {}, "arrivals": []})
        row["bosses"] = bosses
        old_journey, old_deaths, old_victories = previous or (None, None, set())
        if (old_journey is not None and journey == old_journey + 1
                and slot["facts"].get("上一周目结局") in ("传火", "黑暗之王")):
            # The ending confirms Gwyn's victory even if NG+ began before the next backup.
            old_row = journeys[old_journey]
            old_row["bosses"] = [dict(boss, unlocked=True) if boss["name"] == "乌薪王葛温" else boss
                                 for boss in old_row["bosses"]]
            old_row["arrivals"] = []
        comparable = (journey == old_journey and deaths is not None and old_deaths is not None
                      and deaths >= old_deaths and old_victories <= victories)
        if not comparable:
            previous_victory = None
            arrivals.clear()
        else:
            new_victories = victories - old_victories
            if len(new_victories) == 1:
                boss = next(iter(new_victories))
                arrival = arrivals.get(boss)
                total = deaths - previous_victory if previous_victory is not None else None
                challenge = deaths - arrival if arrival is not None else None
                if total is not None or challenge is not None:
                    row["deaths"][boss] = {
                        "total": total, "challenge": challenge,
                        # Older app versions display only one interval per boss.
                        "count": challenge if challenge is not None else total,
                        "from": "arrival" if challenge is not None else "previous_victory",
                    }
                    covered = max(count for count in (total, challenge) if count is not None)
                    counted_intervals[journey, boss] = (deaths - covered, deaths)
                previous_victory = deaths
            elif new_victories:
                previous_victory = None

        row["deaths"] = {boss: count for boss, count in row["deaths"].items() if boss in victories}
        for boss in victories:
            arrivals.pop(boss, None)
        if deaths is not None and message.startswith("开始挑战："):
            for boss in bosses:
                name = boss["name"]
                if not boss["unlocked"] and message == boss_arrival_message(slot["index"], journey, name):
                    arrivals.setdefault(name, deaths)
                    break
        row["arrivals"] = list(arrivals)
        previous = journey, deaths, victories

    if continuous_counter:
        _add_death_totals(journeys, observations, counted_intervals)
    return [journeys[number] for number in sorted(journeys, reverse=True)]


def _add_death_totals(journeys, observations, counted_intervals):
    previous_journey = None
    previous_end = 0
    for journey, (first, end) in sorted(observations.items()):
        start = 0 if journey == 1 else first
        intervals = sorted(counted_intervals[journey, boss] for boss in journeys[journey]["deaths"])
        # An overlapping death is counted once in the playthrough summary.
        covered = 0
        covered_end = start
        for left, right in intervals:
            covered += max(0, right - max(left, covered_end))
            covered_end = max(covered_end, right)
        totals = {"observed": end - start, "covered": covered, "unassigned": end - start - covered}
        if start > previous_end:
            totals["gap"] = {"from_journey": previous_journey, "count": start - previous_end}
        journeys[journey]["death_totals"] = totals
        previous_journey, previous_end = journey, end
