"""Progress from a validated Dark Souls III character's event flags."""

import json
from functools import cache
from pathlib import Path


@cache
def _tables():
    return json.loads(Path(__file__).with_name("progress_data.json").read_text(encoding="utf-8"))


def respawn_name(entity_id):
    return _tables()["respawns"].get(str(entity_id), f"复活点 {entity_id}")


def boss_rows(flag_at):
    tables = _tables()
    rows = []
    for boss_id, name, area_id, current, _ in tables["bosses"]:
        if current is None:
            continue
        area = tables["areas"][area_id]
        rows.append({
            "id": boss_id, "name": name, "area_id": area_id, "area": area, "group": area,
            "unlocked": flag_at(*current),
        })
    return rows


def build_progress(flag_at, *, covenant_id=None):
    tables = _tables()
    areas = tables["areas"]
    current = boss_rows(flag_at)
    defeated = {boss["id"] for boss in current if boss["unlocked"]}
    boss_history = [
        {"id": boss_id, "name": name, "unlocked": boss_id in defeated or flag_at(*historical)}
        for boss_id, name, _, _, historical in tables["bosses"]
    ]
    prior_victories = {boss["id"] for boss in boss_history if boss["unlocked"]} - defeated
    for boss in current:
        if boss["id"] in prior_victories:
            boss["detail"] = "本周目未击败 · 曾击败"

    bonfires = [
        {"id": fire_id, "name": name, "area_id": area_id, "area": areas[area_id],
         "discovered": flag_at(offset, bit)}
        for area_id, fires in tables["bonfires"].items()
        for offset, bit, fire_id, name in fires
    ]
    explored = {fire["area_id"] for fire in bonfires if fire["discovered"]}
    world = {
        "bonfires": bonfires,
        "areas": [{"id": area_id, "name": name} for area_id, name in areas.items() if area_id in explored],
    }
    exploration = []
    for area_id, pickups in tables["pickups"].items():
        items = [
            {"name": name, "owned": flag_at(offset, bit), "journey_note": hint}
            for offset, bit, name, hint in pickups
        ]
        exploration.append({
            "id": area_id, "name": areas[area_id], "items": items,
            "value": sum(item["owned"] for item in items), "target": len(items),
        })

    quests = []
    for npc_id, name, dlc, rewards in tables["npc_rewards"]:
        obtained = [reward for offset, bit, reward in rewards if flag_at(offset, bit)]
        quests.append({
            "id": npc_id, "name": name, "dlc": dlc,
            "status": f"已取得：{'、'.join(dict.fromkeys(obtained))}" if obtained else None,
        })

    covenants = []
    for name, emblem_id, marks in tables["covenants"]:
        active = emblem_id == covenant_id
        evidence = [rank for offset, bit, rank in marks if flag_at(offset, bit)]
        covenants.append({"name": name, "active": active, "joined": True if active or evidence else None,
                          "rank": max(evidence, default=0) or None})

    placed = [name for name, offset, bit in tables["lords"] if flag_at(offset, bit)]
    endings = [name for name, offset, bit, verified in tables["endings"] if verified and flag_at(offset, bit)]
    possible = [name for name, offset, bit, verified in tables["endings"] if not verified and flag_at(offset, bit)]
    victory_count = sum(boss["unlocked"] for boss in boss_history)
    lord_status = f"{len(placed)}/{len(tables['lords'])}"
    facts = {
        "累计击败过的 Boss": f"{victory_count}/{len(boss_history)}",
        "本周目归位薪王": f"{lord_status} · {'、'.join(placed)}" if placed else lord_status,
        "历次结局": "、".join(endings) if endings else "无可确认记录",
    }
    if possible:
        facts["待核实的结局标记"] = "、".join(possible)
    return {
        "boss_progress": current,
        "boss_history": boss_history,
        "world_progress": world,
        "exploration_collections": exploration,
        "npc_quests": quests,
        "covenants": covenants,
        "facts": facts,
    }
