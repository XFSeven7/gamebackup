"""Format one character's parsed live save as Markdown for sharing."""

import re


def format_game_state(game_name, summary, slot_index, captured_at):
    slots = summary.get("slots") or []
    slot = next((row for row in slots if row["index"] == slot_index), None)
    if slot is None:
        raise ValueError("当前存档里找不到所选存档槽，请刷新游戏进度后重试。")
    labels = (summary.get("support_layout") or {}).get("labels") or {}
    lines = [
        f"# {game_name} · 当前游戏状态", "",
        f"- 读取时间：{captured_at}",
        "- 数据来源：游戏当前存档",
        f"- 存档槽：{slot['label']}",
        "", "请根据以下存档状态告诉我接下来可以做什么。遇到未确认或未列出的状态，请明确说明。",
    ]

    def section(title, entries):
        entries = list(entries)
        if entries:
            lines.extend(("", f"## {title}", "", *(f"- {entry}" for entry in entries)))

    def names(rows, field, value):
        return "、".join(row.get("display_name") or row["name"] for row in rows if row.get(field) is value)

    def statuses(rows, field, captions):
        for value, caption in zip((True, False, None), captions):
            if matched := names(rows, field, value):
                yield f"{caption}：{matched}"

    facts = {
        **(slot.get("facts") or {}),
        "重生点" if slot.get("facts") else "地点": slot.get("location"),
        "游玩时长": slot.get("play_time"),
        "难度": re.sub(r"</?(?:ICON|COLOR)\b[^>]*>", "", str(slot.get("difficulty") or ""), flags=re.I),
        "当前目标": slot.get("goal"),
        "红魂": slot.get("souls"),
        "游戏保存时间": slot.get("saved_at"),
    }
    section("角色与进度", (f"{key}：{value}" for key, value in facts.items() if value is not None and value != ""))

    bosses = slot.get("boss_progress") or []
    section(labels.get("boss", "Boss 进度"), [
        *statuses(bosses, "unlocked", (
            labels.get("bossCompleted", "已完成"), labels.get("bossPending", "未完成"), "未确认",
        )),
        *(f"{row.get('display_name') or row['name']}：{detail[0]}"
          for row in bosses if (detail := (row.get("detail") or "").splitlines())),
    ])
    route = summary.get("region_route") or {}
    suggested = next((row["name"] for row in route.get("nodes", [])
                      if row["id"] == slot.get("region_route_next")), None)
    if suggested:
        section("推图路线", [f"存档助手建议推进：{suggested}"])

    world = slot.get("world_progress") or {}
    visited = "、".join(row["name"] for row in world.get("areas") or [])
    fires = world.get("bonfires") or []
    section("探索进度", [
        *([f"已到访区域：{visited}"] if visited else []),
        *([f"传送菜单：{'可用' if world['warp_available'] else '不可用'}"]
          if isinstance(world.get("warp_available"), bool) else []),
        *statuses(fires, "discovered", ("篝火已点燃", "篝火未点燃", "篝火未确认")),
        *([f"已解锁传送点：{warp}"] if (warp := names(fires, "warp_unlocked", True)) else []),
    ])
    section("NPC 支线", (
        f"{row['name']}：{' · '.join(filter(None, (row.get('status'), row.get('current_location'), row.get('dialogue')))) or '未确认'}"
        for row in slot.get("npc_quests") or []
    ))

    loadout = slot.get("loadout") or {}
    for key, title in (("equipment", "当前装备"), ("spells", "已记忆法术")):
        section(title, (f"{row['slot']}：{row['name']}" for row in loadout.get(key) or [] if row.get("name")))
    section("誓约", (
        f"{row['name']}：{'当前誓约' if row.get('active') else '已加入'}"
        + (f" · 阶级 {row['rank']}" if row.get("rank") is not None else "")
        + (f" · 已献祭 {row['offerings']}" if row.get("offerings") is not None else "")
        for row in slot.get("covenants") or [] if row.get("active") or row.get("joined")
    ))

    def item_list(rows):
        return "、".join(
            f"{row.get('display_name') or row['name']} ×{row['quantity']}"
            for row in rows if row.get("quantity", 0) > 0
        )

    inventory = slot.get("inventory") or {}
    for place, title in (("pouch", "背包"), ("box", "木箱")):
        section(title, (f"{group['name']}：{items}" for group in inventory.get(place) or []
                        if (items := item_list(group["items"]))))
    if not inventory and (items := item_list(slot.get("items") or [])):
        section("背包", [items])

    def collections(groups, pending_label):
        for group in groups:
            value = group.get("value")
            progress = f"{value}/{group['target']}" if value is not None else "进度未确认"
            yield f"{group['name']} · {progress}"
            for value, caption in ((False, pending_label), (None, "未确认")):
                if matched := names(group.get("items") or [], "owned", value):
                    yield f"  {caption}：{matched}"

    section("本周目探索收集", collections(slot.get("exploration_collections") or [], "尚未拾取"))
    section("角色成就收集", collections(slot.get("achievement_collections") or [], "尚缺"))
    achievements = summary.get("achievements") or []
    unlocked = sum(row.get("unlocked") is True for row in achievements)
    known = sum(isinstance(row.get("unlocked"), bool) for row in achievements)
    section(labels.get("achievementScope", "本地成就"), [
        f"已确认解锁 {unlocked}/{len(achievements)} 项" if known else "成就状态未读取",
        *statuses(achievements, "unlocked", ("已解锁", "尚未解锁", "状态未读取")),
    ])
    return "\n".join(lines) + "\n"
