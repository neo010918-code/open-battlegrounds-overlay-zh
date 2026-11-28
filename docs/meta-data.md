# 阵容数据

`meta_strategy.py` 用卡牌 ID 标注核心和过渡牌。只有具备匹配补丁、模式、区服和分段的终局统计，相关路线才会参与打分。其余对局使用通用运营规则。

## 导入统计

可将可使用的阵容汇总保存为 `meta-stats.json`。macOS 默认数据目录为 `~/Library/Application Support/OpenBattlegroundsOverlay/`。浮窗会重新载入更新后的文件。

以下为**格式示例，数字为虚构测试数据**。

```json
{
  "patch": "37.0.3",
  "mode": "solo",
  "region": "cn",
  "bracket": "6500+",
  "scope": "示例 · 国服 6500+ 分单排",
  "url": "https://example.com/comp-counts",
  "start": "2026-11-18",
  "end": "2026-11-25",
  "population": 6000,
  "routes": {
    "dragon_poet": {
      "games": 1500,
      "first": 375,
      "top4": 1125,
      "average": 3.5
    }
  }
}
```

- `population` 是同一统计口径下有名次的全部记录数。每条记录最多归入一个阵容。条目的 `games`、`first` 和 `top4` 分别是使用该阵容、有第一名和有前四名的记录数，`average` 是该阵容的平均名次。
- 同口径总体至少 5,000 条名次记录，对应阵容至少 500 条，且时间范围在补丁内、样本结束日期在最近 7 天内。路线键见源码中的 `ROUTES`。
- 阵容统计只对已经有牌面证据的路线提供小幅加权。最终阵容的历史名次会受分段、牌局和成型条件影响。

## 英雄统计与棋谱来源

| 来源 | 已核对的用途 |
| --- | --- |
| [Manacost 公开阵容统计接口说明](https://api.kolodahearthstone.com/docs) | 2026-11-26 缓存的「当前补丁、前 50% 分段」结果覆盖 116 位英雄、1,154 个英雄 × 阵容类别。每个类别的对局计数中位数是 429，各类别计数相加是 657,419，源未声明这是去重对局数。例如加拉克苏斯大王的恶魔终局有 5,223 条，前四率约 61.5%，登顶率约 16.7%，平均第 3.91。响应缺少明确区服、补丁编号、逐步操作和该细分流派的牌面条件，供研究核对。 |
| [网易炉石盒子打法说明](https://www.iyingdi.com/tz/post/5466205)与[新版训练公告](https://www.iyingdi.com/tz/post/5508402) | 团队公开说明收集国服对局训练，结合自己和对手的场面给出买卖、升本、刷新、冻结和站位建议。盒子有账号关联的战绩页。公开资料中未找到可直接导入的国服对局集。 |
| [BattleBytes 英雄榜](https://www.battlebytes.net/heroes/)与[统计口径](https://www.battlebytes.net/methodology/) | 2026-11-22 快照标注 37.0.2，覆盖 542 局、3,768 条英雄名次。选取率来自上传玩家可见的候选，名次还涵盖同桌玩家。当前 37.0.3 不使用这份样本。 |
| [HS BG Cards 英雄统计](https://hsbg.cards/stats/heroes)与[公开接口](https://hsbg.cards/api-docs) | 2026-11-28 页面显示第 14 赛季 273 局、48 人。公开接口提供卡牌资料。按英雄展开后的样本和补丁范围需单独核对。 |
| [bgtracker 公开样本](https://github.com/BattlegroundsHelp/bgtracker/blob/main/tests/fixture.log) | 公开的 19 局选人回归样本。实际检查缺少完整开局、客户端动作和对应结算，无法恢复升级、刷新、买卖的时序。 |

历史升本曲线用来核对节奏。BattleBytes 的前四和后四样本在第 7 回合达到四本的中位时间相同。实际建议还需要当前金币、血量、可买的过渡牌和成型机会。[升本曲线](https://www.battlebytes.net/leveling/)

终局统计可用来估计阵容表现。学习操作需要当时可见的候选动作和完整名次。当前公开快照没有同时满足这两类数据要求，安装版的「学习状态」以实际导入结果为准。

## 英雄样本导入

将可以使用的原始计数保存为数据目录里的 `hero-stats.json`。文件是一组数据集，每个数据集包含 `cohort`、`source`、`url`、`updated`、`heroes`，可选 `drafts` 和 `placement_scope`。`cohort` 至少包含 `ruleset`（补丁号或 `build-构建号`）、`mode`（`solo` 或 `duos`）、`region` 和 `bracket`。英雄以基础卡牌 ID 为键，条目包含可选的 `offered` 和 `picked`，以及按名次顺序排列的 `places` 计数数组（单排 8 项、双打 4 项）。出场统计缺少完整选人轮次数时，省略 `drafts`。如果名次覆盖了上传玩家的对手，将 `placement_scope` 标为 `lobby`，同一批人同时提供候选与最终名次时使用默认 `tracked`。

- 候选出现率等于出现次数除以有完整候选名单的选人轮次。选取率等于选取次数除以出现次数。登顶率、前四（双打前二）和平均名次使用有明确名次的记录。
- 各项比例至少需要对应的 30 条分母样本。选人排序还要求至少 5,000 条总体名次记录，每位当前候选至少 500 条，并且校正后的平均名次有明确差距。
- `learning-context.json` 可写入 `{"region":"cn","bracket":"all"}`。`region` 支持 `cn`、`na`、`eu`、`ap`、`international` 与 `unknown`。确认实际服务器和统计口径后再设置。客户端语言不用于推断服务器。运行中的浮窗会重新载入更新的设置与外部英雄数据。
- 仅采用补丁、模式、服务器与分段完全匹配、最近 14 天更新的外部数据。默认安装没有预置外部英雄统计。

## 公开棋谱迭代

训练使用附公开出处的批量 `JSONL` 棋谱，并用操作前可见状态重算候选。`Power.log` 支持检查数据覆盖，缺少跨来源可验证的同桌对局 ID 时只计入导入报告。公开样本和模型保存在数据目录的 `replay-learning.sqlite3`。菜单「学习状态」显示样本数和留出验证结果。

同一补丁、模式、区服和分段至少有 1,000 局带名次的独立对局，每桌只计一次。按整天切出最近至少 200 局。按前中后期、酒馆等级、金币、格子、血甲和场面强度比较接近的候选操作。每种动作在训练集至少出现于 100 个独立对局，留出集至少 50 局。前四（双打前二）率的差距需在留出集重复出现，才能小幅调整两个原本接近的合法动作。观察数据记录实际选择和名次之间的关联，因果和上分效果需要另行验证。

在源码目录运行下列命令。安装版的已知数据目录可按需设为环境变量 `OPEN_BATTLEGROUNDS_DATA_DIR`。

```sh
python3 main.py --learning-status
python3 main.py --import-public-log /path/to/public/Power.log --source-url https://example.com/public-replay --source-region eu --source-date 2026-11-22
python3 main.py --import-reviewed /path/to/public-matches.jsonl
```

`JSONL` 每行一名玩家的一局数据，包含唯一 `id`、稳定的 `lobby`、`cohort`、`played`、公开 `url`、`placement` 和 `decisions`。同桌所有视角和所有重复上传使用相同 `lobby`。每步提供 `actual` 和操作前的 `state`，包含 `round`、`tier`、`gold`、`health`、`armor`、`costs`、`board`、`shop`、`hand`，可选 `hand_size`。随从条目使用 `id`、`attack`、`health` 和可见的 `keywords`，动作成本使用 `Buy`、`Upgrade`、`Refresh`、`Freeze`。选择应能与实际可见牌面核对，终局截图和英雄名次汇总不能作为这个输入。训练保留各统计口径最近 20,000 个导入记录用于滚动校准。
