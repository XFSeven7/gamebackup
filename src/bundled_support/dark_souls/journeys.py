"""Boss progress and death-count intervals on a single backup lineage."""


def boss_arrival_message(slot_index, journey, boss):
    return f"开始挑战：{boss}（第 {journey} 周目，存档槽 {slot_index + 1}）"


def build_journeys(samples):
    journeys = {}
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
                if boss in arrivals:
                    row["deaths"][boss] = {"count": deaths - arrivals[boss], "from": "arrival"}
                elif previous_victory is not None:
                    row["deaths"][boss] = {"count": deaths - previous_victory, "from": "previous_victory"}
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

    return [journeys[number] for number in sorted(journeys, reverse=True)]
