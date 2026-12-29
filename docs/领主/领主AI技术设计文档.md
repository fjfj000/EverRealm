# 领主 AI 技术设计文档

> 版本：1.0\
> 类型：技术架构与落地方案\
> 适用范围：文字交互沙盒游戏的多势力领主 AI\
> 约束：纯程序 AI，不依赖 LLM；世界运行采用事件驱动为主、周期评估为辅。

## 1. 文档目标与设计结论

本文将领主 AI
从概念机制细化为可开发、可测试、可恢复的系统。领主需要自主管理经济、资源、外交、军事、领土扩张和内部稳定，并能根据玩家及其他势力的行为调整长期战略。

核心目标：

1.  AI 能形成长期目标，而不是只执行单次局部最优动作。
2.  能把目标拆解为计划、任务和游戏命令。
3.  多个领域共享资源预算，不互相抢钱、抢兵或重复下令。
4.  计划可以中断、取消、失败、恢复和重规划。
5.  AI 只能基于自己掌握的信息决策，不能全图透视。
6.  决策过程可解释、可复现、可调试。
7.  多势力长期运行时性能稳定，世界不会因 AI 决策循环而失控。

### 1.1 最终技术选型

  ------------------------------------------------------------------------------------
  层级                    采用方案                职责
  ----------------------- ----------------------- ------------------------------------
  战略决策                Utility AI + Strategic  选择长期方向、评估目标切换
                          Intent                  

  计划分解                HTN                     将长期目标拆成阶段和子目标

  局部规划                轻量 GOAP               解决有限范围内的前置条件与行动序列

  领域决策                规则 + Utility Scoring  经济、外交、军事、内政、情报

  跨领域协调              Proposal Coordinator    合并提案、解决冲突、分配预算

  资源管理                Resource Ledger         预算、预留、释放、对账

  任务执行                Task Manager + Handler  任务生命周期、幂等、恢复
                          Registry                

  外部认知                Belief State /          保存 AI 对其他势力的认知
                          Intelligence            

  历史记忆                Event Memory + Relation 记录事实、评价和历史关系
                          Memory                  

  调度                    事件驱动 + 周期评估     控制唤醒频率和计算预算

  高级搜索                可选 MCTS               仅用于少数重大决策
  ------------------------------------------------------------------------------------

**不建议第一版引入 MCTS。**
基础闭环可靠后，再用它比较战争、重大联盟、吞并等少数方案。普通建设、征兵和日常外交不需要搜索树。

### 1.2 最重要的架构原则

-   AI 产生意图、计划和任务，不直接修改权威世界状态。
-   所有实际变更必须通过游戏规则、命令和现有 Handler 执行。
-   真实世界状态与 AI 的认知状态分离。
-   战略目标、计划、任务、命令是不同层级，不得混用。
-   所有领域共用资源协调机制。
-   任务必须支持幂等、取消、失败、恢复和过期。
-   所有决策都要有日志和版本信息。
-   所有规划和模拟都有计算预算。

------------------------------------------------------------------------

## 2. 系统边界

### 2.1 领主 AI 的输入

1.  本势力状态：财政、资源、人口、建筑、领土、军队、科技、政策。
2.  内部 AI 状态：战略目标、计划、任务、预算、资源预留。
3.  对外认知：其他势力实力估算、外交关系、威胁、情报可信度。
4.  世界事件：战争、宣战、停战、领土变化、灾害、叛乱、盟约变化等。
5.  领主参数：人格、能力、经验、决策风格。

AI
不应直接读取其他势力全部隐藏数据。外部信息必须通过公开事件、外交、侦察、贸易等渠道进入认知模型。

### 2.2 领主 AI 的输出

-   战略目标变更请求。
-   计划创建、更新、暂停、取消请求。
-   任务创建、更新、取消请求。
-   资源预算和预留申请。
-   外交提案、军事命令申请。
-   决策日志与解释信息。

输出先经过规则校验和统一协调，再交给游戏执行层。

### 2.3 不属于领主 AI 的职责

  功能                     所属系统
  ------------------------ --------------------
  世界时间推进、事件派发   时间引擎、事件队列
  资源真实增减、建筑进度   经济与建筑系统
  军队移动、战斗、伤亡     军事系统
  领土归属变化             世界规则、领土系统
  外交协议生效             外交系统
  任务幂等与执行恢复       任务执行框架
  AI 唤醒和计算预算        AI 调度器

AI 决定"想做什么"，游戏系统决定"能否做、如何做、执行后发生什么"。

------------------------------------------------------------------------

## 3. 总体技术架构

``` text
┌──────────────────────────────────────────────────────┐
│                    Lord AI Runtime                   │
├──────────────────────────────────────────────────────┤
│ Decision Scheduler                                   │
│ 事件触发 / 周期触发 / 去重 / 脏标记 / 计算预算         │
├──────────────────────────────────────────────────────┤
│ Strategic Layer                                      │
│ Utility Evaluator / Strategic Intent / Goal Switch  │
├──────────────────────────────────────────────────────┤
│ Planning Layer                                        │
│ HTN Decomposition / GOAP / Plan Validation / Replan  │
├──────────────────────────────────────────────────────┤
│ Domain Decision                                       │
│ Economy / Diplomacy / Military / Domestic / Intel    │
├──────────────────────────────────────────────────────┤
│ Coordination                                         │
│ Proposal Coordinator / Resource Ledger / Conflict    │
├──────────────────────────────────────────────────────┤
│ Task Layer                                           │
│ Task Manager / State Machine / Handler Registry     │
├──────────────────────────────────────────────────────┤
│ Cognition & Memory                                   │
│ Belief State / Intelligence / Relation / Event Memory│
├──────────────────────────────────────────────────────┤
│ Action Adapter                                       │
│ Command Validation / Game Handler / Result Mapping   │
└──────────────────────────────────────────────────────┘
           │                              │
           ▼                              ▼
┌───────────────────────┐   ┌──────────────────────────┐
│ World State & Rules   │   │ Event Queue / Time Engine│
│ Economy / Military    │   │ Task Runtime / Handlers  │
│ Diplomacy / Territory │   │ Save / Load / Replay     │
└───────────────────────┘   └──────────────────────────┘
```

### 3.1 模块依赖原则

-   LordAI 依赖只读 `WorldQuery`、`GameRules`、`EventBus`、`TaskRuntime`
    等接口。
-   Domain 模块不直接依赖数据库或存档文件。
-   Action Adapter 负责将 AI 任务转换成游戏命令。
-   经济、军事、外交系统不应反向依赖 LordAI 内部实现。
-   领域模块之间通过统一的 Proposal、Goal、Plan、Task、Budget 数据交互。
-   已有世界系统、时间引擎、事件队列和任务 Handler
    应被复用，不要再造一套。

### 3.2 一次决策的完整链路

``` text
世界事件 / 周期触发
        ↓
Decision Scheduler
        ↓
判断是否唤醒、事件是否合并、预算是否足够
        ↓
构建 Decision Context（同一世界修订号的只读快照）
        ↓
刷新必要的认知和情报
        ↓
战略层评估是否切换目标
        ↓
计划层检查计划、依赖和可行性
        ↓
领域层产生候选 Proposal
        ↓
Coordinator 冲突检查、排序、资源预留
        ↓
Task Manager 创建/推进任务
        ↓
Action Adapter 调用游戏 Handler
        ↓
游戏系统执行并产生结果事件
        ↓
更新任务、记忆、认知、日志
        ↓
继续执行 / 等待 / 取消 / 重规划
```

一次唤醒不一定要执行行动。可能只更新情报、等待条件、释放资源或取消过期计划。

------------------------------------------------------------------------

## 4. 核心数据模型

实际项目可用 TypeScript 接口、类或 DTO。运行时对象与持久化 DTO
建议分离，避免直接把复杂对象图写入存档。

### 4.1 LordAIProfile：领主画像

``` ts
interface LordAIProfile {
  lordId: string;
  factionId: string;

  personality: {
    ambition: number;
    aggression: number;
    caution: number;
    greed: number;
    loyalty: number;
    vengefulness: number;
    pragmatism: number;
  };

  capability: {
    economy: number;
    diplomacy: number;
    military: number;
    intelligence: number;
  };

  experience: {
    war: number;
    diplomacy: number;
    governance: number;
  };

  configVersion: number;
}
```

人格值建议归一化到
`[0, 1]`。人格影响权重、风险容忍度和记忆评价，不直接决定唯一行为。能力影响信息处理质量、规划预算或执行效率，但不能突破游戏规则。

### 4.2 StrategicIntent：战略意图

``` ts
interface StrategicIntent {
  intentId: string;
  lordId: string;
  factionId: string;

  type:
    | "survival"
    | "defensive_consolidation"
    | "economic_development"
    | "military_expansion"
    | "territorial_expansion"
    | "diplomatic_balance"
    | "recovery";

  targetFactionId?: string;
  targetRegionIds?: string[];

  priority: number;
  createdAt: number;
  updatedAt: number;
  expiresAt?: number;

  successConditions: Condition[];
  failureConditions: Condition[];

  status: "active" | "suspended" | "completed" | "abandoned";
  rationale: string[];
}
```

约束：

-   一个领主建议只有一个主战略意图，可有少量辅助意图。
-   目标必须有成功条件、失败条件、有效期和退出原因。
-   目标被重大事件打断时可暂停或替换。
-   不要让优先级直接等于任务执行顺序。

### 4.3 Plan：计划

``` ts
interface LordPlan {
  planId: string;
  lordId: string;
  intentId: string;

  planner: "htn" | "goap" | "rule";
  version: number;

  status:
    | "draft" | "active" | "blocked" | "suspended"
    | "completed" | "failed" | "cancelled";

  steps: PlanStep[];

  createdAt: number;
  updatedAt: number;
  deadline?: number;

  replanPolicy: {
    onResourceShortage: boolean;
    onThreatChange: boolean;
    onTargetChange: boolean;
    onStepFailure: boolean;
  };
}
```

`version`
是关键字段。计划更新时递增版本，旧任务返回结果时必须检查版本，防止旧计划污染新计划。

### 4.4 Task：可执行任务

``` ts
interface LordTask {
  taskId: string;
  lordId: string;
  factionId: string;

  intentId: string;
  planId: string;
  planVersion: number;

  type: string;
  payload: Record<string, unknown>;

  priority: number;
  urgency: number;

  preconditions: Condition[];
  dependencies: string[];

  resourceBudget: ResourceAmount[];
  reservedResources: ResourceAmount[];

  createdAt: number;
  startedAt?: number;
  deadline?: number;

  status:
    | "pending" | "ready" | "running" | "blocked"
    | "succeeded" | "failed" | "cancelled" | "expired";

  failurePolicy: {
    maxRetries: number;
    retryDelay: number;
    onPermanentFailure: "abort_plan" | "replan" | "skip" | "wait";
  };

  executionId?: string;
  idempotencyKey: string;
  lastError?: string;
}
```

任务是执行层可以识别的最小工作单元。任务不应保存一份独立的世界状态，也不应自行推进世界时间。

### 4.5 Handler Registry

不要把所有任务类型写成散落的大型 `switch`。建议注册式 Handler：

``` ts
interface LordTaskHandler<TPayload = unknown> {
  type: string;

  validate(
    context: TaskExecutionContext,
    payload: TPayload
  ): ValidationResult;

  start(
    context: TaskExecutionContext,
    payload: TPayload
  ): TaskStartResult;

  tick?(
    context: TaskExecutionContext,
    payload: TPayload
  ): TaskProgressResult;

  cancel?(
    context: TaskExecutionContext,
    payload: TPayload
  ): TaskCancelResult;

  recover?(
    context: TaskExecutionContext,
    payload: TPayload
  ): TaskRecoveryResult;
}
```

Handler 负责把 AI
任务映射为游戏已有命令，不能复制建造、征兵、军队移动、外交等规则。相同游戏动作应尽量复用同一个底层
Handler。

------------------------------------------------------------------------

## 5. 资源协调与预算账本

这是最需要优先实现的模块之一。

### 5.1 为什么必须有 Resource Ledger

假设经济 AI 认为金币足够，申请建设两座建筑；军事 AI 同时申请征兵；外交
AI
同时申请结盟费用。三个模块分别检查库存时都可能认为钱够，但合并后总支出超出实际库存。

因此，所有领域只能提交资源申请，不能自行认定资源已被占用。

``` ts
interface ResourceLedger {
  factionId: string;
  worldRevision: number;

  actual: Record<string, number>;
  reserved: Record<string, number>;
  committed: Record<string, number>;
  available: Record<string, number>;
}
```

``` text
available = actual - reserved - committed
```

-   `actual`：世界真实库存。
-   `reserved`：已分配给任务、尚未实际扣除的资源。
-   `committed`：已承诺的持续性支出或合同义务。
-   `available`：当前新决策可使用的资源。

### 5.2 预留和扣除流程

1.  领域 AI 提交预算申请。
2.  Coordinator 检查统一账本。
3.  预留成功后任务才能进入 `ready`。
4.  Handler 执行时由游戏经济系统真实扣除。
5.  扣除成功后同步减少预留，更新实际库存。
6.  取消或失败时释放未消耗预留。
7.  部分成功时，只结算实际消耗部分。

必须处理：

-   两个任务同时申请同一资源。
-   任务失败后预留没有释放。
-   任务取消后仍然扣款。
-   世界事件消耗了资源，但账本仍是旧值。
-   存档恢复后预留重复生效。
-   部分执行被错误地当成全部成功或全部失败。

资源预留必须在单线程世界状态事务，或带版本校验的原子操作中完成。任务开始时再次校验库存和世界修订号。

### 5.3 持续性支出与一次性支出

军队维护、建筑维护、条约义务属于持续性负担，不应简单地当成一次性预留。预算评估必须预测未来现金流：

``` text
可自由支配资金
= 当前库存
- 已预留支出
- 已承诺支出
- 预测周期内必要维护成本
- 最低安全储备
```

预测周期和安全储备应配置化，并根据战争状态、财政稳定度和人格谨慎程度调整。

------------------------------------------------------------------------

## 6. 对外认知、情报和记忆

### 6.1 Belief State：认知状态

``` ts
interface FactionBelief {
  observerFactionId: string;
  targetFactionId: string;

  estimatedStrength: {
    min: number;
    max: number;
    confidence: number;
  };

  estimatedTreasury?: {
    min: number;
    max: number;
    confidence: number;
  };

  perceivedThreat: number;
  perceivedIntent: string[];

  relation: {
    opinion: number;
    trust: number;
    interestAlignment: number;
    hostility: number;
    dependency: number;
  };

  sources: IntelligenceSource[];
  lastUpdatedAt: number;
  expiresAt?: number;
}
```

情报来源：

``` ts
interface IntelligenceSource {
  sourceType:
    | "scout" | "diplomacy" | "trade"
    | "public_event" | "rumor";

  observedAt: number;
  confidence: number;
  evidenceKey: string;
}
```

关键约束：

-   实力使用区间估计，不要伪装成精确数字。
-   情报有来源、时间、可信度和有效期。
-   多个来源可能矛盾，不能简单覆盖。
-   公开事件可以被获知，但各势力的解释可以不同。
-   秘密军力、秘密结盟等必须通过侦察或事件逐步发现。
-   过期情报应降低可信度，而不是继续当作事实。

### 6.2 关系不能只用好感度

建议拆分 Opinion、Trust、Hostility、Interest
Alignment、Threat、Dependency、Obligation。高好感不代表愿意参战；低好感也不代表一定开战。外交决策应同时考虑利益、义务、风险、地理和第三方关系。

### 6.3 历史记忆

``` ts
interface LordMemory {
  memoryId: string;
  ownerFactionId: string;

  eventType: string;
  actorFactionId?: string;
  targetFactionId?: string;

  occurredAt: number;
  importance: number;

  facts: Record<string, unknown>;
  evaluation?: {
    trustDelta: number;
    hostilityDelta: number;
    strategicImpact: number;
  };

  confidence: number;
  decayRate: number;
}
```

必须区分事实与评价：

-   事实：某势力在战争中违约。
-   评价：该势力不可信，未来合作风险较高。

事实不应随时间消失；主观评价可以衰减，也可以被后续行为修正。不能把历史事件和当前关系值合并成一个字段。

------------------------------------------------------------------------

## 7. 战略决策与目标切换

### 7.1 候选战略目标

每次战略评估只从有限候选集中选择：

-   生存与防御。
-   经济恢复。
-   经济发展。
-   军事建设。
-   领土扩张。
-   外交制衡。
-   结盟或改善关系。
-   削弱潜在威胁。
-   内部治理和领土整合。

根据地理、可达性、资源、外交和当前危机过滤不合理候选项。

### 7.2 Utility AI 评分

\[ U(g)=`\sum`{=tex}\_i w_i f_i(s,g)-C(g)-R(g) \]

-   (f_i)：当前状态下目标的特征值。
-   (w_i)：人格、能力和势力处境决定的权重。
-   (C(g))：资源和机会成本。
-   (R(g))：风险成本。

建议评分维度：

  维度       说明
  ---------- --------------------------------
  生存收益   是否降低灭亡、被吞并或内乱风险
  经济收益   是否提升收入、产能和资源安全
  军事收益   是否改善军力和战略位置
  外交收益   是否改善盟友结构、降低威胁
  人格偏好   是否符合领主特征
  可行性     资源、地理、技术、时间是否允许
  机会成本   是否挤占更重要行动
  不确定性   情报不足时的风险折扣

不同维度必须先归一化到相近区间，再加权，不能把金币数量、兵力数量和关系值直接相加。

### 7.3 防止战略摇摆：滞回机制

常见问题是每次评估都选当前最高分目标，导致 AI
在经济、扩军、外交和扩张之间反复切换。

建议：

-   当前目标获得持续性加成。
-   新目标必须超过当前目标一定差值才允许切换。
-   设置最短目标保持时间。
-   重大威胁可以打断保持时间。
-   目标失败后设置冷却，避免反复尝试同一失败方案。

``` text
if newGoalScore > currentGoalScore + switchThreshold:
    switchGoal()
else:
    keepCurrentGoal()
```

切换阈值应结合计划已投入成本、领主稳定性和外部威胁动态调整。

### 7.4 目标生命周期

``` text
候选生成 → 效用评估 → 选定目标 → 创建计划 → 执行监控
                                       ├─ 达成 → completed
                                       ├─ 失败 → failed / abandoned
                                       ├─ 重大威胁 → suspended / 替换
                                       └─ 条件变化 → 重评估
```

不能只因分数下降就结束目标；必须检查成功、失败、过期条件并记录退出原因。

------------------------------------------------------------------------

## 8. HTN 与 GOAP 的使用边界

### 8.1 HTN 管理长期阶段

例如目标"具备吞并南方国家的能力"：

``` text
PrepareTerritorialExpansion
├─ EnsureHomeSecurity
│  ├─ EvaluateBorderThreat
│  ├─ ImproveRelationsWithNorthernNeighbor
│  └─ DeployDefensiveArmy
├─ PrepareEconomy
│  ├─ EnsureWarReserve
│  ├─ IncreaseIncome
│  └─ ReduceNonessentialSpending
├─ PrepareMilitary
│  ├─ RecruitUnits
│  ├─ ImproveArmyReadiness
│  └─ ArrangeSupply
├─ GatherIntelligence
│  ├─ ScoutTarget
│  └─ EvaluateTargetAllies
└─ DecideWar
   ├─ EvaluateWarValue
   └─ SubmitWarDecision
```

HTN
节点应具备前置条件、分解规则、完成条件、失败处理、替代分解方案、最大深度和节点预算。

### 8.2 GOAP 只处理有限局部问题

适用场景：

-   在有限预算内达到军队维护能力。
-   满足征兵前置条件。
-   提升某地区防御等级。
-   获得某个外交关系条件。

``` ts
interface PlanningAction {
  actionId: string;
  cost: number;
  preconditions: Condition[];
  effects: Effect[];
  resourceCost: ResourceAmount[];
  estimatedDuration: number;
}
```

Action 的 `effects` 是预测，不是真实状态修改。执行仍由游戏 Handler
完成。

### 8.3 计划搜索的限制

-   最大搜索深度。
-   最大扩展节点数。
-   最大候选行动数。
-   计划超时策略。
-   无可行计划时的回退策略。

搜索失败不应卡住世界模拟，应返回"无可行计划"或"预算耗尽"，由上层选择等待、降低目标或改用规则方案。

------------------------------------------------------------------------

## 9. 领域 AI 设计与常见坑点

### 9.1 经济 AI

候选投资效用：

\[ V(a)=收益(a)+战略贡献(a)-资源成本(a)-风险(a)-机会成本(a) \]

行动包括建筑建设、升级、贸易、政策、储备、军事支出和灾后恢复。

必须考虑：

1.  基础维护费用优先。
2.  最低财政储备。
3.  投资回本周期。
4.  人口、原料、运输和地区条件。
5.  生产链瓶颈和资源短缺。
6.  同类建筑边际收益递减。
7.  军队、外交、长期合同产生的预算承诺。

  坑点             后果                 处理
  ---------------- -------------------- --------------------
  只看当前库存     有钱就花，后续破产   预测现金流
  不考虑机会成本   经济投资挤占军费     统一预算协调
  只看平均产量     局部瓶颈导致停产     计算资源链
  重复堆建筑       低收益投资           边际收益和需求上限
  预算频繁变化     建设反复中止         预算锁定期与滞回
  不考虑地区差异   无效建设             地区产出与交通评估

### 9.2 外交 AI

候选行动：改善关系、结盟、互不侵犯、通商、请求援助、威慑、施压、解除盟约、宣战、停战。

外交常见坑：

1.  联盟永久存在：加入期限、义务、退出成本和共同利益变化。
2.  好感度决定一切：拆分信任、利益、威胁和义务。
3.  所有国家自动联合最强者：加入地理、利益冲突、历史关系和联盟成本。
4.  AI 知道秘密外交：必须由情报事件发现。
5.  外交提案无限循环：失败后设置冷却和重试条件。
6.  条约没有后果：违约影响信任和记忆。
7.  弱国没有外交价值：考虑通道、资源、缓冲地带和牵制作用。

### 9.3 军事 AI

分为战争价值、战争准备、战争执行、战争结束与战后治理四层。

\[ W=G+T+P-C-R \]

-   (G)：土地、资源和经济收益。
-   (T)：战略位置收益。
-   (P)：政治收益。
-   (C)：兵力、财政、补给和机会成本。
-   (R)：战败、两线作战、联盟介入和战后治理风险。

战争前检查军力、补员、资金、粮食、弹药、补给、其他边境、潜在援军、地形、道路和占领成本。

军事坑点：

  坑点               后果                       处理
  ------------------ -------------------------- ------------------------
  只比较总兵力       忽略地形、补给和多线压力   综合战区评估
  宣战后无限投入     经济崩溃                   战争预算上限和止损
  目标过远           补给成本失控               可达性和补给成本
  不考虑第三方       被盟友夹击                 潜在参战方评估
  只会吞并           世界过快收敛               停战、赔款、割地、附庸
  不做战后治理       新领土持续叛乱             占领与整合计划
  军事目标频繁变化   军队反复调动               目标保持期
  军令重复下发       重复移动或任务冲突         命令幂等和当前命令检查

战争执行和战斗细节仍由军事系统负责；领主 AI
负责战略命令、战区优先级、增援、撤退和停战评估。

### 9.4 内政 AI

独立处理人口满意度、治安、忠诚、叛乱风险、税收压力、文化差异、战争疲劳、统治合法性和新占领地区整合。

若吞并后无法稳定治理，继续扩张可能是负收益。内政不能被简化成经济 AI
的一个建设评分。

### 9.5 情报 AI

负责侦察、威胁识别、实力估算、潜在联盟推断、军队集结识别和情报可信度更新。情报应有成本、延迟、失败概率和误判可能。

------------------------------------------------------------------------

## 10. 跨领域协调：Proposal Coordinator

这是防止多个领域互相打架的关键机制。

### 10.1 领域只提交 Proposal

经济、外交、军事和内政模块只生成提案，不直接执行。

``` ts
interface LordAIProposal {
  proposalId: string;
  domain: "economy" | "diplomacy" | "military" | "domestic";
  actionType: string;
  targetId?: string;

  utility: number;
  urgency: number;
  strategicContribution: number;

  preconditions: Condition[];
  resourceCost: ResourceAmount[];
  estimatedDuration: number;

  rationale: string[];
  conflictKeys: string[];
}
```

### 10.2 统一决策批次

``` ts
interface DecisionBatch {
  batchId: string;
  lordId: string;
  worldRevision: number;
  worldTime: number;

  triggerReasons: string[];
  candidateProposals: LordAIProposal[];

  selectedProposalIds: string[];
  rejectedReasons: Record<string, string>;

  resourceSnapshot: Record<string, number>;
  status: "evaluating" | "committed" | "aborted";
}
```

Coordinator 处理顺序：

1.  合并候选提案。
2.  校验前置条件。
3.  检查互斥冲突。
4.  按紧急度、生存价值、战略贡献、效用和成本排序。
5.  统一分配预算。
6.  原子预留资源。
7.  创建任务。
8.  记录未选提案和原因。

建议硬约束优先级：

1.  防止势力立即灭亡或核心领土被攻陷。
2.  保证基础运行和军队维护。
3.  履行强制义务。
4.  当前战略计划关键步骤。
5.  经济发展与长期建设。
6.  可选外交和低优先级投资。

优先级应可配置，不能写死成不可调整的全局规则。

### 10.3 冲突不只包括资源

还要定义行动冲突键，例如：

-   同一军团不能同时接受两个互斥目标。
-   同一地区不能同时安排互斥建设。
-   同一目标势力不能同时收到互相矛盾的外交提案。
-   同一任务链不能重复创建相同逻辑任务。
-   领主不能一边准备进攻某势力，一边无条件与其签订长期防御盟约。

------------------------------------------------------------------------

## 11. 任务生命周期、幂等和恢复

### 11.1 状态机

``` text
pending
   │ 前置条件满足
   ▼
 ready
   │ 执行器接收
   ▼
running
   ├─ 成功 → succeeded
   ├─ 可重试失败 → pending / ready
   ├─ 不可恢复失败 → failed
   ├─ 条件暂时不满足 → blocked
   ├─ 被新计划替代 → cancelled
   └─ 超过截止时间 → expired
```

状态转换只能由 Task Manager 控制。

### 11.2 失败分类

-   `TRANSIENT`：短暂失败，可重试。
-   `PRECONDITION_FAILED`：前置条件变化，需要重评估。
-   `RESOURCE_UNAVAILABLE`：资源不足，可等待或重规划。
-   `CONFLICT`：与其他任务冲突。
-   `PERMANENT`：不可恢复，例如目标不存在。
-   `EXPIRED`：任务过期。
-   `CANCELLED_BY_PLAN`：计划替换。
-   `SYSTEM_ERROR`：程序或数据异常。

每种失败必须有独立策略。不能所有失败都无限重试。

### 11.3 幂等

每个任务使用稳定 `idempotencyKey`，可由领主 ID、计划
ID、计划版本、任务类型、目标 ID 和逻辑序号派生。

执行前检查：

-   任务是否已成功。
-   对应命令是否已经提交。
-   是否存在相同幂等键的执行记录。
-   当前世界状态是否已经满足任务效果。

例如"征募 100 人"不能因事件重复派发而征募 200 人。

### 11.4 计划更新与旧任务

重规划后旧任务可能仍在执行，必须区分：

-   可立即取消：尚未开始的建设。
-   只能安全停止：正在进行的军队移动。
-   不可撤销：已经支付的外交费用、已经发生的战斗。

取消任务不等于回滚世界历史。不可撤销成本必须记录。

旧任务结果返回时校验
`planVersion`。若版本过期，只更新世界事实并触发重新评估，不得自动推进新计划。

### 11.5 存档与恢复

存档至少保存：

-   当前战略意图。
-   当前计划及版本。
-   未完成任务。
-   资源预留账本。
-   任务执行标识和幂等键。
-   对外认知与重要记忆。
-   调度器待处理标记或下次触发时间。
-   随机数流状态或可重建序号。

恢复流程：

1.  读取存档并进行版本迁移。
2.  对照真实世界状态重建资源账本。
3.  检查任务对应的执行记录。
4.  对运行中任务调用 `recover`。
5.  释放无效任务的资源预留。
6.  重新验证计划前置条件。
7.  恢复调度。

**不能盲目信任存档中的 `running` 状态。**
存档可能发生在任务执行中途，必须结合执行记录和真实世界状态判断是否已经生效。

------------------------------------------------------------------------

## 12. 事件驱动调度

### 12.1 事件与周期

采用事件触发局部评估、周期触发综合评估。

  触发             评估模块
  ---------------- ------------------
  本势力资源短缺   经济
  邻国宣战         军事、外交、战略
  领土被占         军事、内政、战略
  盟约违约         外交、记忆
  侦察情报更新     情报、军事
  建筑完成         经济
  任务失败         计划、任务
  领主继承         全部必要模块

周期建议（均使用游戏世界时间）：

-   每日：经济运行、军队维护、紧急任务。
-   每周：建设、征兵、局部军队任务。
-   每月：预算、外交、威胁和情报综合评估。
-   每季度：战略目标与计划重评估。
-   重大事件：立即触发对应领域。

不要把 AI 评估绑定到现实帧率或每帧 Update。

### 12.2 事件合并与脏标记

短时间内多个事件可能重复唤醒同一领主。建议采用 `dirtyFlags`：

``` ts
interface LordAIDirtyState {
  economy: boolean;
  diplomacy: boolean;
  military: boolean;
  intelligence: boolean;
  domestic: boolean;
  strategy: boolean;

  reasons: string[];
  firstDirtyAt: number;
  lastDirtyAt: number;
}
```

同一领域的低优先级事件可以合并；重大事件立即处理。刷新认知后再进行综合战略评估，避免不同领域基于不同世界快照决策。

每个事件应有唯一 ID
或业务去重键。相同领主、相同领域、相同世界修订号下不应重复构建相同上下文。

### 12.3 决策预算

限制：

-   每次最多评估的战略候选数。
-   每次规划最大节点数。
-   每轮最多创建的任务数。
-   每个世界 tick 最多处理的领主数。
-   重大决策可使用额外预算。

预算耗尽时延迟低优先级决策，不得阻塞世界模拟。

------------------------------------------------------------------------

## 13. 确定性、版本和可复现

### 13.1 随机数

-   不使用全局无种子随机数。
-   为每个领主或每次决策派生独立随机流。
-   种子由世界种子、领主 ID、决策序号等稳定字段生成。
-   随机性用于同分候选、人格差异、情报误差等，不用于绕过规则。
-   存档保存随机流状态或可重建序号。

### 13.2 决策日志

``` ts
interface DecisionLog {
  decisionId: string;
  lordId: string;
  worldTime: number;
  worldRevision: number;

  triggerReasons: string[];
  currentIntentId?: string;

  contextHash: string;
  candidateScores: {
    candidateId: string;
    score: number;
    factors: Record<string, number>;
  }[];

  selectedCandidateId?: string;
  selectedReason: string[];

  createdTaskIds: string[];
  rejectedReasons: string[];
}
```

不必永久保存完整世界快照，可保存关键输入摘要、版本号、哈希和必要调试快照。

### 13.3 版本兼容

决策配置、人格模型、目标定义和 Handler payload 都应有版本号。

-   已运行任务按兼容规则执行。
-   新决策使用新版本。
-   旧计划无法迁移时安全取消并重规划。
-   新版本 Handler 不得误解释旧版本 payload。

------------------------------------------------------------------------

## 14. 性能设计

### 14.1 主要性能风险

1.  所有领主每个 tick 都运行完整决策。
2.  每个领主遍历所有势力、地区和军队。
3.  计划搜索没有节点上限。
4.  多事件导致重复唤醒。
5.  大量任务每 tick 轮询。
6.  威胁、关系、经济预测重复计算。
7.  决策日志无限增长。

### 14.2 优化方案

-   事件驱动唤醒，不做每帧全量更新。
-   建立按势力索引的领土、军队、关系和资源查询。
-   使用世界修订号或领域修订号缓存派生数据。
-   缓存威胁评估、路径可达性和经济预测。
-   任务在开始、进度变化、完成、失败等事件上更新；持续任务使用定时
    tick。
-   低优先级领主分批处理。
-   计划搜索设置最大节点数、深度和时间预算。
-   普通记忆归档摘要，重要记忆长期保留。
-   只在状态变化时写入存档。

假设有 `F` 个势力、每个势力 `T` 个任务、每次决策 `A` 个候选：

-   领域评分通常为 `O(A)`。
-   全量扫描所有势力可能达到 `O(F²)`。
-   应按邻接、关系和情报索引缩小候选集合。
-   GOAP 和 MCTS 必须有节点/模拟次数上限。

------------------------------------------------------------------------

## 15. 挑战性与公平性

### 15.1 不允许全知

-   公开行为：战争、占领、公开盟约等可较快获知。
-   半公开行为：军队调动、贸易变化等需要观察条件。
-   隐秘行为：秘密结盟、隐藏军力等需要侦察或事件揭露。
-   推测行为：允许 AI 推断，但保留不确定性。

### 15.2 不允许完美预测

AI
的错误来源可以是情报过期、侦察失败、人格偏见、能力差异、计算预算有限、意图误判、内部约束和多势力同时行动。

不要通过暗中增加资源、军队或不合理收益制造挑战。难度应主要来自决策质量、反应速度、联盟协同和玩家承担的真实战略代价。

难度可调整情报速度、重评估频率、计算预算、领主能力、执行效率和经验学习速度。不要把资源产量加成作为主要难度手段。

------------------------------------------------------------------------

## 16. 推荐代码目录

``` text
src/
  ai/
    lord/
      core/
        lord-ai-runtime.ts
        lord-ai-context.ts
        lord-ai-profile.ts
        lord-ai-config.ts

      scheduler/
        decision-scheduler.ts
        dirty-state.ts
        decision-budget.ts
        event-coalescer.ts

      strategy/
        strategic-evaluator.ts
        strategic-intent.ts
        goal-catalog.ts
        goal-switch-policy.ts

      planning/
        htn-planner.ts
        goap-planner.ts
        plan-validator.ts
        plan-replanner.ts
        planning-action-registry.ts

      domain/
        economy/
        diplomacy/
        military/
        domestic/
        intelligence/

      coordination/
        decision-batch.ts
        proposal-coordinator.ts
        resource-ledger.ts
        conflict-resolver.ts

      task/
        lord-task.ts
        lord-task-manager.ts
        lord-task-registry.ts
        task-state-machine.ts
        task-recovery.ts

      cognition/
        belief-state.ts
        intelligence-store.ts
        relation-model.ts
        memory-store.ts
        threat-assessor.ts

      adapter/
        game-command-adapter.ts
        economy-task-handlers.ts
        diplomacy-task-handlers.ts
        military-task-handlers.ts

      diagnostics/
        decision-log.ts
        ai-debug-view.ts
        simulation-metrics.ts

      tests/
        unit/
        integration/
        simulation/
```

目录是职责建议。项目已有 `world/`、`task/`、`events/`
等基础模块时优先复用，不要复制基础设施。

------------------------------------------------------------------------

## 17. 核心接口建议

``` ts
interface LordAIContext {
  lordId: string;
  factionId: string;
  worldTime: number;
  worldRevision: number;

  self: FactionReadModel;
  beliefs: FactionBelief[];
  currentIntent?: StrategicIntent;
  activePlans: LordPlan[];
  activeTasks: LordTask[];

  resourceLedger: ResourceLedger;
  triggerReasons: string[];
}

interface LordAIDecisionModule {
  evaluate(context: LordAIContext): LordAIProposal[];
}

interface LordAIScheduler {
  markDirty(lordId: string, domain: string, reason: string): void;
  schedule(lordId: string, worldTime: number): void;
}
```

运行流程示意：

``` ts
class LordAIRuntime {
  async evaluateLord(lordId: string, trigger: DecisionTrigger) {
    const context = this.contextBuilder.build(lordId, trigger);

    const strategyResult = this.strategy.evaluate(context);
    const planningResult = this.planner.evaluate(context, strategyResult);

    const proposals = [
      ...this.economy.evaluate(context),
      ...this.diplomacy.evaluate(context),
      ...this.military.evaluate(context),
      ...this.domestic.evaluate(context),
    ];

    const batch = this.coordinator.resolve(
      context,
      strategyResult,
      planningResult,
      proposals
    );

    return this.taskManager.commit(batch);
  }
}
```

实际实现中应按脏标记按需运行模块，不能每次无条件执行全部领域。跨异步边界提交时，必须重新校验
`worldRevision`、计划版本和资源账本版本。

------------------------------------------------------------------------

## 18. 测试与验收体系

### 18.1 单元测试

-   Utility 评分归一化和权重。
-   目标切换滞回。
-   资源预留、释放和部分扣除。
-   任务状态转换。
-   幂等键重复提交。
-   情报衰减与可信度更新。
-   关系评价和记忆衰减。
-   计划依赖与重规划。
-   事件去重与合并。

### 18.2 集成测试

-   经济、外交、军事同时申请预算，不发生超支。
-   计划更新后旧任务不会推进新计划。
-   世界状态变化后任务前置条件重新校验。
-   任务执行中存档，加载后不重复执行。
-   重复事件不会重复征兵、建造或宣战。
-   资源短缺后任务能释放预留并合理重规划。
-   领土被占后能触发战略目标调整。

### 18.3 长期模拟测试

建立无玩家干预的批量模拟环境：

-   5～10 个势力运行数十年。
-   多种初始经济、地理和人格配置。
-   多个固定世界种子。
-   注入灾害、战争、资源短缺、领主继承等事件。
-   记录战略目标、计划、任务和结果。

关注指标：

  指标             目的
  ---------------- ------------------------
  破产率           经济是否失控
  军队维护违约率   财政与军事预算是否协调
  目标切换频率     战略是否摇摆
  计划完成率       规划是否可行
  任务失败率       执行条件和预测是否合理
  资源闲置率       是否过度保守
  战争持续时间     是否陷入无意义消耗
  战后叛乱率       是否考虑治理成本
  联盟平均寿命     外交是否僵化
  势力灭亡分布     世界是否过快收敛
  行为多样性       人格和局势是否产生差异
  玩家策略胜率     挑战性与公平性

不能简单追求 AI 胜率越高越好。AI
全面压制玩家或世界很快只剩一个势力，都可能是设计失败。

### 18.4 固定场景回归

1.  财政贫弱小国：优先生存、储备和外交，不盲目扩军。
2.  资源富裕但军力弱小国：将经济优势转化为防御能力。
3.  强国两线受敌：合理分配军事力量、求援和止损。
4.  玩家快速吞并邻国：周边势力提高威胁评估并调整外交。
5.  盟友背叛：更新记忆、信任和外交策略。
6.  目标国突然结盟：取消或调整战争计划。
7.  战后持续叛乱：治理优先级高于继续扩张。
8.  资源链断裂：经济重规划并释放无效任务预留。
9.  领主继承：人格变化后处理旧目标和旧任务。
10. 任务执行中存档：恢复后不重复扣费和下令。

------------------------------------------------------------------------

## 19. 分阶段开发计划

### P0：可靠执行骨架

实现 Runtime、决策上下文、事件唤醒、Proposal、Resource Ledger、Task
Manager、Handler Registry、决策日志、幂等和恢复。

验收： - 多领域不会重复花费资源。 - 任务不会重复执行。 -
任务失败能够释放资源。 - 存档恢复不会重复建造、征兵或提交外交命令。 -
事件风暴不会造成重复完整决策。

### P1：基础经济与防御

实现收支预测、建筑投资、维护预算、基础征兵、周边威胁估算、防御和恢复目标。

验收： - 不长期破产。 - 不无上限扩军。 - 能随威胁提高防御优先级。 -
不因建设导致基础运行资金断裂。

### P2：战略目标与计划

实现 Strategic Intent、Utility AI、目标滞回、HTN
分解、计划依赖、重规划、任务取消和过期。

验收： - 维持中长期目标。 - 不因小幅数值变化频繁换目标。 -
关键前置条件失效时能重规划。 - 目标达成后能转向下一目标。

### P3：外交与认知

实现多维关系、Belief
State、情报来源和衰减、历史记忆、结盟、制衡、威慑和违约处理。

验收： - 不读取隐藏信息。 - 对玩家扩张作出有延迟、有依据的反应。 -
联盟随利益变化调整。 - 历史违约影响信任，但不会永久锁死外交。

### P4：战争与战后治理

实现战争价值、战争准备、战区与补给评估、多军团协调、停战、占领整合和叛乱风险。

验收： - 不因局部优势无条件开战。 - 考虑第三方介入和两线风险。 -
战争成本过高时能停战。 - 吞并后不会忽略治理。

### P5：高级博弈

实现有限深度模拟、复杂联盟网络、情报欺骗、反侦察、战略经验学习和可选
MCTS。

验收： - 高级算法带来可测量的决策改善。 - 计算预算可控。 -
关闭高级搜索时基础 AI 仍可正常运行。

------------------------------------------------------------------------

## 20. 高风险坑点检查表

  \#   风险                典型症状               必须措施
  ---- ------------------- ---------------------- --------------------------
  1    AI 直接改世界状态   绕过规则、数据不一致   只通过命令/Handler
  2    多领域重复花费      财政负数、任务抢资源   统一资源账本
  3    计划与任务混淆      目标变更后旧任务继续   独立模型和版本关联
  4    任务重复提交        重复征兵、建造         幂等键和执行记录
  5    失败无限重试        事件循环、性能下降     失败分类、重试上限
  6    目标频繁切换        AI 行为摇摆            滞回、保持时间、切换成本
  7    情报全知            玩家秘密行动无意义     独立认知状态
  8    规划搜索失控        世界卡顿               节点预算和深度上限
  9    事件触发风暴        同一领主重复评估       脏标记和事件合并
  10   旧任务污染新计划    过期任务改变战略       planVersion 校验
  11   资源预留泄漏        有资源却无法使用       失败/取消释放和对账
  12   部分执行结算错误    资源或单位数量异常     Handler 返回明确结果
  13   存档恢复重复执行    重复扣费或下令         执行记录和幂等恢复
  14   世界状态过期        基于旧信息提交命令     worldRevision 校验
  15   AI 与游戏规则重复   两套规则结果不同       AI 预测、游戏规则裁决
  16   人格差异无效        所有领主行为相同       权重、风险和记忆评价
  17   只追求最优          行为单一像机器         人格、约束、有限信息
  18   战争无退出机制      无限战争和经济崩溃     止损、停战和战争目标
  19   吞并不算治理        领土越多越容易崩溃     占领成本和整合计划
  20   指标单一            胜率高但世界体验差     多维长期模拟指标

------------------------------------------------------------------------

## 21. 最终技术决策

本项目建议正式采用：

1.  运行模式：事件驱动为主，周期评估为辅。
2.  战略决策：Utility AI，带目标切换滞回。
3.  战略目标：Strategic Intent，具有成功、失败和过期条件。
4.  计划分解：HTN 管理阶段，GOAP 处理有限局部路径。
5.  领域 AI：经济、外交、军事、内政、情报分模块。
6.  跨领域协调：统一 Proposal Coordinator。
7.  资源管理：Resource Ledger 统一预算、预留、释放和对账。
8.  任务执行：Task Manager + Handler Registry，复用现有游戏执行框架。
9.  对外认知：Belief State 与真实世界状态分离。
10. 历史记忆：事件事实与主观评价分开。
11. 稳定性：幂等、版本校验、失败分类、恢复协议。
12. 性能：脏标记、事件合并、缓存和决策预算。
13. 高级搜索：MCTS 后置，仅用于重大决策。
14. 验证：单元测试、集成测试、长期多势力模拟和固定场景回归。

## 22. 结语：最重要的闭环

领主 AI
的难点不在于写出一个复杂的"聪明算法"，而在于让战略、计划、领域决策、资源协调、任务执行和世界认知形成长期稳定的闭环：

``` text
观察世界
  → 形成认知
  → 选择战略目标
  → 制定计划
  → 提交行动提案
  → 统一协调资源
  → 通过游戏 Handler 执行
  → 接收结果事件
  → 更新记忆与认知
  → 继续执行或重规划
```

优先保证这个闭环可靠。后续增加更复杂的外交、军事、人格、情报或搜索算法，都应建立在这个闭环之上，而不是另建一套平行系统。
