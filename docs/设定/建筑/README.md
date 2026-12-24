# 建筑模块（W3）

本目录承载 `EverRealm` 新世界的**建筑体系策划、规范源表生成与跨模块闭环校验**，遵循「输入 → 工具 → 产出」三段式落位。

## 模块职责与边界

- **管什么**：全游戏 118 座建筑（原 103 座 + 8 座闭环工厂 + 2 座中后期军事培养建筑 `tactical_camp / ordnance_factory` + 5 座科技 v1.0 新增无领地硬上限闭环建筑）的分类、人口/电力/污染正负号契约、建造成本与递增系数、默认/开关模式每秒产耗流、单领地上限、主动自我拆除、军事点升级驻兵与建筑坍塌三段缓冲机制。
- **不管什么**：资源自身的三域分类、稀有等级与贸易层级定义归属 `docs/设定/资源/`；运行时不直接读取 `.xlsx`，只通过 `assets/src/config/config-loader.ts` 读取导表产物。

## 目录结构

| 路径 | 职责 |
| --- | --- |
| [建筑体系设计文档_v1.0.md](建筑体系设计文档_v1.0.md) | 118 座建筑体系、8 座闭环工厂、5 座科技无硬上限新建筑、正负号规范、食物链梯度、递增档位与全局重标说明、三段建筑坍塌缓冲与平衡模拟 |
| `输入/buildings.json` | 118 座建筑、3 条坍塌规则与三阶段领地预设单一事实源 |
| `工具/generate_building_xlsx.py` | 跨校验资源外键并调用 `config_writer.py` 生成 5 张规范关系表（含军事点升级驻兵表） |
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
| `Building` | `config/building/Building` | 118 座建筑主属性（人口/电力/污染/宽限日/上限/开关与防建标记） |
| `Building_Cost` | `config/building/Building_Cost` | 纵向建造成本与递增系数（`RESOURCE` / `BUILDING` / `PROFESSION`） |
| `Building_Flow` | `config/building/Building_Flow` | 纵向每秒输入/输出流（`DEFAULT` / `SWITCH`） |
| `Building_CollapseRule` | `config/building/Building_CollapseRule` | 建筑坍塌三段缓冲保护规则 |
| `Building_MilitaryPointUpgrade` | `config/building/Building_MilitaryPointUpgrade` | 普通军事点 Lv.1~Lv.10 资源升级消耗与驻兵人数上限 |
