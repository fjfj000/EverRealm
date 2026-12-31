# 建筑模块（W3）

本目录承载 `EverRealm` 新世界的**建筑体系策划、规范源表生成与跨模块闭环校验**，遵循「输入 → 工具 → 产出」三段式落位。

## 模块职责与边界

- **管什么**：全游戏 125 座建筑（原 118 座 + `BL-04` 入表 7 座政策与人才建筑）的分类、人口/电力/污染正负号契约、建造成本与升级转化、默认/开关模式每秒产耗流（`PRODUCTION` 生产维持 vs `OPERATION` 运作维持双轨）、专岗编制拆分（`Building_StaffSlot`）、手动拆除 50% 返还（按第 n 座造价一半）、军事点升级驻兵与建筑坍塌三段缓冲机制。
- **不管什么**：资源自身的三域分类、稀有等级与贸易层级定义归属 `docs/设定/资源/`；运行时不直接读取 `.xlsx`，只通过 `assets/src/config/config-loader.ts` 读取导表产物。

## 目录结构

| 路径 | 职责 |
| --- | --- |
| [建筑体系设计文档_v1.0.md](建筑体系设计文档_v1.0.md) | 125 座建筑体系、7 座政策新建筑、双轨维持（生产/运作）、50% 手动拆除返还、专岗编制与三段坍塌缓冲 |
| `输入/buildings.json` | 125 座建筑、3 条坍塌规则与三阶段领地预设单一事实源 |
| `工具/generate_building_xlsx.py` | 跨校验资源与职业外键并调用 `config_writer.py` 生成 6 张规范关系表（含 `Building_StaffSlot`） |
| `工具/check_economy_balance.py` | 跨模块闭环自检脚本（联动 `docs/设定/资源/输入/resources.json`） |
| `产出/Building_规范.xlsx` | 导表工具采纳的规范源表（登记于 `tools/config/config/adopt.json`） |

## 生成、校验与导表命令

```bash
# 1. 跨模块产耗闭环与平衡自检
python3 docs/设定/建筑/工具/check_economy_balance.py

# 2. 生成规范 xlsx（含 Building / Building_Cost / Building_Flow / Building_CollapseRule / Building_MilitaryPointUpgrade）
python3 docs/设定/建筑/工具/generate_building_xlsx.py

# 3. 执行全项目导表
cd tools/config && node dist/src/cli.js export --all
```

## 程序读取契约

| 表名 | 运行时路径 | 说明 |
| --- | --- | --- |
| `Building` | `config/building/Building` | 125 座建筑主属性（`population_cost` 总人力 + **`resident_cost` 居民净需求**/电力/污染/宽限日/上限/开关与防建/`upkeep_kind`/`demolish_refund_ratio`） |
| `Building_Cost` | `config/building/Building_Cost` | 纵向建造成本、升级转化前置建筑与专用职业需求（`RESOURCE` / `BUILDING` / `PROFESSION`） |
| `Building_Flow` | `config/building/Building_Flow` | 纵向每秒输入/输出流（`DEFAULT` / `SWITCH` 及 `PRODUCTION` / `OPERATION` / `OUTPUT` 双轨） |
| `Building_CollapseRule` | `config/building/Building_CollapseRule` | 建筑坍塌三段缓冲保护规则（仅运作维持与人口/职业缺编触发，含缺编降效与坍塌返还闲置编制） |
| `Building_MilitaryPointUpgrade` | `config/building/Building_MilitaryPointUpgrade` | 普通军事点 Lv.1~Lv.10 资源升级消耗与驻兵人数上限 |
| `Building_StaffSlot` | `config/building/Building_StaffSlot` | 建筑专用职业与普通居民精确编制拆分（如医学中心 `20专科+10专家+30居民=60`） |
