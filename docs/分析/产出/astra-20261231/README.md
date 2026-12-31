# Astra 批次：如何读数和复算

先读[交接回复](../../EverRealm%20基础数据统计、曲线拟合与数值模拟任务-gpt6.2astra.md)。每个 `TASK-xx` 是一个独立数据包：`summary.md` 解释实验，`metrics.json` 给出源快照、假设、扫描和三档以上对照，`tables/*.csv` 是全量明细，`reproduce.sh` 是该包入口。

| 任务 | 摘要 | 机器指标 |
|---|---|---|
| 01 建筑递增、军事点与科研 | [阅读](TASK-01/summary.md) | [JSON](TASK-01/metrics.json) |
| 02 信仰产业与供养 | [阅读](TASK-02/summary.md) | [JSON](TASK-02/metrics.json) |
| 03 扩张文化与政策可见性 | [阅读](TASK-03/summary.md) | [JSON](TASK-03/metrics.json) |
| 04 战斗网格与等战力公平度 | [阅读](TASK-04/summary.md) | [JSON](TASK-04/metrics.json) |
| 05 职业回本与净余量 | [阅读](TASK-05/summary.md) | [JSON](TASK-05/metrics.json) |
| 06 全对物流、行情与加工 | [阅读](TASK-06/summary.md) | [JSON](TASK-06/metrics.json) |
| 07 声望与科技支付 | [阅读](TASK-07/summary.md) | [JSON](TASK-07/metrics.json) |
| 08 离线补算性能 | [阅读](TASK-08/summary.md) | [JSON](TASK-08/metrics.json) |

## 复现及只读核对

本批次在 macOS arm64、Python 3.11.3、Apple Clang 21（C++17）、Node.js v24.19.0、Bash 下运行；不需要 npm/pip 安装或网络。命令示例从项目根运行，给 `reproduce.sh` 传绝对路径也可从其他目录启动。`JOBS=1` 可限制战斗网格为单进程。

```bash
# 不重跑：核验当前输入快照、8 个指标文件、报告与明细表的行数及签名
python3 -B docs/分析/产出/astra-20261231/audit.py verify

# 重跑：10 项原校验 → TASK-01…08 → 空目录复算数值包 → 重建并验收清单
bash docs/分析/产出/astra-20261231/reproduce.sh

# 独立检查：在无第三方 Python 包、无已有模拟结果的临时目录重建 01…07
python3 -B docs/分析/产出/astra-20261231/clean_check.py
```

- [sources.json](sources.json)：11 份模块 JSON、政策与战斗规则的指纹、工作簿目录、原校验退出码、污染 T02 严格误差。工作簿只读核目录，不作为第二份数值源。
- [manifest.json](manifest.json)：逐包入口、CSV 行数、报告/指标/明细 SHA-256。校验的是**当前一次发布**的完整性。新测性能后，重建整个批次或运行 `audit.py publish` 刷新批次清单。
- [clean-check.json](clean-check.json)：01–07 空输出复算记录。数值复现要使用同一输入和工具链；06 比对指标时只排除生成时刻。08 的墙钟与 RSS 是观测量，不作字节相同承诺。
- [report-timing.json](report-timing.json)：主报告引用的那一次 08 计时样本，重跑时保留。`verify` 对照该记录核对全部十二个业务状态指纹；最近一次运行的时间、内存见 `TASK-08/tables/offline.csv`。
- 随机实验显式固定 `--seed 20261231`。01 的 `sample_size` 为拟合网格，02/05 无随机样本，03 为确定性轨迹数，04 为每格局数，06 为每图城对数，07 为每流派每方案样本数；不能把不同口径相加。

脚本、CSV、JSON、报告是同一批次的交接物，宜一同保留。脚本无需读取其他对照批次，不修改业务 JSON、规范表或导表产物。
