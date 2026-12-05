# 黑暗之魂 3 进度数据

`progress_data.json` 的字节偏移和位号来自 Jubair Hasan (DarthDemono) 的 [Save File Analyzer](https://github.com/darthdemono/save-file-analyzer/tree/0b935a76020908545e1562deda6e3798b9e1a317/games/fromsoftware/db_ds3)，按存档助手使用的区域、道具名和证据归类重新编排。偏移相对于角色的事件标记区起点，位号从最低有效位 `0` 数起。相关版权与 Apache-2.0 许可见同目录的上游声明和许可。

- `boss_flags.json` 是会随周目重置的区域击败标记。`boss_victory.json` 记录角色的累计胜利，含离群恶魔。离群恶魔缺少独立验证的本周目标记。Boss 英文标识沿用 `boss_route.json`。
- `bonfires.json` 和 `item_pickups.json` 覆盖 77 处篝火、937 条一次性取得记录。到访区域由点燃的篝火确认。物品表仍有未定位的标记组。拾取点提示只提取已标注的区域、地标和来源类型。
- 最后复活点按 [TGA 的复活点编号](https://github.com/The-Grand-Archives/Dark-Souls-III-CT-TGA/blob/6f6a1e0f726f313b43814c6fa939cf60f9d8b05b/DS3_The-Grand-Archives.CT#L2073) 匹配短名称。脚本也可以设置复活点。
- `questlines.json` 的标记只确认曾取得对应道具，可以是支线奖励、掉落或拾取。地图和未命名来源不进入 NPC 列表。NPC 对话、存活状态和支线完成情况需要独立证据。
- `dialogues.json` 记录原版对话 ESD 在交谈后写入的标记，以及核对过的中文台词段落。对照 [ESDLang 原版脚本](https://github.com/thefifthmatt/ESDLang/releases/tag/v0.5.1) 和本机 Steam 版脚本。存档中的第 7 类地图标记从第 133 个 `0x500` 字节块开始，本机游戏的标记缓冲区初始化和 [同角色公开存档序列](https://github.com/darthdemono/sl2-corpus/tree/f8aa992148cc9a59bc3f8f8902da0fdbd417896c/Dark%20Souls%20III) 均可交叉验证。部分标记会被后续事件清除。没有读到标记或标记的写入来源有歧义时保留未知。
- `lord_cinders.json` 记录本周目成功放上王座的薪柴。`endings.json` 记录角色的可辨认结局标记。上游实测传承初始之火、火的终结及其夺火变体，按同一字节的余位推断篡夺火焰，后者显示为待核实的标记。
- `covenants.json` 记录找到誓约徽记或领到阶级奖励。没有标记时保留未知状态。未读献祭数量。当前誓约使用独立的装备字段。

上游的标记参考来源包括 [SoulSplitter](https://github.com/FrankvdStam/SoulSplitter)、[Dark Souls III Cheat Engine Table](https://github.com/The-Grand-Archives/Dark-Souls-III-CT-TGA) 和 [SoulsRandomizers](https://github.com/thefifthmatt/SoulsRandomizers)。物品显示名参考了 [DarkSouls3.TextViewer 的英简词条](https://github.com/mrexodia/DarkSouls3.TextViewer/tree/8e7112e01c9583c8cadfaf1d8574e8624bf2da0b)。保留标记值、名称和简短地标，原始游戏脚本、对话、资产及来源代码均未随数据表分发。

`portraits.json` 记录 NPC 头像和台词的在线来源。主要来源是 LeMinerva 的[《黑暗之魂 3 对话》](https://leminerva.github.io/Dark-Souls-Documents/dialogue3.html)，其他头像和拉普的英语台词来自 [Dark Souls III Wikidot](https://darksouls3.wikidot.com/npcs)。隆道尔的白影、法兰老狼和费莲诺尔的头像来自 [Fextralife](https://darksouls3.wiki.fextralife.com/NPCs)。支持包只分发来源链接。

`npc_profiles.json` 按角色整理背景简介，参考[游戏对话](https://leminerva.github.io/Dark-Souls-Documents/dialogue3.html)和 [Dark Souls III Wikidot 角色与装备页收录的游戏内描述](https://darksouls3.wikidot.com/npcs)。例如雷多的交游见[雷多大锤的说明](https://darksouls3.wikidot.com/equipmentgroup:ledo-s-great-hammer)，丹涅尔的经历见[咒术送别火与浮空混沌的说明](https://darksouls3.wikidot.com/npc:livid-pyromancer-dunnel#toc0)。简介为中文转述，剧情传闻与装备线索保留其不确定性。

成就道具的获取资料按存档道具编号和推图路线节点整理，参考 [Dark Souls III Cheat Sheet](https://zkjellberg.github.io/dark-souls-3-cheat-sheet/) 及对应的道具资料。路线按能实际拿到道具的区域显示，例如法术贩售地点和灵魂炼成地点。提示中也会列出已核实的卷轴、典籍、Boss 灵魂等前置条件。
