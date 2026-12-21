# 出征与战斗系统战斗 UI 技术设计文档 v1.1

- 更新日期：2026-12-21
- 文档状态：**现行基线**（`v1.0` 保留为初始设想归档）
- 对应策划：`docs/战斗/UI界面/出征与战斗系统战斗UI策划设计文档_v1.1.md`
- 规则与领域基线：`docs/战斗/出征与战斗系统技术设计文档_v2.2.md`、`docs/评审文档/状态枚举/枚举状态选型.md`
- 引擎与语言：**Cocos Creator 3.8.8 / TypeScript**
- 渲染策略：
  - **路线 1（现行首版）**：2D UI + 极简 256×256 纯白几何图集（`Sprite.Type.FILLED`）+ 静态/动态分层 `Graphics` + 可选 Shader
  - **路线 2（演进预留）**：同一套 HUD / Store / Adapter / Gateway，通过策略接口替换 `TacticalMapView` 内部的 `ITacticalCoordinateMapper`（梯形透视投影）与 `ITacticalMapRenderer`（静态地形底图 Sprite + 12 兵种 2.5D 微缩图集 + 轻量烟火粒子），缺失资产时自动回退至路线 1

---

## 1. 技术边界与工程规范对齐

1. **只读投影边界**：UI 仅订阅 Battle Runtime 导出的只读 `BattleUISnapshot` 与确定性 `BattleUIEvent`，绝不直接持有可变 `BattleState`，绝不在表现层重算仇恨、目标分配、命中、克制、伤亡或资源结算。
2. **严守侦查脱敏边界**：敌方未侦查数据的裁剪与估算区间生成**必须在 `BattleSnapshotAdapter`（Runtime → UI 投影出口）完成**，UI 侧内存不保留任何未侦查敌方精确值。
3. **不阻塞、不扰动 PRNG**：所有表现动画独立运行于 UI 帧循环（`AnimationScheduler`），不得阻塞 `BattleRuntime` 的 `BattleTick` 推进，也不得调用战斗 PRNG（`targetRng / hitRng / casualtyRng / injuryRng / eventRng`）。
4. **工程目录与规范对齐**：
   - 全项目源码统一落位 `assets/src/`，战斗 UI 独立落位 **`assets/src/battle-ui/`**（单向依赖 `assets/src/battle/` 导出的只读契约类型与 `assets/src/config/config-loader.ts`，反向严禁依赖）。
   - 所有互斥状态采用字符串联合或冻结顺序枚举，遵循 `docs/评审文档/状态枚举/枚举状态选型.md`，字段值与 `v2.2` 技术文档严格同名（避免 `running` vs `fighting`、`light` vs `light_injury` 口径分裂）。
   - 所有兵种名、图标键、军官技能卡文案与消耗提示均由 `config-loader` 加载 `config/unit/{Unit, Unit_Rank, Officer_Rank, Officer_Skill}`，禁止硬编码。

---

## 2. 模块结构与目录落位

```text
BattleScene
└── BattleUIRoot
    ├── TopStatusBar
    ├── LeftCommandPanel
    │   ├── FriendlyForceSummary
    │   ├── FriendlyUnitScrollView      # 独立 ScrollView，防 12 兵种溢出
    │   └── OfficerSkillDeck            # 最多 3 张军官卡槽（1 主将 + 0~2 副将）
    ├── TacticalMapView                 # 通过 ITacticalMapRenderer 支持路线 1 / 路线 2 切换
    │   ├── TerrainLayer                # 路线1: 静态Graphics等高线 / 路线2: 静态地形Sprite
    │   ├── GridAndZoneLayer            # 正交网格或梯形透视网格 + 前后线/迷雾罩层
    │   ├── FortificationLayer          # 分段工兵战壕折线或沙袋贴图
    │   ├── CohortClusterLayer          # 视觉聚合编组节点池（每方 8~14 个，路线2按 ny 排序）
    │   ├── ProjectileLayer             # 动态 Graphics 弹道/脉冲/弧线层
    │   ├── ImpactLayer                 # 冲击波环 / 路线2爆炸序列帧与 ParticleSystem2D
    │   ├── FloatingNumberLayer         # 浮动数字对象池（上限 12）
    │   └── CohortInspectOverlay        # 点击节点弹出的只读检视浮卡
    ├── RightIntelPanel
    ├── BottomBattleFeed                # 左地形战壕卡 + 中三标签流 + 右战损与命令
    ├── BattleResultPanel               # 结算报告（对齐 BattleSettlementLedger）
    └── ModalOverlayLayer               # 撤退二次确认弹窗 / 技能选目标提示
```

建议源码目录（统一落位于 `assets/src/`）：

```text
assets/src/battle-ui/
  core/
    battle-ui-controller.ts
    battle-snapshot-adapter.ts          # 含敌方侦查脱敏裁剪 + 视觉聚合
    battle-event-adapter.ts
    presentation-event-queue.ts
    animation-scheduler.ts
    ui-state-store.ts
    battle-command-gateway.ts
  tactical-map/
    tactical-map-view.ts
    tactical-map-contracts.ts           # ITacticalCoordinateMapper & ITacticalMapRenderer
    cluster-aggregator.ts               # 多军阶/HP桶 Cohort -> 每方 8~14 视觉聚合节点
    route1-procedural/
      ortho-layout-mapper.ts
      procedural-terrain-renderer.ts
      procedural-cohort-renderer.ts
      procedural-fortification-renderer.ts
    route2-hybrid/                      # 路线 2 预留实现（依赖图片资源就绪）
      perspective-homography-mapper.ts
      hybrid-terrain-renderer.ts
      hybrid-cohort-sprite-renderer.ts
      hybrid-impact-renderer.ts
    shared/
      projectile-renderer.ts
      floating-number-pool.ts
  panels/
    top-status-bar.ts
    friendly-force-panel.ts
    enemy-intel-panel.ts
    officer-skill-deck.ts
    battle-feed-panel.ts
    retreat-confirm-dialog.ts
    battle-result-panel.ts
  data/
    battle-ui-models.ts
    battle-ui-config.ts
```

---

## 3. 数据流与同步原则

```text
BattleRuntime (assets/src/battle/)
  ├── BattleState (内部权威状态，UI 不可直接访问)
  └── BattleEvent (确定性事件流)
        │
        ├──▶ BattleSnapshotAdapter（侦查脱敏裁剪 + 视觉聚合）──▶ UIStateStore
        │                                                           ├──▶ TopStatusBar
        │                                                           ├──▶ FriendlyForcePanel
        │                                                           ├──▶ EnemyIntelPanel
        │                                                           ├──▶ TacticalMapView
        │                                                           └──▶ BottomBattleFeed / Result
        │
        └──▶ BattleEventAdapter（去重/排序/脱敏）──▶ PresentationEventQueue ──▶ AnimationScheduler
                                                                                  ├──▶ ProjectileRenderer
                                                                                  ├──▶ ImpactRenderer
                                                                                  └──▶ FloatingNumberPool
```

- `BattleUISnapshot` 负责首屏、断线/读档恢复与全量校准；`BattleUIEvent` 负责增量动画与实时日志。
- 表现队列拥堵时仅允许合并同类普通浮动数字，关键事件（炮击命中、战壕摧毁、军官技能、撤退/战果）禁止丢弃；动画最终数值必须被最新快照校准。

---

## 4. 对齐 `v2.2` 的只读投影数据模型

状态枚举与字段命名严格对齐 `docs/战斗/出征与战斗系统技术设计文档_v2.2.md` 第 3 节与《枚举状态选型》：

```ts
// 复用 v2.2 领域枚举（禁止 UI 侧另起别名造成口径分裂）
export type BattleSide = 'attacker' | 'defender';
export type BattleMode = 'auto' | 'manual';
export type BattleStatus =
  | 'preparing'
  | 'fighting'
  | 'retreating'
  | 'settling'
  | 'victory'
  | 'defeat'
  | 'draw'
  | 'timeout';

export type InjuryStatus =
  | 'healthy'
  | 'light_injury'
  | 'heavy_injury'
  | 'unconscious';

export type SoldierRankTier = 0 | 1 | 2 | 3;
export type OfficerQuotaTier = 'JUNIOR' | 'SENIOR' | 'SUPREME';
export type IntelLevel = 'unknown' | 'estimated' | 'confirmed';
export type BattleRenderRoute = 'route1_procedural' | 'route2_hybrid';

export interface TrenchProjection {
  maxHp: number;
  currentHp: number;
  redirectRate: number;       // 默认 0.30
  damageReduction: number;    // 默认 0.40
  destroyed: boolean;
}

export interface ActiveBuffProjection {
  buffId: string;
  side: BattleSide;
  skillId: string;
  skillName: string;
  effectSummary: string;
  remainingTicks: number;
  isPubliclyObserved: boolean; // 敌方 Buff 仅公开观测到的进入投影
}

export interface BattleUISnapshot {
  battleId: string;
  rulesVersion: string;
  revision: number;
  status: BattleStatus;
  mode: BattleMode;
  battleTick: number;
  round: number;
  elapsedRealSeconds: number;
  elapsedWorldDays: number;   // 1 真实秒 = 0.5 世界日（默认 scale = 1.0）
  worldPaused: boolean;
  terrainId: string;
  terrainCapacityMax: number;
  pointKind: 'normal' | 'territory_core';
  weatherId?: string;
  playerSide: BattleSide;     // 玩家永远显示在左侧，用此字段渲染顶部进攻/防守徽标
  friendly: FriendlySideProjection;
  enemy: EnemyIntelSideProjection;
  activeBuffs: ActiveBuffProjection[];
}

export interface FriendlySideProjection {
  side: BattleSide;
  factionName: string;
  totalHealthy: number;
  totalInjured: number;
  permanentDeaths: number;
  frontlineCount: number;
  rearCount: number;
  capacityUsed: number;
  capacityMax: number;
  morale: number;
  rearCongestionPenalty: number;        // 后勤拥堵惩罚 [0, 1]
  emergencyReinforceUntilTick: number;  // > battleTick 时提示 +20% 易伤
  trench?: TrenchProjection;
  resources: {
    ammo: number;
    medicine: number;
    foodConsumed: number;
    knowledgeEstimated: number;
  };
  unitRows: FriendlyUnitRowProjection[];
  visualClusters: TacticalVisualCluster[]; // 聚合后的 8~14 个沙盘节点
  officerCards: OfficerCardProjection[];   // 最多 3 名军官的技能卡
}

export interface FriendlyUnitRowProjection {
  unitTypeId: string;
  frontlineCount: number;
  rearCount: number;
  avgHpRatio: number;
  attackReady: boolean;
  roundsUntilNextAttack: number;
  ammoPerRound: number;
  rankCounts: Record<SoldierRankTier, number>;
  injuryCounts: Record<InjuryStatus, number>;
}

/** 敌方投影：由 BattleSnapshotAdapter 在出口严格脱敏，UI 无法读取未侦查精确值 */
export interface EnemyIntelSideProjection {
  side: BattleSide;
  factionName: string;
  intelCompleteness: number;            // [0, 1]
  intelSummaryLevel: IntelLevel;
  confirmedFrontlineCount: number;
  estimatedTotalMin: number;
  estimatedTotalMax: number;
  confirmedPermanentDeaths: number;
  observedTrench?: TrenchProjection;
  unitIntelRows: EnemyUnitIntelProjection[];
  visualClusters: TacticalVisualCluster[];
  observedOfficerEffects: Array<{
    skillId: string;
    skillName: string;
    isPassive: boolean;
    summary: string;
  }>;
}

export interface EnemyUnitIntelProjection {
  unitTypeId?: string;                  // unknown 时为 undefined
  intelLevel: IntelLevel;
  exactCount?: number;                  // 仅 confirmed 填充
  minCount?: number;                    // 仅 estimated / unknown 填充
  maxCount?: number;
  avgHpRatio?: number;                  // 仅 confirmed 填充
  position?: 'frontline' | 'rear';
}

export interface OfficerCardProjection {
  officerId: string;
  rankLevel: number;                    // 1少尉 ~ 10上将
  quotaTier: OfficerQuotaTier;
  skillId: string;
  skillName: string;
  isPassive: boolean;
  cooldownTicks: number;
  cooldownRemainingTicks: number;
  durationRemainingTicks: number;
  sharedCooldownKey?: string;           // 同名主动技能全军共享冷却防叠乘
  consumesRealResource: boolean;
  resourceCostPreview?: string;         // 如 "耗弹 200" / "耗药 12"
  requiresTarget: boolean;              // 如「焦点集火」需点选敌方兵种
  canCast: boolean;
  disabledReason?: string;
}

/** 沙盘聚合视觉节点（解决多军阶/多HP桶导致的 40~60 节点重叠问题） */
export interface TacticalVisualCluster {
  clusterId: string;                    // 稳定确定性 ID，如 "friendly:frontline:infantry:0"
  side: BattleSide;
  isPlayerSide: boolean;
  position: 'frontline' | 'rear';
  unitTypeId?: string;                  // unknown 时为空
  isInjuredPool: boolean;
  intelLevel: IntelLevel;
  displayCount: number;                 // confirmed 用精确值；estimated 用区间中值计算尺寸
  displayLabel: string;                 // 如 "突击 180" / "狙击 ~70-110" / "未知编组 ?"
  avgHpRatio: number;
  anchorNorm: { x: number; y: number }; // 归一化逻辑坐标 [0,1]×[0,1]
  detailSummary?: {
    rankCounts: Record<SoldierRankTier, number>;
    injuryCounts: Record<InjuryStatus, number>;
    capacityUsed: number;
    attackReady: boolean;
    underTrenchCover: boolean;
  };
}
```

事件基类强制包含 `eventId`、`battleId`、`tick`、`sequence` 用于去重与排序；常规医疗进度不产生战中逐轮治疗完成事件，仅当 `CAST_OFFICER_SKILL(OSK_LOG_A1)` 触发「战地抢救」即时完成治疗时发送 `EMERGENCY_HEAL_COMPLETED` 事件。

---

## 5. 视觉聚合算法与双坐标映射

### 5.1 视觉聚合（`cluster-aggregator.ts`）
1. **后方伤员独立成池**：所有 `position === 'rear' && injuryStatus !== 'healthy'` 聚合成 1 个己方后方伤员节点（虚线边框 + 十字/医疗帐篷）。
2. **常规编组聚合**：其余存活 Cohort 按 `(isPlayerSide, position, unitTypeId)` 聚合为单节点；仅当单类前线主力（如 `infantry`）人数占比过高且便于表现翼侧火控时，按确定性比例拆分为北/南最多 2 个锚点。
3. **节点上限**：每方稳定维持 **8~14 个视觉节点**，彻底杜绝 12 兵种满编时的重叠遮挡。
4. **锚点稳定性**：锚点按 `(side, position, unitTypeId, wingIndex)` 查表 + 确定性微偏移生成，禁止每次刷新随机抖动。

### 5.2 双渲染路线抽象接口（路线 1 → 路线 2 零侵入切换）

所有逻辑数据均输出统一的归一化坐标 `Vec2N { x: [0,1], y: [0,1] }`，通过策略接口解耦坐标投影与绘制后端：

```ts
export interface Vec2N { x: number; y: number; }
export interface MappedPoint {
  x: number;
  y: number;
  depthScale: number; // 路线1恒为 1.0；路线2随纵深从 ~0.72 过渡到 ~1.16
  zOrder: number;     // 路线2按 y 从远到近排序确保 2.5D 遮挡正确
}

export interface ITacticalCoordinateMapper {
  mapToUI(p: Vec2N, viewWidth: number, viewHeight: number): MappedPoint;
}

export interface ITacticalMapRenderer {
  readonly route: BattleRenderRoute;
  init(terrainId: string, viewWidth: number, viewHeight: number): Promise<void>;
  renderSnapshot(snapshot: BattleUISnapshot): void;
  playAttackEffect(event: BattleUIEvent): void;
  onViewportResized(viewWidth: number, viewHeight: number): void;
  dispose(): void;
}
```

- **路线 1 · 正交平面映射（`OrthoLayoutMapper`）**：
  ```ts
  x = (p.x - 0.5) * viewWidth;
  y = (0.5 - p.y) * viewHeight; // Cocos UI 坐标系 Y 向上
  depthScale = 1.0;
  ```
- **路线 2 · 梯形透视映射（`PerspectiveHomographyMapper`，预留）**：
  ```ts
  const perspY = Math.pow(p.y, 1.16);
  const screenY = topY + (botY - topY) * perspY;
  const leftX = topLeftX + (botLeftX - topLeftX) * perspY;
  const rightX = topRightX + (botRightX - topRightX) * perspY;
  const screenX = leftX + (rightX - leftX) * p.x;
  const depthScale = 0.72 + 0.44 * perspY;
  ```
- **自动回退机制**：初始化路线 2 渲染器时校验对应地形底图与兵种图集是否就绪；任一关键资源缺失或用户开启低性能降级模式时，自动实例化 `route1_procedural` 后端，零报错、零功能损失。

---

## 6. Cocos Creator 3.8.8 渲染选型与合批优化

### 6.1 路线 1 渲染方案（避免 `Graphics` 每帧重绘陷阱）
- **静态背景层（`ProceduralTerrainRenderer`）**：等高线、台阶虚线、稀疏战术网格与分区点阵**仅在 `init()` 或视口尺寸变化时绘制一次**，运行期 0 重绘。
- **高频更新外环（HP 环 / 技能 CD 环 / 节点底盘）**：**禁止每帧调用 `Graphics.clear()` 重画所有圆弧**（会频繁重建顶点 Mesh 并打断合批且边缘易锯齿）。首版内置 **1 张 `256×256` 极简纯白程序化几何图集**（含实心圆、抗锯齿圆环、方、菱、六边、柔光点），通过 `Sprite.Type.FILLED`（`RADIAL` 模式）+ 顶点染色实现平滑抗锯齿与全节点合批，完全满足零美术立绘/贴图约束。
- **动态瞬时层（`ProjectileLayer` / `ImpactLayer`）**：仅攻击脉冲、炮击抛物弧线与冲击波使用独立 `Graphics` 组件，按脏标（有活跃动效时）重绘，空闲时零消耗。
- **侧栏溢出防护**：`FriendlyUnitScrollView` 与 `EnemyIntelScrollView` 使用 Cocos `ScrollView` + `Layout`，固定外框高度，确保 12 兵种全上阵时不遮挡底部军官技能卡槽。

### 6.2 路线 2 资源目录契约与内存预算（预留）
待图片资源就绪后，按以下约定目录落盘即可被 `Hybrid25DTacticalRenderer` 自动识别：

```text
assets/resources/textures/battle-ui/
  terrains/
    bg_plains.webp         # 1920x1080 静态地形（平原）
    bg_forest.webp         # 1920x1080 静态地形（山林）
    bg_highland.webp       # 1920x1080 静态地形（高地）
    bg_riverbank.webp      # 1920x1080 静态地形（河滩）
    bg_basin.webp          # 1920x1080 静态地形（盆地）
  units/
    battle_units_atlas.plist + .png   # 1024x1024：12兵种中性灰度微缩Sprite + 战壕/医疗帐篷/未知旗标
  fx/
    battle_fx_atlas.plist + .png      # 1024x1024：炮击爆炸序列帧 + 烟雾/火星/耀斑粒子贴图
  ui/
    battle_hud_atlas.plist + .png     # 512x512：金属角饰、VS徽标、5地形小图标、军官技能流派图标
```

- **染色与镜像复用**：12 兵种图元统一朝右绘制、采用中性灰度底 + 轻量化阵营染色 Shader/Color Tint，红方通过 `node.setScale(-depthScale, depthScale, 1)` 水平翻转，图集数量直接减半。
- **单场显存预算**：仅按 `snapshot.terrainId` 按需加载 **1 张**当前地形底图（切换/退出战斗释放）+ 1 张兵种图集 + 1 张特效图集，总纹理显存控制在 `~16~20 MB` 以内。

---

## 7. 数字滚动、炮击四阶段与战壕轮换

- **数字滚动**：沿用 `easeOutCubic` 插值器，驱动来源严格限定为 `COHORT_CASUALTY` / `RESOURCE_CONSUMED` 等确定性事件，最终值由快照修订号（`revision`）校准。
- **浮动数字对象池**：预分配 12 个 `Label` 节点循环复用，严禁高频伤亡时 `instantiate` / `destroy`；同 `(side, unitTypeId, category)` 在 `250~400ms` 窗口内合并。
- **炮击表现链**：支持完整事件链（`ATTACK_STARTED → PROJECTILE_CREATED → HIT/MISS → DAMAGE_APPLIED → CASUALTY_UPDATED`）与精简事件降级；落空事件仅触发偏移淡出弹道，**禁止触发冲击环或伤害漂字**。
- **快照抢占原则**：若补位/轮换/炮击动画期间收到更高 `revision` 的恢复快照，立即中止过期 Tween 并按最新快照重建位置与状态。

---

## 8. 命令网关与撤退预检

```ts
export type CommandStatus =
  | 'submitted'
  | 'queued'
  | 'executing'
  | 'completed'
  | 'rejected'
  | 'cancelled';

export interface CommandResult {
  commandId: string;
  status: CommandStatus;
  reasonCode?: string;
  message?: string;
}

export interface RetreatPrecheckView {
  canRetreat: boolean;
  disabledReason?: string;
  extraResourceCost: Record<string, number>; // 0.5 世界日存活人员消耗
  pursuitRiskProbability: number;
  willRecoverInjuredOnSuccess: boolean;
}

export interface BattleCommandGateway {
  setBattleMode(mode: BattleMode): Promise<CommandResult>;
  setBattleSpeed(speed: number): Promise<CommandResult>;
  pauseBattle(): Promise<CommandResult>;
  resumeBattle(): Promise<CommandResult>;
  castOfficerSkill(officerId: string, skillId: string, targetUnitTypeId?: string): Promise<CommandResult>;
  issueTacticalCommand(command: TacticalCommand): Promise<CommandResult>;
  precheckRetreat(): Promise<RetreatPrecheckView>;
  confirmRetreat(): Promise<CommandResult>;
}
```

- 撤退预检仅用于弹窗展示，最终校验与 0.5 世界日扣费、追击判定一律由 Runtime 原子执行。

---

## 9. 性能预算、测试验收与实施顺序

### 9.1 性能预算（路线 1 / 路线 2 通用）
- 常驻 UI 节点 `<= 320`；每方沙盘聚合节点 `8~14` 个（硬上限 `20`）；同屏浮动数字 `<= 12`；同屏活跃弹道/冲击波 `<= 20`；内存日志保留最近 `100` 条。
- 状态更新采用事件驱动（无每帧全量轮询）；低性能模式自动关闭粒子/噪声 Shader 并强制回退 `route1_procedural`。

### 9.2 核心验收测试项
1. **聚合与溢出验收**：12 兵种 × 4 军阶 × 4 伤情满编压测下，每方视觉节点 `<= 14` 且无重叠，左侧 `ScrollView` 与 3 张军官卡零裁切。
2. **侦查脱敏验收**：断言 UI 侧内存中的 `EnemyIntelSideProjection` 不含任何 `unknown` 兵种精确人数或敌方未触发技能 CD。
3. **规则对齐验收**：落空事件 0 伤害漂字；常规医疗不改写战中快照；战壕受损闪白与归零淡出一致；撤退不推进世界时间。
4. **幂等与恢复验收**：同一 `eventId` 重复投递 10 次仅播 1 次关键反馈；乱序事件与中途快照恢复后最终展示与权威 `BattleState` 100% 一致；UI 开关/倍速/点击选中节点完全不改变 Battle Runtime 随机数序列与战果。
5. **双路线切换验收**：在 `route1_procedural` 与 `route2_hybrid`（及缺资源回退）之间切换，HUD 面板、命令队列与快照状态零改动、零泄漏。

### 9.3 实施顺序
1. **阶段 A（框架与只读契约）**：落地 `assets/src/battle-ui/` 目录、HUD 16:9 静态框架、`BattleSnapshotAdapter`（含脱敏与聚合）与 `UIStateStore`。
2. **阶段 B（路线 1 渲染闭环）**：落地 `OrthoLayoutMapper`、静态等高线地形、纯白几何图集 `Sprite.Type.FILLED` 节点、分段战壕、脉冲/炮击四阶段、浮动数字池与三标签战况栏。
3. **阶段 C（命令交互与结算）**：接入 `BattleCommandGateway`（军官技能卡含选目标与实资源预览、手动/自动、撤退预检弹窗、战果结算报告）及性能/幂等回归测试。
4. **阶段 D（路线 2 升级 · 资源就绪后）**：按策划文档第 11 节落盘 `textures/battle-ui/` 图片资产，实现 `route2-hybrid/` 下 4 个渲染类并开启路线切换开关。
