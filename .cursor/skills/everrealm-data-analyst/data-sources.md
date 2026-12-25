# EverRealm 数据分析数据源

本文件供 `everrealm-data-analyst` 在建模与模拟前定位权威数据。计数与版本以当前文件和 `docs/README.md` 为准。

## 读取优先级

1. 目标模块现行策划 / 技术基线（版本以 `docs/README.md` 标注为准）
2. 模块 `README.md` 中的表清单与程序契约
3. 模块人工源数据：`docs/**/输入/*.json`
4. 已采纳规范表：`config/<模块>/*.xlsx`；只读镜像：`config/mirror/`
5. 运行时 JSON：`assets/resources/config/`（只读，用于核对导表结果）
6. 云端总设计初稿：仅作对照；回写必须走 `everrealm-director` 的局部安全协议

`废弃/` 默认不可读。

## 时间与计量

| 口径 | 值 | 权威出处 |
| --- | --- | --- |
| 游戏日 | `1 游戏日 = 2 真实秒` | `docs/世界架构/开发与验收.md` |
| 世界游戏秒 | `1 游戏日 = 86,400 世界游戏秒` | 同上 |
| TickRate | `43200`（`1 真实秒 = 43,200 游戏秒`） | 同上 |
| 建筑产耗 | 默认按真实秒 | 各模块设计文档与输入 JSON 的 `time_benchmark` |

跨模块建模前，先核对其输入 JSON 的 `time_benchmark` 是否一致。

## 模块源数据

| 模块 | 现行文档入口 | 输入 / 工具 |
| --- | --- | --- |
| 资源 | `docs/设定/资源/` | `输入/resources.json`，`工具/generate_resource_xlsx.py` |
| 建筑 | `docs/设定/建筑/` | `输入/buildings.json`，`工具/check_economy_balance.py` |
| 领地 | `docs/设定/领地/` | `输入/territory_hierarchy.json`、`输入/territory_status.json` |
| 势力 | `docs/设定/势力/` | `输入/faction_status.json`，`工具/check_faction_module.py` |
| 兵种 | `docs/设定/兵种/` | `输入/units.json`，`工具/check_unit_system.py` |
| 科技 | `docs/科技/` | `输入/tech_tree.json`，`工具/check_tech_tree.py` |
| 一次性行动 | `docs/一次性行动/` | `输入/one_time_actions.json`，`工具/check_actions.py` |
| 政策 | `docs/政策/` | 以 `政策模块策划设计文档_v2.0.md` 为现行策划基线 |
| 战斗 | `docs/战斗/` | 策划 / 技术基线 v2.2；Monte Carlo 指标见技术文档第 16.3 节 |

政策模块若尚无独立输入 JSON，建模时从现行策划文档抽表，并在报告中标明「文档摘录，待配置化」。

## 既有校验与模拟脚本

在仓库根目录运行：

```bash
python3 docs/设定/建筑/工具/check_economy_balance.py
python3 docs/设定/领地/工具/check_territory_hierarchy.py
python3 docs/设定/领地/工具/check_territory_status_sim.py
python3 docs/设定/势力/工具/check_faction_module.py
python3 docs/设定/兵种/工具/check_unit_system.py
python3 docs/科技/工具/check_tech_tree.py
python3 docs/一次性行动/工具/check_actions.py
```

读规范 xlsx 时使用 `tools/config/lib/read_spec.py`。需要对照已导出配置时：

```bash
cd tools/config && node dist/src/cli.js export --all --dry-run
```

`export --all --dry-run` 只校验不落盘。分析任务默认不执行正式导表，除非用户要求改配置。

## 战斗 Monte Carlo 最低记录项

对齐战斗技术文档 v2.2 第 16.3 节：

- 双方胜率
- 战斗时长的平均、中位数、P90
- 各兵种永久阵亡、伤员与伤情分布
- 仇恨目标分配比例
- 命中率与落空率
- 实际承伤分布
- 弹药消耗、人日资源消耗
- 战壕承伤和存活时间
- 医疗完成量、通讯轮换量和补位效率

重点检查：10 倍 / 50 倍克制是否不合理秒杀；目标分配是否符合兵种职责；少量克制能否影响战局但不会无条件决定战局；兵力规模变化时战斗时长是否平滑；多种子下极端离群是否过多。
