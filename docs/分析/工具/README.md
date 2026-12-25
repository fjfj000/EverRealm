# 全项目运作模拟工具

跨模块读取现行策划输入，补做阶段产速、门槛时间和离散战斗 Monte Carlo。

## 运行

在仓库根目录：

```bash
python3 docs/分析/工具/simulate_project_ops.py --seed 20261225 --battles 1000
```

- `--seed`：战斗随机种子起点，默认 `20261225`
- `--battles`：每场景场次，默认 `1000`

## 输入

- `docs/设定/*/输入/*.json`
- `docs/科技/输入/tech_tree.json`
- `docs/一次性行动/输入/one_time_actions.json`
- `docs/政策/政策模块策划设计文档_v2.0.md`（政策表摘录）
- `assets/resources/config/` 运行时计数（只读）

## 产物

- `docs/分析/全项目策划数据_模拟结果_v1.0.json`

产物可复跑再生，是否入库以当次分析报告为准。脚本自检失败会抛错退出。战斗部分尚未接入 Battle Runtime，详见脚本内假设说明。
