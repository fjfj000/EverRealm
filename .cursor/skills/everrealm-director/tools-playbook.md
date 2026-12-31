# 辅助工具制作与管理手册

本手册覆盖 EverRealm 现有导表工具（`tools/config/`）、引擎验收脚本（`scripts/`）的日常运维，以及新辅助工具的制作、落位与登记规范。

---

## 一、统一导表工具（`tools/config/`）

完整规范见 `docs/导表方案.md`，详细用法见 `tools/config/README.md`。

### 1. 三层职责与红线

```text
模块生成器（docs/设定/<模块>/工具/*.py）  ──规范 xlsx──▶  导表工具（tools/config/）  ──JSON/TS/CSV/meta──▶  运行时与代码
人工编辑（config/*.xlsx 或网页工作台）    ──规范 xlsx──▶  （按 adopt.json 校验导出）
```

- **Excel 是唯一权威**：禁止手改 `assets/resources/config/`（JSON）、`tools/config/generated/`（TS 类型）与 `config/mirror/`（CSV 镜像）。
- **模块生成器只写规范 xlsx**（推荐调用 `tools/config/lib/config_writer.py`），不绕过导表工具直接输出运行时 JSON。
- **配置单一事实源**：`tools/config/config/` 下的 `adopt.json`、`sheet-map.json`、`field-map.json` 是唯一权威配置（CLI、Vite 构建与本地工作台服务均读取此处）。

### 2. 规范速查

| 项 | 规则 | 示例 |
| --- | --- | --- |
| 表名 / sheet 名 | 大驼峰单数英文；子表用 `主表_子表` | `Unit`、`Battle_Terrain` |
| 字段名 | 小写下划线英文（导出保留原名不转驼峰） | `attack_cycle`、`max_hp` |
| 主键 / 外键 | 主键固定 `id`；外键固定 `<目标表>_id` | `id`、`terrain_id` |
| 枚举值 | 大写下划线英文 | `LIGHT_CAVALRY` |
| 布尔字段 | `is_` / `has_` / `can_` 前缀，值用 `true`/`false` | `is_auxiliary` |
| 五行表头 | 行1中文名 / 行2英文字段名（决定是否导出）/ 行3类型 / 行4注释 / 行5起数据 | 行2留空或 `#` 前缀不导出 |
| 特殊写法 | 数组用 `\|` 分隔；嵌套用 `.` 拍平；可空 `T?`；校验器 `#required` `#unique` `#range=` `#set=` `#regex=` `#size=` `#ref=` | `string#ref=Unit` |

### 3. 常用运维命令

在项目根目录或 `tools/config/` 下执行：

```bash
cd tools/config

# 首次安装或改工具源码后重新编译
npm install
npm run build                    # tsc -p tsconfig.json
npm run check                    # 类型检查（含 unused locals）

# 批量按采纳清单导出（最常用）
node dist/src/cli.js export --all
node dist/src/cli.js export --all --dry-run    # 只校验不落盘
node dist/src/cli.js export --all --clean      # 表名变动/删表后先清旧产物

# 单表导出或旧 JSON 迁移
node dist/src/cli.js export --input config/Unit.xlsx --dry-run
node dist/src/cli.js migrate --input docs/xxx.json --output config/Xxx.xlsx

# 算法生成器产物合并人工覆盖表
node dist/src/cli.js gen --name Roster --data <生成器json> --mode merge   # generate | merge | diff

# 网页工作台（策划可视化浏览/编辑/校验）
npm run web:dev                  # 本地热更新 http://localhost:5174
npm run build:web                # 打包自包含单文件 dist/web/index.html
```

### 4. 退出码、报告与 Cocos `.meta`

- **退出码**：`0` 干净无问题；`1` 有 warning（已导出，需检查报告）；`2` 有 error（未导出，须先修复）。
- **报告位置**：`tools/config/report/latest.html`（已 gitignore，不入库）。
- **Cocos `.meta` 自动补齐**：导出时自动为新增 JSON 与目录生成 `.meta`，**绝不改动已有 `.meta`**（防止 UUID 变更破坏场景引用）。
- **空目录保留**：`assets/resources/config/.gitkeep` 用于在无配置表阶段保留目录并避免孤儿 `config.meta`。

### 5. 新增配置表接入检查清单

```text
新表接入清单：
- [ ] 在模块 README.md 写明表名、id 规范与程序读取字段
- [ ] 使用规范五行表头创建 xlsx（或用 config_writer.py 生成）
- [ ] 若使用中文 sheet/列名，登记到 tools/config/config/sheet-map.json 或 field-map.json
- [ ] 在 tools/config/config/adopt.json 的 adopted 中登记 module / source / output
- [ ] 运行 export --all --dry-run 确认无 error，再执行 export --all 落盘
- [ ] 确认生成了 JSON、TS 类型、CSV 镜像及对应 .meta
- [ ] 程序侧通过 assets/src/config/config-loader.ts（loadTable / loadMap）加载
```

### 6. Python 公共库（写表与业务校验）

- **写规范 xlsx**：`tools/config/lib/config_writer.py`（提供 `Column`、`Sheet`、`write_workbook`，自动生成五行表头并强校验列名/类型/列数，错误直接抛异常，不产出半成品）。
- **读规范 xlsx**：`tools/config/lib/read_spec.py`（供业务交叉校验脚本读取五行表头与数据行）。

---

## 二、现有引擎与自检脚本

| 脚本 | 路径 | 用途 |
| --- | --- | --- |
| 任务引擎验收脚本 | `scripts/check-task-engine.ts` | 验证时钟、两级 ScheduleIndex、TaskPipeline、PauseWorld、并发提交与存档恢复等核心不变量 |
| 资源与建筑闭环校验脚本 | `docs/设定/建筑/工具/check_economy_balance.py` | 跨模块校验 43 项资源、111 座建筑产耗闭环、食物梯度、19 条产业链配套比与三阶段领地平衡 |
| 资源规范表生成器 | `docs/设定/资源/工具/generate_resource_xlsx.py` | 从 `resources.json` 生成 `Resource_规范.xlsx` 供导表工具采纳 |
| 建筑规范表生成器 | `docs/设定/建筑/工具/generate_building_xlsx.py` | 从 `buildings.json`（125座）生成 `Building_规范.xlsx`（6 张关系表，含军事点升级驻兵与 `Building_StaffSlot` 专岗编制表）并跨校资源与职业外键 |
| 人口与职业校验与生成器 | `docs/设定/职业/工具/check_profession_system.py`、`generate_profession_xlsx.py` | 校验 15 项民用职业（无木匠、高→低直死、天灾±25%抖动守恒、1人1岗覆盖、50%第n座拆除返还、双轨维持），生成 `Profession_规范.xlsx`（5 张关系表） |
| 领地层级与领地状态脚本 | `docs/设定/领地/工具/check_territory_hierarchy.py`、`check_territory_status_sim.py`、`generate_territory*.py` | 校验 5 府 / 26 县 / 130 领地外键预算及 9 项单领地状态模拟（防死锁医疗/冬衣/稳态污染/T02分段一致），生成 `Territory_规范.xlsx` 与 `Territory_Status_规范.xlsx` |
| 势力模块校验与生成器 | `docs/设定/势力/工具/check_faction_module.py`、`generate_faction_xlsx.py` | 校验势力声望动作、吞并战损梯度、特色作用域及与领地状态双层零重叠，生成 `Faction_规范.xlsx`（3 张关系表） |
| 兵种与军官校验与生成器 | `docs/设定/兵种/工具/check_unit_system.py`、`generate_unit_xlsx.py` | 校验 14 兵种（含 `power_score` 基准战力分与 T5 无人兵种）、5 培养建筑、4 档军阶与 3 策略守恒、10 级军官领地 1/5 编制与 5 大流派 15 张技能卡，生成 `Unit_规范.xlsx`（7 张关系表） |
| 世界地图、物流与侦查构造/校验/生成器 | `docs/设定/世界/工具/build_world_map_json.py`、`check_world_map.py`、`generate_world_map_xlsx.py` | 构造大圆五方 130 节点 / 269 通路与 `BL-02B` 物流/侦查源数据，校验 14 项图论/外键/A\*/T02途耗/防秒援/4档侦查硬不变量，生成 `WorldMap_规范.xlsx`（5 张关系表） |
| 贸易定价校验与生成器 | `docs/设定/贸易/工具/check_trade_system.py`、`generate_trade_xlsx.py` | 校验 33 项可贸易资源外键、跨城/单城/32 加工厂反套利、防拆单闭式积分与 T02 压力衰减，生成 `Trade_规范.xlsx`（3 张关系表） |
| 全项目策划数据运作模拟脚本 | `docs/分析/工具/simulate_project_ops.py` | 跨模块核算阶段产速、政策/科技门槛、多城扩张与离散战斗 Monte Carlo，写出 `docs/分析/全项目策划数据_模拟结果_v1.0.json` |
| Astra 交接批次复现 | `docs/分析/产出/astra-20261231/reproduce.sh` | 依次运行八包基准和数值模拟；`audit.py verify` 只读核对已发布清单。依赖与边界见同目录 `README.md` |
| 交接任务包统计与模拟脚本 | `docs/分析/产出/20261231-grok47/scripts/run_all.py` | 交接书 TASK-01~08 统计、拟合、扫描与固定种子 Monte Carlo，产物写入同批次目录 |

---

## 三、新建辅助工具制作与管理规范

当项目需要新增辅助工具（例如：战斗 Monte Carlo 数值校准器、配置业务交叉校验脚本、世界数据生成器、文档一致性检查器）时，按以下规范建设：

### 1. 目录落位规则

| 工具类别 | 落位路径 | 示例 |
| --- | --- | --- |
| 全项目通用工具（独立工程或长期复用 CLI/Web） | `tools/<tool-name>/` | `tools/config/`、`tools/battle-sim/` |
| 单一设定模块专属生成器 / 校验器 | `docs/设定/<模块>/工具/` | `docs/设定/经济/工具/generate_economy.py` |
| 核心引擎验收与回归测试脚本 | `scripts/` | `scripts/check-task-engine.ts` |

### 2. 工具工程质量标准

1. **输入/输出隔离**：输入数据与脚本分离，产物输出到明确目录；不得手改或污染其他模块的受控产物。
2. **可复现与自检**：
   - 凡涉及随机抽样/模拟的工具，**必须支持显式 `--seed`** 并打印本次种子，确保结果可复现。
   - 写入最终文件前执行不变量自检（如守恒、非负、字段完整），**自检失败则抛错退出，不留下半成品产物**。
3. **跨平台路径**：全部使用 POSIX 相对路径（`/`），禁止硬编码绝对路径或 Windows 反斜杠。
4. **文档与依赖清晰**：工具目录必须附 `README.md` 说明用途、运行依赖（如 Node 版本 / Python `openpyxl`）、常用命令、产物去向及是否入 git。
5. **临时产物进 `.gitignore`**：缓存、编译中间目录、时间戳报告等临时产物应加入 `.gitignore`，避免污染提交历史。
6. **完成即登记**：新工具落地后，同步更新本文件「现有工具表」与 `docs/README.md`。
