"""Recommended NPC routes, matched against persistent flags for one journey."""

# https://github.com/Grimrukh/soulstruct-vanilla/tree/main/darksouls1r/events
# https://darksouls.wikidot.com/npcs
def quest_routes(is_set):
    def has(*flags):
        return is_set is not None and any(is_set(flag) for flag in flags)

    def step(id, text, done=False, priority=0, missed=False):
        return {"id": id, "text": text, "done": done, "priority": priority, "missed": missed}

    def route(id, names, goal, note, steps, blocked=False, track=""):
        return {"id": id, "names": names, "goal": goal, "note": note,
                "steps": steps, "blocked": blocked, "track": track}

    betrayal = has(11020100, 11020101)
    lautrec_window_closed = betrayal or has(1575, 1577, 1578)
    solaire_safe = has(1003, 1012)
    solaire_lost = has(1002, 1005, 1011)
    rhea_saved = has(1174, 1175, 1181)
    rhea_lost = has(1177, 1180)
    onion_survived = has(1507, 1511, 11410593, 11320591)
    onion_lost = has(1505, 1506, 1512, 1513, 11410594) and not onion_survived
    at_izalith = has(1503, 1504)
    vessel_placed = has(11800100)
    kaathe_appeared = has(1671, 1672, 1673, 1674, 11600594)
    kaathe_joined = has(11600594)
    kaathe_lost = not kaathe_joined and (has(1677, 1678) or (vessel_placed and not kaathe_appeared))
    sif_saved = has(11210021, 11215042)
    sif_scene = has(11200000) and sif_saved and not has(11200002)
    sif_lost = has(11200002, 5) and not sif_scene

    return [
        route("lautrec", ("卡利姆的罗特雷克", "系火女安娜塔西亚"),
              "救出系火女 · 太阳徽章与罗特雷克套装",
              "想看复仇剧情就让罗特雷克离开祭祀场。取回的安娜塔西亚灵魂要拿回她的牢房，用来复活她。",
              [
                  step("free", "在不死教区用神秘钥匙或万能钥匙打开罗特雷克的牢门。",
                       has(11010190, 1571, 50000150), 90 if has(1570) else 0, lautrec_window_closed),
                  step("medal", "回传火祭祀场找罗特雷克交谈，领取太阳徽章。",
                       has(50000150), 95 if has(1572, 1577) else 0, betrayal or has(1575, 1578)),
                  step("orb", "祭祀场的系火女遇害后，到牢房捡黑眼眸宝珠。",
                       has(50001031, 8102, 11020101), 95 if betrayal else 0),
                  step("revenge", "在亚诺尔隆德王城双基门外大厅使用黑眼眸宝珠，击败罗特雷克。",
                       has(8102, 11020101), 85 if has(1578) else 0),
                  step("revive", "把安娜塔西亚的灵魂带回祭祀场牢房，复活系火女。",
                       has(11020101), 100 if has(8102) else 0),
              ], has(1575) and not betrayal),
        route("solaire", ("索拉尔",), "救下索拉尔 · 最终战可召唤",
              "进入废都伊札里斯前先处理红眼混沌虫。可向混沌的女儿献上 30 个人性，开启恶魔遗迹的近路。",
              [
                  step("meet", "在城外不死镇飞龙桥前与索拉尔交谈，取得白标记蜡石。",
                       has(50000000), 60 if has(11010590) else 0),
                  step("maggot", "走恶魔遗迹近路，击杀红眼混沌虫，再去推进索拉尔在废都的剧情。",
                       solaire_safe or has(800), 100 if has(1008, 1009, 11410901) else 0),
                  step("talk", "在近路里与清醒的索拉尔交谈，直到他说完。",
                       has(1012), 85 if solaire_safe else 0),
              ], solaire_lost),
        route("siegmeyer", ("洋葱骑士杰克麦雅", "卡塔利纳的吉克琳德"),
              "灰烬湖结局 · 楔形石原盘",
              "提前清光废都的混沌吞噬者会拿到戒指，并结束支线。若要原盘，留至少一只让他参战，战后血量须至少一半。",
              [
                  step("sens", "先在塞恩古城门外与杰克麦雅交谈。开门后去滚石坡旁找他，并把滚石引开。",
                       has(11500592, 1493, 1494, 1497, 1501, 1502) or at_izalith or onion_survived,
                       60 if has(1491, 1492) else 0),
                  step("anor", "在亚诺尔隆德清掉房里的银骑士并与他交谈。回祭祀场再见他，询问古城大门时选「是」。",
                       has(50000010, 50000060, 1501, 1502) or at_izalith or onion_survived,
                       75 if has(1493, 1494, 1497) else 0),
                  step("moss", "在病村交给他 3 个毒紫苔藓球。",
                       has(1502) or at_izalith or onion_survived, 80 if has(1501) else 0),
                  step("pit", "在废都伊札里斯先削弱敌人，留至少一只让他跳下参战，保护他以至少半血活下来。",
                       onion_survived, 100 if at_izalith else 0),
                  step("daughter", "去公爵书库打破金色结晶魔像救出吉克琳德。回祭祀场两次与她交谈，询问父亲时选「是」。",
                       has(1546, 1549, 11320591), 80 if has(1541, 1542, 1543, 1545) else 0),
                  step("lake", "到灰烬湖第一个篝火旁找吉克琳德，领取楔形石原盘。",
                       has(11320591, 1549), 95 if has(1546) else 0),
              ], onion_lost or has(1548)),
        route("rhea", ("索尔隆德的圣女蕾亚",), "救出蕾亚 · 购买她的奇迹",
              "救出后尽快回不死教区找她购买奇迹。她会随其他 Boss 的击败进度遭遇危险。",
              [
                  step("rescue", "在巨人墓地找到蕾亚，击败变成活尸的文斯和尼可，再与她交谈。",
                       rhea_saved, 85 if has(1173) else 0),
                  step("shop", "回不死教区教堂找蕾亚购买所需奇迹。",
                       False, 100 if has(1174, 1175) else 0),
              ], rhea_lost or has(1181)),
        route("sif", ("巨狼希夫", "乌拉席露的幽暗"), "希夫的特殊开场",
              "先放置王器、进入 DLC 救希夫，再首次进入本篇希夫的 Boss 场地。这条路线会错过本周目首次见卡斯的机会。",
              [
                  step("rescue", "救出黑森林盆地的幽暗，放置王器后去公爵书库拿破碎项链。进 DLC 到深渊洞穴救希夫并取得净化大盾。",
                       sif_saved, 80 if vessel_placed or has(710) else 0),
                  step("scene", "回黑森林庭院，首次进入希夫的 Boss 场地，触发特殊开场。",
                       sif_scene, 90 if sif_saved else 0),
              ], sif_lost, "sif"),
        route("kaathe", ("平抚黑暗的卡斯", "寻找王者的芙拉姆特"), "见卡斯 · 加入吸魂鬼誓约",
              "保留未放置王器的状态，先在深渊见卡斯。此路线需要先击败本篇希夫，会错过它的特殊开场。",
              [
                  step("sif", "在黑森林庭院击败希夫，取得亚尔特留斯契约戒指。先别放置王器。",
                       has(5), 90 if has(710) and not vessel_placed else 0),
                  step("kings", "让小隆德遗迹排水，戴契约戒指进入深渊并击败四王。",
                       has(13, 11600900), 95 if has(5) else 0),
                  step("join", "在深渊找卡斯，听完对话并选择加入吸魂鬼誓约。",
                       kaathe_joined, 100 if has(13, 11600900) else 0),
              ], kaathe_lost, "kaathe"),
        route("ciaran", ("王的先锋基亚蓝",), "基亚蓝的交换 · 两把追踪者武器",
              "先保留亚尔特留斯的灵魂。交出后，本周目这枚灵魂就不能用来制作深渊大剑。",
              [
                  step("artorias", "在 DLC 的竞技场击败亚尔特留斯，保留他的灵魂。",
                       has(11210001), 70 if has(11210000) else 0),
                  step("trade", "重载竞技场区域并到纪念碑旁找基亚蓝，将灵魂交给她。",
                       has(11210590, 1862), 95 if has(11210001) else 0),
              ], has(1864, 11210591) and not has(11210590, 1862)),
    ]
