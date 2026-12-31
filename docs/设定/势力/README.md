# 势力模块（W3 · 独立模块）

本目录承载 `EverRealm` 新世界的**独立【势力（Faction）】领域与【势力状态】体系**，与 `docs/设定/领地/` 共同组成清晰的**双层状态架构**（领地状态 9 项本地结算 + 势力状态宏观治理）。

---

## 一、【势力】与【领地】的双层职责边界（项目统一口径）

| 维度 | 【领地（Territory）】`docs/设定/领地/` | 【势力（Faction）】本目录 |
| --- | --- | --- |
| **定位与规模** | 地图上固定不动的 **130 个三级基层领地**（5 府 / 26 县），含 1 个领地本体 + `0~N` 个普通军事点 | 控制 `1 ~ 130` 个三级领地的政权主体（开局 130 个初始 `XX氏`，玩家可改名；失尽领地则消亡） |
| **独立资产与状态** | **物理盘子 + 9 项本地状态**：建筑与停机坍塌、本地人口与职业、驻军、实时电力、独立库存（同势力跨城有耗运输，见 `BL-02B`）、**繁荣/幸福/健康/士气/拥堵/寒冷/污染/工作效率/患病率**（严格本地结算，**彻底杜绝跨领地建医院/温泉套利**） | **政治与全局治理**：**势力声望（`prestige`）**、**全局科技**、**全势力文化**、县主/府主晋升称号、外交（劝降/霸权/预留朝贡）、吞并战损与领地特色作用域、**只读宏观国力聚合视图** |
| **领地特色规则** | 默认**仅在该三级领地本地生效** | 解锁指定势力科技后，支持升级为**同二级县内三级领地特色互通共享**（按特色 ID 去重） |
| **吞并策略性** | 强攻吞并存在较大战损（无法 100% 拿走原资源与完好建筑），本地病/寒/污存量保留于该领地 | 需权衡输血重建成本 vs 消耗声望走低战损和平劝降；宏观聚合视图绝不反向中和单领地状态 |

---

## 二、目录与路径规划

### 1. 设定文档与配置源目录（本目录）

| 文件 / 目录 | 内容 | 状态 |
| --- | --- | --- |
| [势力模块与势力状态策划设计文档_v1.0.md](势力模块与势力状态策划设计文档_v1.0.md) | 势力生命周期、双层状态隔离红线、声望体系（含朝贡预留）、吞并战损与县域特色互通 | **现行基线** |
| [势力模块与势力状态技术设计文档_v1.0.md](势力模块与势力状态技术设计文档_v1.0.md) | `assets/src/faction/` 分层设计、幂等声望账本、吞并战损编排、特色作用域解析与 `GameSaveV1` 适配 | **现行基线** |
| `输入/faction_status.json` | 势力级参数（29 项，含珍稀小整数声望与出征评定参数）、声望动作（8 项，含 `TRIBUTE`）、特色作用域（2 项）与出征 5 档评定表（5 项）单一事实源 | 现行 |
| `工具/check_faction_module.py` | 跨表外键、双层参数零重叠、战损梯度、声望枚举完整性与出征评定防刷仿真自检脚本 | 现行 |
| `工具/generate_faction_xlsx.py` | 生成 4 张规范五行表头关系表 | 现行 |
| `产出/Faction_规范.xlsx` | 导表工具采纳源表（登记于 `tools/config/config/adopt.json`） | 已接入导表 |

### 2. 导表产物与客户端源码规划路径

- **运行时配置与类型产物**（由 `tools/config/` 自动生成，禁止手改）：
  - 运行时 JSON + Cocos `.meta`：`assets/resources/config/faction/`
  - TypeScript 类型：`tools/config/generated/faction/`
  - CSV 镜像：`config/mirror/faction/`
- **客户端单体引擎源码规划路径**（与 `assets/src/territory/`、`assets/src/world/` 并列解耦）：
  ```text
  assets/src/faction/
    domain/           # Faction 实体、声望规则、晋升判定、吞并战损纯函数、特色作用域解析
    application/      # 幂等声望账本、吞并编排服务、只读宏观聚合视图、里程碑监听器
    infrastructure/   # config-loader 表加载、GameSaveV1 存档 DTO 适配
  ```

---

## 三、校验、生成与导表命令

```bash
# 1. 势力模块跨表外键与双层边界自检
python3 docs/设定/势力/工具/check_faction_module.py

# 2. 生成规范 xlsx
python3 docs/设定/势力/工具/generate_faction_xlsx.py

# 3. 执行全项目导表
cd tools/config && node dist/src/cli.js export --all
```

---

## 四、程序读取契约

| 表名 | 运行时路径 | 说明 |
| --- | --- | --- |
| `Faction_StatusParam` | `config/faction/Faction_StatusParam` | 声望初值/下限、繁荣/县主/府主奖励、出征 5 档评定权重与防刷参数、事件红线、宗法正统联动、强攻 vs 劝降战损保留率（29 项） |
| `Faction_PrestigeAction` | `config/faction/Faction_PrestigeAction` | 8 项声望收支动作枚举（含 `BATTLE_VICTORY / PERSUASION / HEGEMONY / TRIBUTE` 预留） |
| `Faction_TraitShareScope` | `config/faction/Faction_TraitShareScope` | 领地特色作用域（`TERRITORY` 默认本地 / `COUNTY` 科技解锁同县互通） |
| `Faction_ExpeditionGrade` | `config/faction/Faction_ExpeditionGrade` | 出征胜利 5 档评定表（`C/B/A/S/SS` 最低总分、硬门槛与 `1~5` 基础声望） |
