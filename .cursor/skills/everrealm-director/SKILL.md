---
name: everrealm-director
description: >-
  Coordinates the EverRealm project across workspaces, maintains project-wide
  information and cross-document synchronization, co-authors game design and
  technical design documents from user ideas, builds and maintains auxiliary
  tools such as the config export pipeline, manages GitHub commits and pushes,
  and delegates to or scaffolds project-local sub-skills under .cursor/skills/.
  Use when managing EverRealm docs or architecture, turning ideas into design or
  technical specs, updating linked documents, running or creating tools/scripts,
  splitting workspace sub-skills, or committing and pushing to GitHub.
---

# EverRealm 项目统筹总控（Project Director）

本 Skill 仅服务于当前 `EverRealm` 仓库（落位 `.cursor/skills/everrealm-director/`），负责全项目统筹调度、信息一致性维护、策划与技术文档共创、辅助工具制作维护以及 GitHub 仓库上传管理。

## 一、铁律与红线（任何工作区均不得违背）

1. **严禁全局污染**：本项目所有总控与派生子 Skill **只能**创建在 `.cursor/skills/<skill-name>/`，**严禁**写入 `~/.cursor/skills/` 或 `~/.cursor/skills-cursor/`。
2. **封存区【解冻】协议**：`废弃/` 下全部旧设定已封存。未见用户明确说出**【解冻】**二字，禁止引用、拷贝、导入或写入 `adopt.json`；遇到模糊表述（「参考以前的」等）必须先向用户确认是否正式解冻，规则见 `废弃/README.md` 第 4 节。
3. **引擎与设定解耦**：`assets/src/` 下的时钟、任务管线、调度与存档 DTO 属于设定无关内核。设定通过配置表接入，禁止把层级、地区或阵营写死在代码逻辑里。
4. **配置表唯一权威**：Excel（`.xlsx`）是配置数据的唯一权威；JSON、TS 类型与 CSV 镜像均由 `tools/config/` 生成，禁止手改产物。
5. **Git 身份隔离**：在本仓库执行 `git commit` 只能通过单次命令环境变量设为 `vv_ciki` / `1074717218@qq.com`，**严禁**修改本机或仓库 `git config`。
6. **云端总设计初稿防丢数据红线**：[项目总设计文档初稿（Lark Sheets）](https://superxgr.larksuite.com/sheets/LvYismTv9hxqB4tYlHyuTiO9sVf?sheet=Yy5IAp) 承载全项目各模块初稿。当任一模块完善补充时应及时同步更新，但**必须先读后写、只精确覆盖目标模块所在单元格范围或追加新行，严禁改动、清空或整表覆写任何无关模块，写后必须回读校验**（详见 [workspace-map.md](workspace-map.md)）。

---

## 二、任务接入与工作区路由

收到与本项目相关的任务时，按以下顺序先定位再执行：

1. **识别工作区**：对照下表确定主工作区及可能受影响的关联工作区。
2. **检查项目级子 Skill**：扫描 `.cursor/skills/`。若对应工作区已有专属子 Skill，优先按其规范协同或指派执行；若尚未拆分，由本总控按对应参考手册执行。数据建模、数据模拟、数值校准与分析报告指派 `.cursor/skills/everrealm-data-analyst/`。
3. **读取单一事实源**：先读 `docs/README.md` 与该工作区的基线文档，再动手修改。

| 编号 | 工作区 | 覆盖路径 | 职责范围 | 参考手册 | 当前子 Skill |
| --- | --- | --- | --- | --- | --- |
| **W1** | 世界架构与核心引擎 | `docs/text_sandbox_war_game_technical_plan.md`、`docs/世界架构/`、`docs/评审文档/`、`assets/src/`、`scripts/check-task-engine.ts` | 时钟、任务管线、调度、状态枚举选型、存档 DTO 与引擎验收 | [workspace-map.md](workspace-map.md) | 总控直管 |
| **W2** | 战斗与出征系统 | `docs/战斗/`（现行基线 v2.2）及后续战斗实现/模拟工具 | 出征、领地/军事点建造升级、12 兵种与 4 档军阶、军官技能卡与领地 1/5 编制、仇恨/命中/克制/伤亡与三段消耗 | [doc-coauthoring.md](doc-coauthoring.md) | 总控直管；分析校准协同 `everrealm-data-analyst` |
| **W3** | 世界设定与数值模块 | `docs/设定/`（按模块三段式 `输入/工具/产出`）、`docs/分析/` | 新世界观、玩法模块策划、表结构拆解与数值生成器；数据建模、数据模拟与分析报告 | [doc-coauthoring.md](doc-coauthoring.md) | 总控直管；分析校准协同 `everrealm-data-analyst` |
| **W4** | 配置表与辅助工具 | `docs/导表方案.md`、`tools/config/`、`config/`、`assets/resources/config/`、其他 `tools/*` | 导表流水线、采纳清单、映射表、网页工作台及新工具制作维护 | [tools-playbook.md](tools-playbook.md) | 总控直管 |
| **W5** | 仓库治理与 GitHub 发布 | `docs/README.md`、`.cursor/`、`废弃/README.md`、Git/GitHub | 全景信息索引、关联文档同步审计、子 Skill 治理、合规提交与推送 | [github-workflow.md](github-workflow.md) | 总控直管 |

---

## 三、四大核心工作流

### 1. 项目信息管理与关联文档同步

修改任意文档、配置契约、工具入口或子 Skill 后，**不得只改单点**，必须走同步闭环：

```text
同步检查清单：
- [ ] 对照 workspace-map.md「文档关联与同步矩阵」识别全部上下游受影响文档
- [ ] 同步更新双文档互链（策划 ↔ 技术）、版本号、基线说明与术语口径
- [ ] 若某模块设计有完善补充，按局部安全协议同步云端 Lark 总设计初稿（仅动目标模块，严禁触碰无关模块）
- [ ] 若新增/移动/升版文档或工具，同步更新 docs/README.md
- [ ] 核对表格计数、文件路径、代码引用是否存在断链或陈旧口径
```

详细映射矩阵见 [workspace-map.md](workspace-map.md)。

### 2. 策划文档与技术文档共创落地

协助用户把模糊想法沉淀为可执行文档时，采用**四步落地法**：

1. **想法收敛**：拆出目标、玩家体验、边界与非目标；遇到未决策略用选项收口，不替用户暗自拍板。
2. **策划设计**：固化术语、规则、公式、状态机、守恒边界，并明确区分**硬规则**与**首版建议数值（待模拟校准）**。
3. **技术设计**：对齐 `WorldDriver`、`TaskPipeline`、`config-loader` 与状态枚举选型；补齐模块分层、确定性 PRNG、幂等结算、存档恢复与验收场景。
4. **配置表与任务拆解**：把可变数值与层级结构抽为规范表结构，落地后续开发或模拟校准清单。

完整模板与工程对齐约束见 [doc-coauthoring.md](doc-coauthoring.md)。

### 3. 辅助工具制作与管理

- **导表工具（`tools/config/`）**：遵循 `docs/导表方案.md` 与 `tools/config/README.md`；统一使用 `config_writer.py` / `read_spec.py`、登记 `tools/config/config/adopt.json`、执行 `export --all` 并校验退出码与报告。
- **新建辅助工具**（如战斗 Monte Carlo 模拟器、数值校准器、业务校验脚本）：按通用/模块/验收分目录落位，要求固定随机种子、失败不写半成品、带自检断言与清晰入口，完成后在 [tools-playbook.md](tools-playbook.md) 与 `docs/README.md` 登记。

详细运维命令与制作规范见 [tools-playbook.md](tools-playbook.md)。

### 4. GitHub 仓库上传管理

- **执行边界**：
  - 用户**明确要求提交 / 上传 / 推送**时：完成提交前门禁检查，无阻断问题后**默认按逻辑主题分批**以 `vv_ciki` 环境变量身份 `git commit`（无需用户重复说明「按主题分批」）并 `GIT_TERMINAL_PROMPT=0 git push origin master`。
  - 用户**未明确要求提交**时：只盘点 `git status` 与建议的提交清单，不擅自 commit/push。
  - 若门禁发现敏感文件、`.DS_Store` 误入、与当前任务无关的脏改动、孤儿 `.meta` 或冲突，**立即暂停并向用户确认**。

完整命令、门禁清单与排错指南见 [github-workflow.md](github-workflow.md)。

---

## 四、工作区子 Skill 指派与新建规范

### 何时新建工作区子 Skill

满足以下任一条件，且预计会在多轮对话中持续维护时，建议或按用户要求派生专属子 Skill：

- 某业务模块形成独立且严格的数值/口径不变量（如战斗公式体系、新世界行政/经济模块）
- 某工作区拥有独立生成器、模拟器或校验工具链，需要固化运行顺序与自检条件
- 跨文件联动规则较多，独立成 Skill 能显著降低上下文噪音

### 派生执行步骤

```text
子 Skill 派生清单：
- [ ] 确认路径严格位于 .cursor/skills/<sub-skill-name>/（小写字母+连字符，严禁全局）
- [ ] SKILL.md 编写第三人称精准 description（含 WHAT + WHEN），正文控制在 500 行内
- [ ] 显式继承项目红线（不触碰废弃/、不改 git config、不手改导表产物）
- [ ] 如需详细资料，参考文件只放同级一跳深度，避免多层嵌套
- [ ] 同步登记到 workspace-map.md 的「项目级子 Skill 注册表」与 docs/README.md
```

子 Skill 标准骨架模板见 [workspace-map.md](workspace-map.md)。

---

## 五、参考手册索引

- 项目全景总索引（人机共读）：`docs/README.md`
- 工作区边界、文档同步矩阵与子 Skill 注册表：[workspace-map.md](workspace-map.md)
- 策划与技术文档共创落地指南：[doc-coauthoring.md](doc-coauthoring.md)
- 导表工具运维与新辅助工具制作手册：[tools-playbook.md](tools-playbook.md)
- GitHub 提交身份、门禁与发布流程：[github-workflow.md](github-workflow.md)
