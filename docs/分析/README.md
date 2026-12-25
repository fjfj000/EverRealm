# 分析报告

本目录存放 `everrealm-data-analyst` 产出的数据建模、数据模拟与分析报告。

- 项目级 Skill：`.cursor/skills/everrealm-data-analyst/SKILL.md`
- 报告命名：`<主题>_分析报告_vX.Y.md`
- 报告中的建议数值在用户确认前，不直接改写各模块现行策划基线或配置表

## 报告清单

| 文档 | 主题 | 状态 |
| --- | --- | --- |
| [全项目策划数据运作评估报告 v1.0](全项目策划数据运作评估报告_v1.0.md) | 全项目策划数据建模、跨模块运作模拟与评估 | 现行 |
| [全项目策划数据模拟结果 v1.0](全项目策划数据_模拟结果_v1.0.json) | 上述报告的可复现模拟明细 | 现行 |

## 工具

| 脚本 | 用途 | 入口 |
| --- | --- | --- |
| [simulate_project_ops.py](工具/simulate_project_ops.py) | 阶段产速、政策/科技门槛与离散战斗 Monte Carlo | `python3 docs/分析/工具/simulate_project_ops.py --seed 20261225 --battles 1000` |
