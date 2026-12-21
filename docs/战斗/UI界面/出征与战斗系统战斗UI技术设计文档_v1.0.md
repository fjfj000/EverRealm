# 出征与战斗系统战斗 UI 技术设计文档 v1.0

-   更新日期：2026-12-21
-   对应策划：出征与战斗系统战斗 UI 策划设计文档 v1.0
-   规则基线：出征与战斗系统策划设计文档 v2.2
-   引擎：Cocos Creator 3.8.5 / TypeScript
-   渲染：2D UI + Graphics + 可选自定义材质/Shader

## 1. 技术边界

UI 订阅 Battle Runtime
的只读快照和确定性事件，不重新计算仇恨、目标分配、命中、克制、伤亡、资源消耗或战斗结果。UI
动画不得阻塞 Runtime，也不得改变随机数调用顺序。所有士兵按 Cohort
聚合显示，不逐个创建节点。

## 2. 模块结构

``` text
BattleScene
└── BattleUIRoot
    ├── TopStatusBar
    ├── LeftCommandPanel
    │   ├── FriendlyForceSummary
    │   ├── FriendlyUnitList
    │   └── OfficerSkillDeck
    ├── TacticalMapView
    │   ├── TerrainLayer
    │   ├── GridLayer
    │   ├── FrontlineLayer
    │   ├── CohortLayer
    │   ├── FortificationLayer
    │   ├── ProjectileLayer
    │   ├── ImpactLayer
    │   └── FloatingNumberLayer
    ├── RightIntelPanel
    ├── BottomBattleFeed
    ├── BattleResultPanel
    └── OverlayLayer
```

建议目录：

``` text
assets/scripts/battle-ui/
  core/ BattleUIController.ts, BattleEventAdapter.ts,
        BattleSnapshotAdapter.ts, PresentationEventQueue.ts,
        AnimationScheduler.ts, UIStateStore.ts
  tactical-map/ TacticalMapView.ts, TacticalLayoutMapper.ts,
        TerrainRenderer.ts, GridRenderer.ts, CohortRenderer.ts,
        ProjectileRenderer.ts, FortificationRenderer.ts
  panels/ TopStatusBar.ts, FriendlyForcePanel.ts,
          EnemyIntelPanel.ts, OfficerSkillDeck.ts,
          BattleFeedPanel.ts, BattleResultPanel.ts
  data/ BattleUIModels.ts, BattleUIConfig.ts
```

## 3. 数据流

``` text
Battle Runtime
  ├── BattleSnapshot
  └── BattleEvent
       |
       v
BattleEventAdapter -> PresentationEventQueue -> AnimationScheduler
       |                                      ├-> ProjectileRenderer
       |                                      ├-> ImpactRenderer
       |                                      └-> FloatingNumberRenderer
       v
UIStateStore <- BattleSnapshotAdapter
       ├-> TopStatusBar
       ├-> FriendlyForcePanel
       ├-> EnemyIntelPanel
       ├-> TacticalMapView
       └-> BattleResultPanel
```

Snapshot 用于首屏、恢复和完整状态校准；Event
用于过程反馈和增量更新。事件先更新展示状态，再进入表现队列。队列拥堵时允许合并普通数字反馈，但最终状态必须与最新快照一致。

## 4. 建议数据模型

字段需与现有 Runtime DTO 对齐，以下为 UI 侧建议模型：

``` ts
type BattleSide = 'attacker' | 'defender';
type BattleMode = 'auto' | 'manual';
type BattlePhase = 'preparing' | 'running' | 'retreating' | 'finished';

interface BattleUISnapshot {
  battleId: string;
  rulesVersion: string;
  revision: number;
  phase: BattlePhase;
  mode: BattleMode;
  battleTick: number;
  round: number;
  terrainType: string;
  weatherType?: string;
  attacker: BattleSideSnapshot;
  defender: BattleSideSnapshot;
  officerCards: OfficerCardSnapshot[];
}

interface BattleSideSnapshot {
  side: BattleSide;
  isPlayerSide: boolean;
  totalHealthy: number;
  totalInjured: number;
  permanentDeaths: number;
  frontlineCount: number;
  rearCount: number;
  capacityUsed: number;
  capacityMax: number;
  units: UnitGroupSnapshot[];
  resources: Record<string, number>;
  intelLevel?: 'unknown' | 'estimated' | 'confirmed';
}

interface UnitGroupSnapshot {
  unitTypeId: string;
  rankTier?: number;
  position: 'frontline' | 'rear';
  injuryState: 'healthy' | 'light' | 'severe' | 'unconscious';
  count: number;
  currentHpRatio: number;
  attackReady: boolean;
  estimated?: boolean;
  displayAnchor: { x: number; y: number };
}

interface OfficerCardSnapshot {
  officerId: string;
  skillId: string;
  skillName: string;
  isPassive: boolean;
  cooldownRemainingTicks: number;
  canCast: boolean;
  disabledReason?: string;
}

interface BaseBattleUIEvent {
  eventId: string;
  battleId: string;
  tick: number;
  sequence: number;
}

interface CohortCasualtyEvent extends BaseBattleUIEvent {
  type: 'COHORT_CASUALTY';
  side: BattleSide;
  unitTypeId: string;
  rankTier?: number;
  permanentDeaths: number;
  lightInjured: number;
  severeInjured: number;
  unconscious: number;
  remainingCount: number;
}
```

事件至少需要
`eventId`、`battleId`、`tick`、`sequence`，以支持排序和去重。UI
不应直接读取完整内部 BattleState，尤其不得暴露未侦查敌情。

## 5. 坐标映射与编组布局

战场使用归一化坐标 `[0,1]`。X 为进攻至防守方向，Y 为横向展开。映射到
TacticalMapView：

``` ts
interface Vec2N { x: number; y: number; }

function mapToUI(p: Vec2N, width: number, height: number) {
  return {
    x: (p.x - 0.5) * width,
    y: (p.y - 0.5) * height,
  };
}
```

编组锚点由 TacticalLayoutMapper 根据阵营、前后线、兵种、人数权重和稳定
hash
生成。禁止使用每次刷新都变化的随机位置。节点半径建议按平方根增长并封顶：

``` ts
radius = clamp(minRadius + scale * Math.sqrt(count), minRadius, maxRadius);
```

节点面积只表示相对规模，人数必须用 Label 精确显示。布局仅在 Cohort
变化、位置变化、地形变化或视口变化时重算，不要每帧全量布局。

## 6. Cocos Creator 3.8.5 实现选型

  表现                       推荐实现
  -------------------------- -------------------------------
  面板、按钮、文字           UITransform、Sprite、Label
  网格、等高线、阵线、战壕   Graphics
  编组节点和兵种符号         Graphics 或少量预制体
  HP 环、CD 环               Graphics 弧线/扇形
  弹道和轨迹                 Graphics 折线 + Tween
  冲击波                     Graphics 圆环 + Tween
  尘雾/火花                  ParticleSystem2D 或轻量节点池
  地形噪声、扫描线           可选自定义材质/Shader

首版优先 Graphics，不要所有元素都做
Shader。静态地形只在初始化或尺寸变化时重绘；动态节点按事件更新。为渲染层建立少量
Graphics 组件，避免每个几何元素单独创建节点。

## 7. 伤亡数字滚动

数字来源必须是 Runtime
伤亡事件，不能从帧间人数差推断阵亡原因。兵种行人数从旧值平滑过渡到新值；累计阵亡按事件单调增加；浮动数字显示本次事件量。

``` ts
interface NumberTween {
  from: number;
  to: number;
  elapsed: number;
  duration: number;
}

function easeOutCubic(t: number): number {
  const inv = 1 - t;
  return 1 - inv * inv * inv;
}

function updateNumberTween(tween: NumberTween, dt: number): number {
  tween.elapsed = Math.min(tween.elapsed + dt, tween.duration);
  const t = tween.duration <= 0 ? 1 : tween.elapsed / tween.duration;
  return Math.round(tween.from + (tween.to - tween.from) * easeOutCubic(t));
}
```

浮动数字建议 0.45～0.8 秒上移 20～36 UI
像素后淡出。相同阵营、兵种、类别在 250～400ms
内可合并。关键事件不可合并丢失。数字动画是展示效果，最终值必须由快照校准。

## 8. 攻击和炮击表现

事件链建议：

``` text
ATTACK_STARTED
 -> PROJECTILE_CREATED
 -> HIT / MISS
 -> DAMAGE_APPLIED
 -> CASUALTY_UPDATED
```

炮击表现分为锁定、发射、飞行、落点、结算。锁定环约 250ms；发射闪光约
80ms；弧线飞行约 350～700ms；冲击环约 250～450ms；尘雾约
300～600ms。上述仅为表现时长，不等于 BattleTick。

若只收到最终命中/伤害事件，UI
应播放缩短版反馈。命中显示目标冲击环；落空显示偏移弹道且不显示伤害数字。表现事件缺失不得影响战斗状态。

## 9. 战壕、前后线与轮换

战壕按耐久比例更新线段亮度或可见段数。受损事件触发局部闪光，摧毁事件触发淡出。后方补位和通讯兵轮换事件驱动节点沿路径移动。若动画期间收到更新快照，应停止过期动画并按最新快照重建。

## 10. 命令网关

所有玩家命令通过统一 Gateway，禁止 UI 直接改 BattleState：

``` ts
interface BattleCommandGateway {
  setBattleMode(mode: 'auto' | 'manual'): Promise<CommandResult>;
  setBattleSpeed(speed: number): Promise<CommandResult>;
  pauseBattle(): Promise<CommandResult>;
  resumeBattle(): Promise<CommandResult>;
  castOfficerSkill(officerId: string, targetId?: string): Promise<CommandResult>;
  issueTacticalCommand(command: TacticalCommand): Promise<CommandResult>;
  retreat(): Promise<CommandResult>;
}

type CommandStatus =
  | 'submitted' | 'queued' | 'executing'
  | 'completed' | 'rejected' | 'cancelled';

interface CommandResult {
  commandId: string;
  status: CommandStatus;
  reasonCode?: string;
  message?: string;
}
```

按钮点击后不能假定成功，必须等待命令结果或状态事件。撤退预检只用于展示；最终撤退必须由
Runtime 再次校验。

## 11. 事件排序、去重和恢复

-   以 `eventId` 去重。
-   同一 battleId 按 `(tick, sequence)` 排序。
-   重复事件不得重复播放伤亡、扣费和技能反馈。
-   过期事件可进入日志，但不补播长动画。
-   恢复时先获取 Snapshot，清空旧表现队列，重建地图和面板，再从 snapshot
    revision 之后订阅新事件。
-   不补播恢复前全部历史动画；历史只显示在日志。

## 12. 性能预算与降级

首版目标值需在目标设备实测： - 常驻 UI 节点约 250～400 以内。 -
每方可见编组节点建议不超过 40～60。 - 同屏浮动数字不超过 12。 -
同屏弹道/冲击特效不超过 20。 - 内存保留最近 100
条事件日志，其余按需分页。

状态更新采用事件驱动，不做全量每帧轮询。静态地形只重绘一次；编组节点必要时按
5～10Hz 插值。低性能模式关闭粒子和噪声
Shader，炮击弧线简化为直线脉冲，爆炸保留冲击环；兵力、伤亡、命令状态和日志不能关闭。

## 13. 测试验收

功能测试： 1. 双方兵力、前后线和容量与快照一致。 2.
兵种、军阶、伤情详情正确。 3. 炮击阶段和伤害反馈顺序正确。 4.
落空不显示伤害数字。 5. 战壕耐久、摧毁和日志一致。 6.
伤员轮换与补位最终状态一致。 7. 未侦查敌情不泄露。 8. 技能
CD、资源不足提示正确。 9. 撤退预检和最终结果正确。 10.
战果报告与最终结算一致。

稳定性与性能测试： - 同一事件重复投递 10 次只播放一次关键反馈。 -
乱序事件最终与快照一致。 - 动画期间收到快照可正确重建。 -
高频伤亡不会无限创建 Label/节点。 - 自动/手动、暂停和倍速不重置
Runtime。 - 场景退出清理 Tween、事件订阅和临时节点。 - UI 不改变 Runtime
随机数调用顺序。 - 最大
Cohort、连续炮击和伤亡事件压测无持续卡顿或节点泄漏。

## 14. 实施顺序

A. 静态框架；B. Snapshot/Event 接入；C. 程序化地形、阵线、兵种符号；D.
伤亡数字、攻击脉冲和炮击；E. 命令交互；F. 战果报告；G.
性能优化和低性能模式。

建议先完成 A～C 的可运行原型，再投入 Shader
和复杂特效。首版重点是战场信息与真实战斗事件准确对应，而不是画面复杂度。
