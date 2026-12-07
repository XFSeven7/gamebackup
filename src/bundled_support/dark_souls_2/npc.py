"""Read NPC milestones established by Scholar's talk and event scripts."""

from .world import event_flags

# (route step, flag, saved fact, spoken dialogue area). A missing step or area
# keeps the correlated state out of the checklist or dialogue record.
_RULES = {
    "herald": (("flask", 102090, "已收到原素瓶", "如蜜 · 领取原素瓶"),
               ("feather", 102096, "已收到老旧羽毛", "卫龙巢穴 · 领取老旧羽毛")),
    "melentia": (("move", 102521, "已记录迁往如蜜", None),),
    "lenigrast": (("unlock", 102660, "已打开铁匠铺门", None),),
    "cale": (("key", 102471, "已取得废屋钥匙", "巨人陨落之森 · 领取废屋钥匙"),
             (None, 102462, "已记录移居如蜜", None),
             ("map", 102470, "已收到凯尔的装备", "如蜜 · 地图支线赠礼")),
    "licia": ((None, 102765, "已记录迁往如蜜", None),),
    "lucatiel": (("wharf", 102482, "已在密港交谈", "密港"),
                 ("bastille", 102480, "已在遗忘囚笼交谈", "遗忘囚笼"),
                 ("earthen", 102481, "已在堆土塔交谈", "堆土塔"),
                 ("gulch", 102483, "已在黑溪谷交谈", "黑溪谷"),
                 ("reward", 102497, "已收到卢卡提耶的装备", "安第尔之馆 · 支线赠礼")),
    "carhillion": ((None, 102722, "已记录迁往如蜜", None),
                   (None, 102720, "已收到卡里昂的赠礼", None)),
    "mcduff": (("ember", 102680, "已交付余烬", "遗忘囚笼 · 交付余烬"),
               ("reward", 102681, "已收到麦道夫的赠礼", None)),
    "straid": (("rescue", 102741, "已解除石化", None),
               (None, 102740, "已收到史垂德的装备", None)),
    "benhart": (("joy", 102435, "已学会班荷特的动作", None),
                ("reward", 102420, "已收到班荷特的装备", "支线赠礼")),
    "rosabeth": (("rescue", 102640, "已解除石化", None),
                 ("move", 102650, "已记录迁往如蜜", None)),
    "felkin": (("gift", 102780, "已收到菲尔金的赠礼", None),),
    "chloanne": (("move", 102625, "已记录迁往如蜜", None),),
    "gilligan": (("ladder", 102160, "已架起堆土塔的梯子", "堆土塔 · 搭梯交易"),
                 (None, 102165, "已记录移居如蜜", None),
                 ("pit", (102170, 102171, 102172), "已有如蜜大坑搭梯记录", None)),
    "ornifex": (("free", 102841, "已解救欧尼菲克斯并推进她的转移", "虚影森林 · 救援"),
                (None, 102850, "已领取免费武器", None)),
    "grandahl": (("shaded", 102333, "已在虚影森林交谈", "虚影森林"),
                  ("gulch", 102331, "已在黑溪谷交谈", "黑溪谷"),
                  ("castle", 102332, "已在王城交谈", "王城多兰古雷格"),
                  (None, 102321, "已加入黑暗朝圣者", None)),
    "navlaan": ((None, 102810, "牢门已释放，委托路线受影响", None),
                 ("release_spell", 102804, "已领取最后一项委托奖励", "安第尔之馆 · 支线赠礼")),
}


def npc_evidence(world):
    requested = {102810}
    for rules in _RULES.values():
        for _, flags, _, _ in rules:
            requested.update(flags if isinstance(flags, tuple) else (flags,))
    states = event_flags(world, requested)
    rows = []
    for npc, rules in _RULES.items():
        status, dialogue, completed = [], [], []
        for step, flags, text, conversation in rules:
            flags = flags if isinstance(flags, tuple) else (flags,)
            if not any(states.get(flag) is True for flag in flags):
                continue
            status.append(text)
            if conversation:
                dialogue.append(conversation)
            if step:
                completed.append(step)
        if status:
            row = {"id": npc, "status": " · ".join(status), "confirmed_steps": completed,
                   "blocked": npc == "navlaan" and states.get(102810) is True and "release_spell" not in completed}
            if dialogue:
                row["dialogue"] = "、".join(dialogue)
            rows.append(row)
    return rows
