# 废弃 · 旧世界设定归档

> **状态：已封存（冻结）。**
> 本目录内的全部内容属于**上一版沙盒世界设定**，自 2026-12-09 起停止使用。
> 新世界的策划与配置**不得引用**本目录的任何文件。
>
> 唯一例外：收到明确【解冻】指令时，可以按本文件第 4 节的规定取用素材。

---

## 1. 为什么归档

更换沙盒游戏世界设定。旧设定的国家结构、角色体系、建筑财政、技能行动全部作废，
但内容本身仍有参考价值（数值拟合方法、表格结构、生成脚本思路），所以整份留存而不是删除。

**世界程序实现保持不变。** 归档只涉及策划内容与配置数据，未改动 `assets/src/` 下任何代码。

## 2. 封存边界

### 2.1 已归档（旧设定，禁止使用）

| 目录 | 内容 | 文件数 |
| --- | --- | --- |
| `废弃/docs/country/` | 五方十国兵种与国家特性、国家城市设定、建筑体系、财政分层、行政区域（特征/工具/产出） | 24 |
| `废弃/docs/角色/` | NPC 与领主家族、英雄池与限定英雄事件、属性行动、技能体系与公共池 | 33 |
| `废弃/docs/导表方案_第二部分_旧设定迁移记录.md` | 旧表从手写 JSON 迁到 xlsx 的审查与迁移记录（原导表方案第 13–16 节） | 1 |
| `废弃/docs/行政区域生成器.html` | 旧区划网页生成器（docs 根目录的冗余副本） | 1 |
| `废弃/docs/行政区域规则表.xlsx` | 旧规则表（docs 根目录的冗余副本） | 1 |
| `废弃/docs/build_rulebook.py` | 旧规则表生成脚本（docs 根目录的冗余副本） | 1 |
| `废弃/config/*.xlsx` | 旧配置源表：Action、Building、Fiscal、Military、Noble、NobleValues、NobleRoster_Override、Skill、Troop、World | 10 |
| `废弃/config/mirror/` | 旧 csv 镜像：actor 20、country 29、npc 61、troop 2、world 5 | 117 |
| `废弃/assets/resources/config/` | 旧运行时 JSON 产物与 Cocos meta（actor / country / npc / troop / world） | 211 |
| `废弃/tools/config/generated/` | 旧 TS 类型产物 | 109 |
| `废弃/tools/check/` | 旧业务校验脚本：check_building、check_noble、diff_migration | 3 |
| `废弃/tools/config/config/` | 旧映射与一次性迁移脚本（见 2.3） | 6 |
| `废弃/skills/admin-region/SKILL.md` | 旧设定专属的 Agent 技能（行政区域策划） | 1 |

### 2.2 保持不动（不属于旧设定）

| 路径 | 为什么保留 |
| --- | --- |
| `assets/src/**` | 世界程序实现：时钟、任务管线、调度、存档 DTO。**本次完全未改动** |
| `assets/scene/`、`assets/model/`、`assets/material/`、`assets/skybox/` | 场景与美术资源，与设定无关 |
| `docs/世界架构/` | 引擎层规格：时钟推进、区间结算、驱动架构、数据结构。不含具体国家与人物设定 |
| `docs/评审文档/` | 任务系统与状态枚举的技术评审，属于程序架构选型 |
| `docs/text_sandbox_war_game_technical_plan.md` | 全游戏技术规划，只描述玩法尺度与架构分层，无具体设定 |
| `docs/导表方案.md` | 标准工作流的规范文档（见 2.4） |
| `tools/config/`（工具本体） | 标准工作流的工具实现（见 2.4） |

### 2.3 在 `废弃/tools/config/config/` 里的文件

这里放的是**与旧设定强绑定**的配置，不能留在工作流里：

| 文件 | 原路径 | 为什么归档 |
| --- | --- | --- |
| `adopt.旧设定.json` | `tools/config/config/adopt.json` | 原采纳清单，登记的 13 个模块全部是旧表 |
| `sheet-map.旧设定.json` | `tools/config/config/sheet-map.json` | 98 条中文 sheet 名映射，全部是旧表名 |
| `field-map.旧设定.json` | `tools/config/config/field-map.json` | 282 条中文列名映射，含大量旧治理结构词（郡县、京畿、留成链、家族、人格等） |
| `migrate_require.py` | `tools/config/config/` | 一次性迁移脚本，输入是旧建筑 JSON |
| `migrate_troop.py` | `tools/config/config/` | 一次性迁移脚本，输入是旧兵种设计 md |
| `restore_globals.py` | `tools/config/config/` | 一次性回填脚本，输入是旧国家特征与属性行动 JSON |

工作流目录里的 `adopt.json`、`sheet-map.json`、`field-map.json` 已重置为**新世界的空骨架**，
通用命名约定（编号→id、名称→name 等）保留在 `field-map.json` 里可直接复用。

### 2.4 保留下来的【标准工作流】

导表这件事与世界观无关，工具与规范原样复用：

| 保留内容 | 位置 |
| --- | --- |
| 导表规范（命名、类型、五行表头、csv 镜像、校验器、生成器写回策略） | `docs/导表方案.md` 第一、三部分 |
| 导表工具源码（解析、校验、导出 JSON/TS/csv、Cocos meta、网页工作台） | `tools/config/src/`、`tools/config/web/` |
| 生成器写表公共库 | `tools/config/lib/config_writer.py` |
| 规范读表公共库（给业务校验脚本用） | `tools/config/lib/read_spec.py` |
| 采纳清单 / 映射表骨架 | `tools/config/config/adopt.json`、`sheet-map.json`、`field-map.json` |
| 工具用法文档 | `tools/config/README.md` |

归档时做的事：把规范文档与工具文档里**贯穿示例**中的旧设定名字（十国国名、领主家族、建筑财政等）
替换为中性示例（`Region` / `Faction` / `Roster` 等），规则本身一字未改。

## 3. 新世界的起点

| 位置 | 状态 |
| --- | --- |
| `config/` | 已清空，等待新世界的配置源表 |
| `assets/resources/config/` | 目录保留（含 `config.meta`），内部为空，等待导表产出 |
| `tools/config/generated/` | 已清空，由导表工具按采纳清单重新生成 |
| `tools/config/config/adopt.json` | `adopted: []` —— 空清单是预期状态，不是错误 |
| `docs/设定/` | 新世界设定的落位入口，见该目录 `README.md` |

导表工具在新世界可用：

```bash
cd tools/config
npm install                      # 首次
npx tsc -p tsconfig.json         # 编译

node dist/src/cli.js export --all            # 按采纳清单批量导出
node dist/src/cli.js export --input config/Region.xlsx --dry-run   # 单表检查
```

采纳清单为空时 `export --all` 会提示「采纳清单为空」，这是预期的。

## 4. 解冻协议

### 4.1 触发条件

**只有明确说出【解冻】二字才算数。** 以下说法都不构成解冻：

- 「参考一下以前的」「看看之前怎么做的」「沿用类似思路」
- 「仿照旧表」「照上次那个格式来」

遇到这类模糊要求，先向用户确认是否要正式解冻，不要自行取用。

### 4.2 解冻指令格式

```
【解冻】<要取的路径或主题> —— 用途：<做什么> —— 范围：<只读参考 / 复制到新设定>
```

例：

```
【解冻】废弃/config/Building.xlsx 的 Building 表结构 —— 用途：新世界建筑系统的字段设计参考 —— 范围：只读参考
```

### 4.3 三种范围

| 范围 | 允许做什么 | 不允许做什么 |
| --- | --- | --- |
| **只读参考** | 阅读、摘录结论、借鉴结构与算法思路 | 复制文件、复制表结构、复制具体数值 |
| **复制骨架** | 拷贝表结构（列名、类型、校验器）到新表，清空数据 | 保留旧数据、保留旧国名与人名 |
| **整体复用** | 整个文件复制到新位置继续用 | 与新设定冲突的字段需先评估改名 |

### 4.4 解冻后的归还

- 解冻只对**本次任务**有效，任务结束后素材仍归 `废弃/`，不留在新设定目录里。
- 若某个文件需要长期复用（例如某个通用算法脚本），在任务结论里写明「申请长期迁出」，
  由用户确认后再移到 `tools/` 或 `docs/设定/` 下的正式位置，并在本文件更新 2.1 清单。

### 4.5 禁止事项

- **不要**把 `废弃/` 里的路径写进新世界的 `adopt.json`。采纳清单只指向 `config/` 与 `docs/设定/` 下的活文件。
- **不要**在 `docs/设定/` 或 `config/` 里用相对链接指向 `废弃/`，否则归档会变成隐式依赖。
- **不要**因为「文件已经在那儿了」就顺手 import 或读取，必须先解冻。

## 5. 归档元信息

| 项 | 值 |
| --- | --- |
| 归档日期 | 2026-12-09 |
| 归档时 git HEAD | `fd02f21`（feat: 生成第一版限定英雄池 100 个） |
| 总文件数 | 519 |
| 总大小 | 4.9 MB |
| 内容性质 | 策划文档 + 配置源表 + 运行时产物 + TS 类型 + 校验脚本 + 映射表 |
| 未改动 | `assets/src/**`（世界程序实现）、场景与美术资源 |

**归档的是工作区实际状态，不是 HEAD 快照。** 归档当时有若干文件存在未提交改动
（技能表新增的 SkillPool / SkillSlot / SkillEffect / SkillAttrWeight / SkillSubstitute、
英雄池的重新生成、部分 config mirror 与 TS 类型），这些改动已随文件一起封存，
所以本目录的内容比 HEAD 更新。

历史版本可直接用 git 追溯：`git log -- 废弃/` 之前的历史在
`git log -- config/ docs/country/ docs/角色/` 里，重命名前的提交仍可查。
