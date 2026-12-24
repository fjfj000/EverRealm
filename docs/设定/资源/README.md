# 资源模块（W3）

本目录承载 `EverRealm` 新世界的**资源体系策划与规范源表**，遵循「输入 → 工具 → 产出」三段式落位。

## 模块职责与边界

- **管什么**：全游戏 44 项资源的分类（三域拆分，含战略点数 `faith` 信仰）、稀有等级（Lv0–Lv5）、贸易流通等级、合成关系摘要与跨模块口径（人口食耗、战斗知识、电力、侦查力与信仰定性）。
- **不管什么**：具体建筑的建造造价、每秒产耗速率与建筑坍塌规则归属 `docs/设定/建筑/`；运行时不直接读取 `.xlsx`，只通过 `assets/src/config/config-loader.ts` 读取导表产物。

## 目录结构

| 路径 | 职责 |
| --- | --- |
| [资源体系设计文档_v1.0.md](资源体系设计文档_v1.0.md) | 资源三域模型、44 项资源清单、前/中/后期演进与无上限软制衡准则 |
| `输入/resources.json` | 44 项资源单一事实源 |
| `工具/generate_resource_xlsx.py` | 调用 `tools/config/lib/config_writer.py` 生成规范五行表头 `.xlsx` |
| `产出/Resource_规范.xlsx` | 导表工具采纳的规范源表（登记于 `tools/config/config/adopt.json`） |

## 生成与导表命令

```bash
# 1. 从输入 JSON 生成规范 xlsx
python3 docs/设定/资源/工具/generate_resource_xlsx.py

# 2. 跨模块产耗闭环校验（联动建筑模块）
python3 docs/设定/建筑/工具/check_economy_balance.py

# 3. 执行全项目导表
cd tools/config && node dist/src/cli.js export --all
```

## 程序读取契约

| 表名 | 运行时路径 | 程序读取关键字段 |
| --- | --- | --- |
| `Resource` | `config/resource/Resource` | `id`、`name`、`domain`、`level`、`stage`、`trade_tier`、`sink_tags` |

```ts
import { loadMap } from "../config/config-loader";
import type { Resource } from "../../tools/config/generated/resource/Resource";

const resourceMap = await loadMap<Resource>("resource", "Resource");
```
