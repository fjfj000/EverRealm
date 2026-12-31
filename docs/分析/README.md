# 分析报告

本目录存放 `everrealm-data-analyst` 产出的数据建模、数据模拟与分析报告。

- 项目级 Skill：`.cursor/skills/everrealm-data-analyst/SKILL.md`
- 报告命名：`<主题>_分析报告_vX.Y.md`
- 报告中的建议数值在用户确认前，不直接改写各模块现行策划基线或配置表

## 报告清单

| 文档 | 主题 | 状态 |
| --- | --- | --- |
| [数据统计与数值模拟任务交接文档 v1.0](数据统计与数值模拟任务交接文档_v1.0.md) | 外派基础数据统计、曲线拟合与 Monte Carlo 模拟的 8 大任务包（`TASK-01 ~ TASK-08`）、统一口径、算法思路、8 条行动准则与标准 JSON 交付契约 | **现行交接基线** |
| [EverRealm 基础数据统计、曲线拟合与数值模拟任务-gpt6.2astra](EverRealm%20基础数据统计、曲线拟合与数值模拟任务-gpt6.2astra.md) | 八项任务的独立复核；对照四料军点成本、等战力克制、加工收益与离线补算 | 交接回复，候选值未回写 |
| [EverRealm 基础数据统计、曲线拟合与数值模拟任务-grok4.7](EverRealm%20基础数据统计、曲线拟合与数值模拟任务-grok4.7.md) | 交接书回复：TASK-01~08 客观数据包、红灯与三档候选；建议数值尚未写回策划/配置 | 现行交接回复 |
| [EverRealm 基础数据统计、曲线拟合与数值模拟任务-deepseek](EverRealm%20基础数据统计、曲线拟合与数值模拟任务-deepseek.md) | 交接书回复：TASK-01~08 独立复核；新增石头瓶颈口径缺口、食物市场深度红灯、狙击/僧侣兵双悬崖定位与硬编制职业压力 | 现行交接回复 |
| [全项目策划数据运作评估报告 v1.0](全项目策划数据运作评估报告_v1.0.md) | 全项目策划数据建模、跨模块运作模拟与评估 | 现行 |
| [全项目策划数据模拟结果 v1.0](全项目策划数据_模拟结果_v1.0.json) | 上述报告的可复现模拟明细 | 现行 |
| [20261231-grok47 数据包](产出/20261231-grok47/) | 交接回复的 `metrics.json`、CSV 明细与复现脚本 | 现行 |
| [20261231-deepseek 数据包](产出/20261231-deepseek/) | 交接回复的 `metrics.json`、21 张 CSV 明细、一键复现脚本与石头/食物深度红灯 | 现行 |

## 工具

| 脚本 | 用途 | 入口 |
| --- | --- | --- |
| [simulate_project_ops.py](工具/simulate_project_ops.py) | 阶段产速、政策/科技门槛与离散战斗 Monte Carlo | `python3 docs/分析/工具/simulate_project_ops.py --seed 20261225 --battles 1000` |
| [Astra 批次复现与验收](产出/astra-20261231/README.md) | 权威输入快照、8 个子包、独立验算与性能基准 | `bash docs/分析/产出/astra-20261231/reproduce.sh` |
| [20261231-grok47 交接跑数](产出/20261231-grok47/scripts/run_all.py) | 交接书 TASK-01~08 统计、拟合与固定种子 Monte Carlo | `bash docs/分析/产出/20261231-grok47/reproduce.sh` |
| [20261231-deepseek 交接跑数](产出/20261231-deepseek/scripts/run_all.py) | 交接书 TASK-01~08 统计、拟合与固定种子 Monte Carlo（含石头瓶颈、食物深度、狙击/僧侣兵悬崖细扫） | `bash docs/分析/产出/20261231-deepseek/reproduce.sh` |
