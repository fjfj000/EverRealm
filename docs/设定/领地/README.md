# 领地模块（W3）

本目录承载 `EverRealm` 新世界的**领地层级、初始势力（`XX氏`）与领地管理 UI 设计**，遵循「输入 → 工具 → 产出」三段式落位。

## 与全项目模块的边界关系

| 模块 | 关系说明 |
| --- | --- |
| **三层架构与势力晋升** | 5 一级府 → 26 二级县（朝山 6 县，其余 4 府各 5 县）→ 每县 5 个三级领地 = **130 个三级领地与 130 个互不重复的默认势力（`XX氏`）**。仅三级领地有独立管理页、独立资源与独立兵力；二级/一级为概念层级，占领全县 5 领地即晋升二级领地之主，统一全府即晋升一级府主。玩家选定出生势力后可自定义势力名称覆盖默认 `XX氏`，领地原名不变。 |
| **战斗与出征（W2）** | 对齐 `docs/战斗/出征与战斗系统策划设计文档_v2.1.md`：**三级领地本体**同时拥有经济建设与军事管理双权限（完整 6 Tab）；**普通军事点**仅拥有军事管理权限；全部地形与战斗五地形（`PLAIN/FOREST/HIGHLAND/RIVERBANK/BASIN`）对齐。 |
| **资源与建筑（W3）** | 全部 71 条府/县特色均由脚本强校验，100% 绑定 `Resource.id` / `Building.id` / 战斗地形或系统指标，26 县之间 0 重叠；高凉县为全项目唯一最高预算（122 分）后期最强县。 |
| **势力模块（W3 · 独立）** | 见 `docs/设定/势力/`：双方形成清晰**双层状态架构**——本领地独占物理盘子与 **9 项本地状态**（繁荣/幸福/健康/士气/拥堵/寒冷/污染/工作效率/患病率，杜绝跨领地建医院/温泉套利）；【势力】模块掌管**声望、全局科技、全势力文化、晋升、外交（含预留朝贡）、吞并战损与领地特色作用域（默认本地→科技后同县互通）**及只读宏观聚合视图。 |
| **云端设计初稿（Lark）** | 对应云端表格《模拟框架》的 `领地层级`（`dyMmOf`）与 `领地管理`（`hD7eRq`）。 |

## 目录清单

| 文件 / 目录 | 内容 | 状态 |
| --- | --- | --- |
| [领地层级设计文档_v1.0.md](领地层级设计文档_v1.0.md) | 五大府重定位、26 县闭环双特色、130 三级领地与雅化 `XX氏` 完整清单与预算均衡说明 | **现行基线** |
| [领地状态模块策划设计文档_v1.2.md](领地状态模块策划设计文档_v1.2.md) | 单领地 9 项本地状态、四季天气（含水电/风电）、防死锁医疗曲线、成批冬衣与动态稳态污染 | **现行基线** |
| [领地状态模块技术设计文档_v1.2.md](领地状态模块技术设计文档_v1.2.md) | `assets/src/territory/` 单领地隔离架构、纯函数公式、T02 分段一致与 `GameSaveV1` 适配 | **现行基线** |
| [领地管理UI设计文档_v1.0.md](领地管理UI设计文档_v1.0.md) | 领地管理界面完整 UI 原稿、Kittens Game 四分区与六大 Tab 交互规格（双层状态分区） | **现行初稿** |
| `输入/territory_hierarchy.json` | 5 府 / 26 县 / 130 领地与势力 / 71 条特色单一事实源 | 现行 |
| `输入/territory_status.json` | 9 项领地状态参数（40 项）、四季天气 12 组合、4 档医疗与冬衣抵消单一事实源 | 现行 |
| `工具/check_territory_hierarchy.py` / `check_territory_status_sim.py` | 层级外键预算校验 & 领地状态全生命周期数值模拟自检脚本 | 现行 |
| `工具/generate_territory_xlsx.py` / `generate_territory_status_xlsx.py` | 分别生成领地层级（4 表）与领地状态（4 表）规范五行表头 xlsx | 现行 |
| `产出/Territory_规范.xlsx` / `Territory_Status_规范.xlsx` | 导表工具采纳源表（登记于 `tools/config/config/adopt.json`） | 已接入导表 |

## 生成、校验与导表命令

```bash
# 1. 跨模块外键、平衡预算与领地状态模拟校验
python3 docs/设定/领地/工具/check_territory_hierarchy.py
python3 docs/设定/领地/工具/check_territory_status_sim.py

# 2. 生成规范 xlsx
python3 docs/设定/领地/工具/generate_territory_xlsx.py
python3 docs/设定/领地/工具/generate_territory_status_xlsx.py

# 3. 执行全项目导表
cd tools/config && node dist/src/cli.js export --all
```

## 程序读取契约

| 表名 | 运行时路径 | 说明 |
| --- | --- | --- |
| `Territory_Prefecture` | `config/territory/Territory_Prefecture` | 5 个一级府、原型与晋升称号 |
| `Territory_County` | `config/territory/Territory_County` | 26 个二级县、归属府与自主称号 |
| `Territory` | `config/territory/Territory` | 130 个三级领地（每县 5 个）、默认势力 `XX氏`、地形与初始普通军事点数 |
| `Territory_Trait` | `config/territory/Territory_Trait` | 71 条府/县结构化特色（程序按 `effect_type + target_ids + value` 驱动） |
| `Territory_StatusParam` | `config/territory_status/Territory_StatusParam` | 单领地 9 项本地状态核心参数（40 项，严格单领地隔离） |
| `Season_Weather` | `config/territory_status/Season_Weather` | 四季 × 天气 12 组合倍率（水稻/草药/渔船/水电/风电与每人每日产寒） |
| `Medical_BuildingRate` | `config/territory_status/Medical_BuildingRate` | 4 档本地医疗建筑（`clinic/health_center/hospital/medical_center`）速率映射 |
| `Cold_ClothingOffset` | `config/territory_status/Cold_ClothingOffset` | 本领地成批冬衣（`hemp_cloth/cotton_cloth`）抵消寒冷值与消耗优先级 |
