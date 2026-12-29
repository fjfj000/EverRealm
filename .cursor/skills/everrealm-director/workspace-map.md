# 工作区划分、文档同步矩阵与子 Skill 注册表

本文件是 `everrealm-director` 的路由与信息治理参考，定义 EverRealm 的工作区边界、跨文档联动规则以及项目级子 Skill 的登记与派生模板。

---

## 一、工作区全景划分

### W1 · 世界架构与核心引擎

- **权威文档**：
  - `docs/text_sandbox_war_game_technical_plan.md`（全游戏总体技术规划）
  - `docs/世界架构/README.md`、`开发与验收.md`（口径冲突时以此为准）、`世界驱动架构.md`、`数据结构.md`
  - `docs/评审文档/README.md`、`状态枚举/枚举状态选型.md`、`任务系统/*`
- **代码与验收**：
  - `assets/src/world/`（时钟、WorldDriver、状态、活动、存档 DTO）
  - `assets/src/task/`（任务管线、两级 ScheduleIndex、仲裁与三段 Gate）
  - `assets/src/framwork/`、`assets/src/runtime/`、`assets/src/common/`
  - `scripts/check-task-engine.ts`（任务引擎验收脚本）
- **核心约束**：不耦合具体世界观设定；时钟由 `WorldDriver` 原子推进；状态优先互斥枚举。

### W2 · 战斗与出征系统

- **权威文档**：
  - `docs/战斗/出征与战斗系统策划设计文档_v2.2.md`（现行策划基线）
  - `docs/战斗/出征与战斗系统技术设计文档_v2.2.md`（现行技术基线）
  - `docs/战斗/UI界面/出征与战斗系统战斗UI策划设计文档_v1.1.md`（现行战斗 UI 策划基线：路线 1 纯程序化定稿 + 路线 2 轻量 2.5D 混合沙盘预留与资源清单）
  - `docs/战斗/UI界面/出征与战斗系统战斗UI技术设计文档_v1.1.md`（现行战斗 UI 技术基线：Cocos 3.8.8 / `assets/src/battle-ui/` / 双渲染后端策略接口）
  - 历史对照：`*_v2.1.md`、`*_v2.0.md`、`docs/战斗/UI界面/*_v1.0.md`（仅作历史版本留存，新改动以现行基线为准）
- **后续落位**：战斗领域代码、兵种/地形配置表、Monte Carlo 数值模拟与校准工具。
- **核心约束**：自动与手动共用 Battle Runtime；仇恨/目标分配/命中/克制四者分离；同一 Tick 快照结算；可保存状态 PRNG；人数/HP/容量/资源守恒幂等。

### W3 · 世界设定与数值模块

- **入口与规范**：`docs/设定/README.md`；分析报告入口：`docs/分析/README.md`
- **目录结构**：每模块独立子目录，强制三段式：
  ```text
  docs/设定/<模块>/
    README.md          模块口径、产出表清单与程序契约
    <模块>设计.md       长文设计说明、取舍与边界
    输入/              人工维护源数据（json / md）
    工具/              生成脚本与自检（可选）
    产出/              规范 xlsx / json 产物
  ```
- **核心约束**：层级结构与差异由配置表描述，禁止“新增层级或地区就要改代码”；严禁引用 `废弃/`。

### W4 · 配置表与辅助工具

- **权威规范**：`docs/导表方案.md`、`tools/config/README.md`
- **核心路径**：
  - 工具源码与工作台：`tools/config/src/`、`tools/config/web/`、`tools/config/lib/`
  - 唯一权威配置清单：`tools/config/config/adopt.json`、`sheet-map.json`、`field-map.json`
  - 源表与镜像：`config/*.xlsx`、`config/mirror/`
  - 运行时产物与加载：`assets/resources/config/`、`tools/config/generated/`、`assets/src/config/config-loader.ts`
- **扩展路径**：新增通用工具放 `tools/<tool-name>/`，引擎验收脚本放 `scripts/`。

### W5 · 仓库治理与 GitHub 发布

- **治理路径**：`docs/README.md`、`.cursor/rules/`、`.cursor/skills/`、`废弃/README.md`
- **核心职责**：全项目信息索引、关联文档一致性审计、子 Skill 生命周期管理、合规 Git 提交与推送。

---

## 二、文档关联与同步矩阵

每当发生左列变更，**必须**检查并同步右列全部关联文档，避免口径漂移：

| 变更类型 | 必须检查与同步的关联目标 | 重点核对项 |
| --- | --- | --- |
| 新增 / 升版策划设计文档（如 W2 战斗、W3 设定） | 1. 同模块技术设计文档<br>2. 模块 `README.md`（若有）<br>3. `docs/README.md`<br>4. [项目总设计文档初稿（Lark Sheets）](https://superxgr.larksuite.com/sheets/LvYismTv9hxqB4tYlHyuTiO9sVf?sheet=Yy5IAp) 对应模块区域<br>5. 若涉及数值配置，检查 W4 表结构/采纳清单 | 版本号、互链文件名、术语定义、规则与首版建议数值区分、状态基线标记、云端表仅局部更新目标模块 |
| 新增 / 修订技术设计文档 | 1. 对应策划设计文档<br>2. `docs/世界架构/数据结构.md`（若改动核心实体/存档 DTO）<br>3. `docs/评审文档/`（若涉及架构/状态选型变化）<br>4. `docs/README.md`<br>5. 若改动影响到模块核心规则/能力边界，同步 [项目总设计文档初稿（Lark Sheets）](https://superxgr.larksuite.com/sheets/LvYismTv9hxqB4tYlHyuTiO9sVf?sheet=Yy5IAp) 对应模块 | 模块边界、时间换算口径、存档字段兼容性、接口契约一致、云端表无关模块 0 改动 |
| 改动时间引擎、TaskPipeline 或存档口径 | 1. `docs/世界架构/开发与验收.md`（最高准绳）<br>2. `docs/世界架构/README.md`、`世界驱动架构.md`、`数据结构.md`<br>3. `docs/评审文档/任务系统/README.md` 与最终方案<br>4. `docs/text_sandbox_war_game_technical_plan.md`（若涉及总体原则）<br>5. `docs/战斗/` 中与世界时间衔接的条款<br>6. `docs/设定/资源/` 与 `docs/设定/建筑/` 中按游戏日/真实秒折算的产耗口径<br>7. `scripts/check-task-engine.ts` | 1 游戏日 = 2 真实秒（1 真实秒 = 43,200 游戏秒）、PauseWorld 语义、验收编号、实现顺序描述 |
| 新增 / 修改配置表或表结构 | 1. 对应模块 `README.md`（标明产出表名与程序读取字段）<br>2. `tools/config/config/adopt.json`（采纳/待定/拒绝状态）<br>3. `sheet-map.json` / `field-map.json`（若用中文 sheet 或列名）<br>4. 重新导表更新 `assets/resources/config/`、`tools/config/generated/`、`config/mirror/` 及 `.meta`<br>5. 消费该表的 `assets/src/` 代码与类型引用 | `config/<模块>/<表名>` 路径契约、字段命名下划线、无 error 退出码、无孤儿 `.meta` |
| 修改导表规范或导表工具功能 | 1. `docs/导表方案.md`<br>2. `tools/config/README.md`<br>3. `docs/设定/README.md`（若改动摘要规范）<br>4. 本 Skill 的 `tools-playbook.md` | 命名/类型/校验器规则一致、CLI 参数与示例命令可运行 |
| 新增或调整辅助工具 / 校验脚本 | 1. 工具自身 `README.md`<br>2. `docs/README.md`「辅助工具与校验入口」<br>3. 本 Skill 的 `tools-playbook.md` | 路径、依赖、运行命令、产物位置与是否入 git |
| 封存旧内容或正式【解冻】迁出 | 1. `废弃/README.md`（更新 2.1 清单与文件计数）<br>2. `docs/README.md`<br>3. `tools/config/config/adopt.json`（确认不指向 `废弃/`） | 文件总数准确、无隐式相对链接指向 `废弃/` |
| 新建 / 升版分析报告 | 1. `docs/分析/README.md`<br>2. `docs/README.md` | 报告路径、版本、对应模块基线、建议数值尚未写回设计/配置 |
| 新建 / 更新 / 退役项目级子 Skill | 1. 本文件「项目级子 Skill 注册表」<br>2. `SKILL.md` 工作区速查表<br>3. `docs/README.md`「项目级 Skill 清单」 | 路径严格在 `.cursor/skills/`、职责无重叠、触发词清晰 |

### 同步收尾核对清单

每次跨文档更新完成后逐项复核：
- [ ] 所有相对路径链接指向真实存在的文件
- [ ] 策划文档与技术文档头部版本号与互引文件名一致
- [ ] 模块设计完善补充已按下方协议同步到云端 Lark 总设计初稿（且无关模块 0 改动）
- [ ] 新增文件、新基线版本、新工具均已反映到 `docs/README.md`
- [ ] 没有任何活文档以链接或配置方式隐式依赖 `废弃/`

---

## 二之补充、云端项目总设计初稿（Lark Sheets）局部安全同步协议

| 项 | 值 |
| --- | --- |
| 云端文档 | [模拟框架（EverRealm 项目总设计文档初稿）](https://superxgr.larksuite.com/sheets/LvYismTv9hxqB4tYlHyuTiO9sVf?sheet=Yy5IAp) |
| Spreadsheet Token | `LvYismTv9hxqB4tYlHyuTiO9sVf` |
| 读写方式 | 优先 Lark OpenAPI MCP（`user_access_token`）；保底使用 `query-lark-doc/scripts/sheet_crud.py`（配合本机 `lark-mcp` OAuth 会话，严禁打印 token） |

### 已确认的工作表清单（按模块隔离，只写对应 sheet）

| 序号 | `sheet_id` | 工作表名 | 归属工作区 / 状态 |
| --- | --- | --- | --- |
| 0 | `dyMmOf` | 领地层级 | W3（一级府 → 二级县 → 三级氏族及特色） |
| 1 | `nQwvVd` | 资源 | W3（资源分级、获取方式与用途） |
| 2 | `fsieDA` | 建筑 | W3（人口/食物/木材/矿物/基础/商业/军事/科学文化/工业/奇观，含「军事点」条目） |
| 3 | `JgXv2R` | 状态 | W3 · 双层状态（领地状态 9 项本地指标 + 势力状态核心「声望」） |
| 4 | `ypU9X6` | 一次性行动 | W3 · 一次性行动模块（已同步回写 v1.0 全量 100 项 8:2 行动与防膨胀算法摘要，对应 `docs/一次性行动/一次性行动模块策划设计文档_v1.0.md`） |
| 5 | `2rg43w` | 突发事件 | W3（天才诞生等） |
| 6 | `OFJaGi` | 四季天气 | W3 · 领地状态（季节与天气倍率，含水稻/草药/渔船/水电/风电及本领地寒冷产速） |
| 7 | `nDZTul` | 科技 | W3 · 科技模块（已同步回写 v1.0 全量 121 项 T0~T6 科技与跨模块摘要，对应 `docs/科技/科技模块策划设计文档_v1.0.md`） |
| 8 | `gxAm5e` | 每日消耗 | W3（各职业每日消耗） |
| 9 | `ty1XvJ` | 职业 | W3（居民/工种/士兵军衔升级链） |
| 10 | `Z75vlC` | 战斗 | W2（含 v2.1 指引、初始设计概念与嵌入图片；**严禁覆盖图片所在行**） |
| 11 | `wjxoCJ` | 兵种 | W2（战斗/辅助兵种基础表） |
| 12 | `VFdFMY` | 地形 | W2（五类地形容量与修正） |
| 13 | `hD7eRq` | 领地管理 | W3（领地 vs 势力双层状态、BL-01【领地/势力/世界】三视角双层导航与原【文化】Tab 拆解定稿） |
| 14 | `KNJTET` | 世界 | W3 · 世界地图模块（已同步回写 BL-02 v1.1 有机大圆五方 130 领地拓扑、8 组跨府咽喉、13 环海航道、行军拦截与 100h 保护期基线） |
| 15 | `Yy5IAp` | 基础设定 | W3（2026-12-23 新启用：局部加法/全局乘法叠加、无人口上限与人才公寓、生产维持 vs 运作维持崩塌） |
| 16 | `QqQbm` | 军官技能 | W2/W3 · 兵种模块（5 大流派 × 15 张首版军官技能卡与防叠加规则，独立于职业表 `ty1XvJ`） |
| 17 | `N32Js1` | 政策 | W3 · 政策模块（已同步回写 v2.0 全部 109 条政策，对应 `docs/政策/政策模块策划设计文档_v2.0.md`） |

### 防丢数据硬性操作规范（缺一不可）

```text
Lark 表局部更新检查清单：
- [ ] 1. 先读后写：先拉取目标 sheet 最新快照，定位精确列头、嵌入图片行与目标模块的行号/单元格范围（A1 表示法）
- [ ] 2. 边界隔离：仅针对目标模块的对应 sheet 与精确单元格执行 put，或在表尾 append 新增条目；严禁跨表误写或整表覆写
- [ ] 3. 维度强校验：确认写入二维 JSON 数组的「行数 × 列数」与目标 A1 范围严格一致，防止越界覆盖相邻模块
- [ ] 4. 禁止误删：严禁对非目标模块区域或含嵌入图片单元格执行 put / clear；若目标模块行结构需重排或删行，先向用户展示前后对照并获确认
- [ ] 5. 写后回读校验：写入完成后立即再次 read，确认目标模块已更新且相邻/无关模块内容 0 改动
```

### 常用读写命令（保底脚本）

```bash
# 按目标模块的 sheet_id 拼 URL，避免写错工作表
LARK_URL="https://superxgr.larksuite.com/sheets/LvYismTv9hxqB4tYlHyuTiO9sVf?sheet=<目标sheet_id>"
CRUD="$HOME/.cursor/skills/query-lark-doc/scripts/sheet_crud.py"

# 1. 先读取目标 sheet 确认精确坐标
python3 "$CRUD" read "$LARK_URL" --formatted

# 2. 仅精确覆盖目标模块的对应单元格范围（示例：C12:E14，行列数必须严格匹配）
python3 "$CRUD" put "$LARK_URL" "C12:E14" '[["...","...","..."]]'

# 3. 新增未收录的条目时，在表尾追加（不覆写任何既有行）
python3 "$CRUD" append "$LARK_URL" '[["...","..."]]'
```

### 权限异常处理与持久自动续期

- **自动续期优先（免重复授权）**：`lark-mcp login` 获取的是 **OIDC v1** 会话（`refresh_token` 有效期 30 天，单次轮换）。当 `access_token`（2 小时有效）过期时，**必须调用 OIDC v1 刷新接口** `POST /open-apis/authen/v1/oidc/refresh_access_token`（鉴权头携带 `POST /open-apis/auth/v3/app_access_token/internal` 换取的 `app_access_token`），并将新 `access_token` 与轮换后的新 `refresh_token` **同步写回本地 `AuthStore`**（禁止误调 OAuth v2 `/authen/v2/oauth/token`，否则会误报 `invalid_grant 20026` 导致反复弹窗授权）。
- **真正失效兜底**：仅当返回 `1310213`（`No view permission`）或 OIDC v1 `refresh_token` 确实超过 30 天失效时，才暂停写入并重新执行 `lark-mcp login` 授权，严禁在未确认状态下强写或打印任何密钥/令牌。

---

## 三、项目级子 Skill 注册表

> 规则：仅登记本仓库 `.cursor/skills/` 下的项目级 Skill。全局 Skill 严禁混入本表。

| Skill 名称 | 路径 | 所属工作区 | 职责说明 | 状态 |
| --- | --- | --- | --- | --- |
| `everrealm-director` | `.cursor/skills/everrealm-director/` | 全项目（W1–W5） | 项目统筹总控、信息索引与文档同步、文档共创、工具与 GitHub 管理、子 Skill 治理 | 运行中 |
| `everrealm-data-analyst` | `.cursor/skills/everrealm-data-analyst/` | 跨 W2 / W3 / W4 | 数据建模、数据模拟、数值校准与分析报告 | 运行中 |

### 未来可按需派生的子 Skill 候选（按需创建，勿提前过度拆分）

- `everrealm-combat`（W2）：当战斗系统进入代码实现阶段时拆分，固化仇恨/命中/克制/伤亡不变量与 Battle Runtime 验收；数值建模、Monte Carlo 统计与分析报告仍由 `everrealm-data-analyst` 负责。
- `everrealm-world-setting`（W3）：当 `docs/设定/` 落地具体世界观模块（国家、经济、角色等）且产生专属生成器与业务口径时，按模块拆分（参考历史归档样本结构，但须遵守【解冻】协议）。
- `everrealm-config-pipeline`（W4）：当配置表数量大幅增长、需要频繁批量生成与交叉业务校验时拆分。

---

## 四、派生项目级子 Skill 标准骨架

新建子 Skill 时，必须在 `.cursor/skills/<sub-skill-name>/SKILL.md` 创建，结构如下：

```markdown
---
name: <sub-skill-name>
description: >-
  <第三人称，写明做什么（WHAT）以及何时触发（WHEN），包含中文与路径关键词。>
---

# <子 Skill 中文名>

所属工作区：<W1/W2/W3/W4/W5> · 权威目录：`<目录路径>` · 归属总控：`everrealm-director`。

## 职责与目录边界
- 管什么：...
- 不管什么：...

## 必须守住的口径与不变量
- ...

## 标准操作流程
1. ...

## 关联同步义务
- 修改本区核心内容后，必须按 `everrealm-director` 的 `workspace-map.md` 同步上游/下游文档与 `docs/README.md`。

## 项目红线继承
- 仅本项目生效，严禁写全局 Skill；严禁未经【解冻】引用 `废弃/`；配置表以 Excel 为唯一权威。
```
