# 20261231-grok47 交接跑数批次

本目录是《数据统计与数值模拟任务交接文档 v1.0》的客观数据包，供决策方拍板。接手方未改写任何业务源 JSON、规范 xlsx、导表产物或策划终值。

## 复现

```bash
bash docs/分析/产出/20261231-grok47/reproduce.sh
```

- 随机种子：`20261231`
- 反装甲等核心战斗网格：每组 `2000` 场
- 其余战斗网格：每组 `1000` 场
- 依赖：Python 3.11+、`numpy`

## 文件

| 文件 | 用途 |
| --- | --- |
| `summary.md` | 1~2 页数据摘要 |
| `metrics.json` | 全量机器可读结果 |
| `metrics_TASK-0X.json` | 分任务 Schema |
| `tables/*.csv` | 明细矩阵 |
| `scripts/run_all.py` | 主跑数脚本 |
| `scripts/battle_sim.py` | 离散战斗仿真器（尚未接入 Battle Runtime） |
