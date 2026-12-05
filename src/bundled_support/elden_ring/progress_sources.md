# 艾尔登法环进度数据

`bosses.json` 从 MIT 许可的 [ER Boss Kill Checklist](https://github.com/BuLEEto/ER_Boss_Kill_Checklist/tree/0c5f1d6f6cd61cc9a20a98adeae0c28692069181) 整理 Boss 遭遇、事件标识和存档块编号，附原许可。列表同时参考 [SoulSplitter 的 Boss 数据](https://github.com/FrankvdStam/SoulSplitter/blob/main/src/SoulMemory/EldenRing/Boss.cs) 和游戏内名称。拥有同一击败标记的多阶段战斗算一场。蕾妲与同伴的剧情战单列。旧格式存档保留 DLC 名单，标记为未确认。

以下事件通过原版脚本核对。离群仿身泪滴使用脚本实际写入的击败标记 `30200800`，火焰巨人使用 `1252520800`。兰斯桑克斯在弃置棺材和城墙旁小径的击败标记共同对应同一条记录。蕾妲战的胜利标记为 `7625`。[离群仿身泪滴](https://github.com/Grimrukh/soulstruct-vanilla/blob/e6de1b79370755152f4f89c4a106a2d67c9ae674/eldenring/events/m30_20_00_00.evs.py#L382) · [火焰巨人](https://github.com/Grimrukh/soulstruct-vanilla/blob/e6de1b79370755152f4f89c4a106a2d67c9ae674/eldenring/events/m60_52_52_00.evs.py#L63) · [兰斯桑克斯](https://github.com/Grimrukh/soulstruct-vanilla/blob/e6de1b79370755152f4f89c4a106a2d67c9ae674/eldenring/events/m60_37_51_00.evs.py#L48) · [蕾妲战](https://github.com/Grimrukh/soulstruct-vanilla/blob/e6de1b79370755152f4f89c4a106a2d67c9ae674/eldenring/events/m20_01_00_00.evs.py#L1762)

`collections.json` 的成就编号和标题来自 Steam 游戏缓存，道具编号与简体名称对照[游戏文本提取记录](https://github.com/HigorFr/Elden-Ring-Unpacked-msg/tree/4c9b6171e1820af9d3a75a740fd8a9ebe1e806ff/Json_msg)。获取提示参考[传说收集清单](https://eldenring.redmaw.dev/sheets/achievements)和 [Eldenpedia 传说武器](https://eldenring.wiki.gg/wiki/Legendary_Armaments)。推图路线的黄金树幽影入场条件参考[万代南梦宫入场指引](https://en.bandainamcoent.eu/elden-ring/news/elden-ring-how-enter-the-realm-of-shadow)。地图按实际取得道具的区域收录，提示里会列出其他地图的前置步骤。

传说道具持有状态来自角色背包和赐福木箱，Boss 状态来自所选存档的事件标记。Steam 成就单独读取属于存档账号的本地成就缓存。
