# 存档助手开发说明

## 开始一轮工作

- 在仓库根目录查看 `git status -sb` 和近期 `git log --oneline`，先确认已有改动、未推送提交和最近交付。以本轮用户请求为准，接续相关工作。
- 用户说「当前存档」或「最新存档」时，优先检查游戏刚写入的文件。「最新备份」指备份历史里的最新节点。结论里说清实际读取的是哪一份。
- 用户纠正解析结果时，先用对应的原始存档复现，再核对字段、触发条件和界面显示。用户只问原理或现状时，直接回答实情。
- 用中文沟通，沿用产品中的名称。讲清结果、验证过的样本和仍无法确认的内容。`README.md` 面向玩家，主要介绍功能和用法。

## 项目和代码入口

这是 Windows 桌面游戏存档助手。Python 和 pywebview 承载应用，界面使用 HTML、CSS 和 JavaScript，Dulwich 管理备份历史。任意手动添加的存档目录都可以备份。仓库还为黑暗之魂重制版、艾尔登法环、只狼、怪物猎人荒野、鬼武者剑之道和致命躯壳 2 提供专用解析。

| 要查的内容 | 入口 |
| --- | --- |
| 启动、桌面接口和设置 | `run.py`、`src/app.py` |
| 界面、近期存档、分支图和推图路线 | `ui/index.html`、`ui/app.js`、`ui/style.css`、`ui/region-route.js` |
| 定时备份、事件保留、恢复和分支简化 | `src/scheduler.py`、`src/backup.py`、`src/event_backup.py`、`src/store.py` |
| 游戏摘要、事件检测、游戏支持包配置 | `src/bundled_support/<游戏>/` |
| 插件兼容性、静默更新和应用更新 | `src/game_support.py`、`src/support_updates.py`、`game-support/manifest.json`、`src/updater.py` |

## 备份和解析

- 用 `src/storage.py` 的 `default_backup_root()` 和 `backup_root()` 找到实际备份目录，再从该目录的 `config.json` 确认游戏存档路径。目录可由用户迁移。查看存档时使用只读操作或临时副本，恢复、覆盖和回收都属于实际修改。
- 刷新实时摘要走 `Api.live_summary()`，历史节点走 `Api.node_summary()`。「已是最新」跟随实时存档的版本校验。
- 自动备份默认每 120 秒检查一次。支持事件检测的游戏按现有策略保留重大事件前后的快照。没有可用事件检测时，按文件变化备份。
- 「显示自动存档」控制分支图的展示。分支简化会改写备份历史并回收空间，保留分支结构、最新节点、关键节点以及区间内紧邻较新关键节点的普通自动备份。用临时备份仓库验证涉及删除、恢复和分支改写的变更。
- 新增游戏解析时，参考同类游戏现有的 `support.json`、摘要、事件、界面布局和测试。核对旧存档、空槽及字段缺失的表现，保留「未知」状态。游戏存档进度和 Steam 账号成就分别核对。

## 黑魂重制版 NPC 对话接续

- Steam App ID 为 `570940`，存档为 `DRAKS0005.sl2`，分析入口是 `src/bundled_support/dark_souls/save.py` 的 `read_save()`。NPC 剧情阶段和对话证据在 `quests.py`，中文台词定位在 `dialogue_links.py`，离线台词和头像缓存由 `src/npc_archive.py` 管理。
- 核对一条新规则时，先用同一角色、同一周目的交谈前后存档找候选标记，再查写入标记的游戏脚本。有分支时分别验证。位置、获救、死亡或 Boss 状态可能由其他事件推进，单凭这些变化不足以确认交谈。
- 「已确认对话」需要可靠的互动证据。「未确认」代表证据不足。跨周目可能重置记录。中文档案确有对应段落时，再将该规则定位到台词标题。可参考 [游戏事件与对话脚本](https://github.com/LukeLavan/dark-souls-refactored)、[中文台词档案](https://leminerva.github.io/Dark-Souls-Documents/dialogue1.html)和 [Ds1ItemTracker](https://github.com/MaiAndr/Ds1ItemTracker)。
- 当前已补过罗特雷克、安娜塔西亚、格里格斯，以及通过公开样本验证的九位 NPC，随后也补了混沌的女儿。公开样本曾覆盖不死院、一周目中段、最终战前和二周目开局。继续排查时，可先找仍缺直接证据的阶段，例如尼可在祭祀场以外的互动；按当前代码和新样本重新核对。公开样本若仍在本机，可从 `$env:TEMP\SteamBackup-dsr-public-samples` 读取。这是可选的本地资料，测试使用仓库内的数据构造即可运行。

## 运行和验证

在 Windows PowerShell 的仓库根目录运行。

```powershell
# 启动开发版
uv run --no-project --python 3.11 --with-requirements requirements.txt python run.py

# 运行测试
uv run --no-project --python 3.11 --with-requirements requirements.txt python -m unittest discover -s tests

# 只跑黑魂摘要相关测试
uv run --no-project --python 3.11 --with-requirements requirements.txt python -m unittest discover -s tests -p test_dsr_summary.py
```

- 界面改动要从实际入口确认，调试备份、恢复或简化时可用临时目录作为 `GAMEBACKUP_ROOT`，配合演示存档。用户要求「运行起来」时，启动并检查窗口是否正常打开。
- 解析改动用已知样本或可复现的测试验证，留意实时摘要、历史摘要、分支进度和对应台词是否一致。提交前检查 `git diff --check`。个人存档、签名私钥和临时分析产物放在仓库外。

## 提交和发布

- 验证通过后按仓库惯例做本地提交，提交消息用中文说明原因。用户明确要求推送或发布时，再操作远端。提交规则见 `.cursor/rules/commit-when-ready.mdc`。
- 应用和插件放在同一个 [GitHub 仓库](https://github.com/XFSeven7/gamebackup)。应用用 `v<版本>` 标签，应用版本见 `src/app.py` 的 `APP_VERSION`。Windows 包由 `scripts/build.ps1` 构建，产物为 `dist/gamebackup-win64.zip`。
- 插件统一用 `support-v<发布批次>` 标签。单个解析包内的改动可以独立发布。提升该游戏 `support.json` 的版本后，运行 `scripts/build-support-pack.py <发布批次>` 构建并签名。更新 `game-support/manifest.json` 时保留历史条目，保持 `api_min`、`api_max` 与实际兼容范围一致。涉及共用界面或桌面代码时，检查是否还需要发应用包。
- 先上传并验证插件 ZIP 可下载，再把含新清单的 `main` 推到远端。插件 Release 沿用预发布方式，应用下载入口继续指向最新正式应用 Release。发布后用临时目录复核更新器能从 GitHub 读清单、下载、验签和安装。判断版本时查当前清单和 GitHub Release。
