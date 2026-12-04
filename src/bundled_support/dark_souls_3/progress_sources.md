# 黑暗之魂 3 进度数据

`progress_data.json` 的字节偏移和位号来自 Jubair Hasan (DarthDemono) 的 [Save File Analyzer](https://github.com/darthdemono/save-file-analyzer/tree/0b935a76020908545e1562deda6e3798b9e1a317/games/fromsoftware/db_ds3)，按存档助手使用的区域、道具名和证据归类重新编排。偏移相对于角色的事件标记区起点，位号从最低有效位 `0` 数起。相关版权与 Apache-2.0 许可见同目录的上游声明和许可。

- `boss_flags.json` 是会随周目重置的区域击败标记。`boss_victory.json` 记录角色的累计胜利，含离群恶魔。离群恶魔缺少独立验证的本周目标记。Boss 英文标识沿用 `boss_route.json`。
- `bonfires.json` 和 `item_pickups.json` 覆盖 77 处篝火、937 条一次性取得记录。到访区域由点燃的篝火确认。物品表仍有未定位的标记组。拾取点提示只提取已标注的区域、地标和来源类型。
- 最后复活点按 [TGA 的复活点编号](https://github.com/The-Grand-Archives/Dark-Souls-III-CT-TGA/blob/6f6a1e0f726f313b43814c6fa939cf60f9d8b05b/DS3_The-Grand-Archives.CT#L2073) 匹配短名称。脚本也可以设置复活点。
- `questlines.json` 的标记只确认曾取得对应道具，可以是支线奖励、掉落或拾取。地图和未命名来源不进入 NPC 列表。NPC 对话、存活状态和支线完成情况需要独立证据。
- `lord_cinders.json` 记录本周目成功放上王座的薪柴。`endings.json` 记录角色的可辨认结局标记。上游实测传承初始之火、火的终结及其夺火变体，按同一字节的余位推断篡夺火焰，后者显示为待核实的标记。
- `covenants.json` 记录找到誓约徽记或领到阶级奖励。没有标记时保留未知状态。未读献祭数量。当前誓约使用独立的装备字段。

上游的标记参考来源包括 [SoulSplitter](https://github.com/FrankvdStam/SoulSplitter)、[Dark Souls III Cheat Engine Table](https://github.com/The-Grand-Archives/Dark-Souls-III-CT-TGA) 和 [SoulsRandomizers](https://github.com/thefifthmatt/SoulsRandomizers)。物品显示名参考了 [DarkSouls3.TextViewer 的英简词条](https://github.com/mrexodia/DarkSouls3.TextViewer/tree/8e7112e01c9583c8cadfaf1d8574e8624bf2da0b)。保留标记值、名称和简短地标，原始游戏脚本、对话、资产及来源代码均未随数据表分发。
