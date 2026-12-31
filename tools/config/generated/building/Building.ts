/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/建筑/产出/Building_规范.xlsx / Building
 */

/** Building（来自 sheet Building，125 行） */
export interface Building {
  /** 建筑编号 */
  id: string;
  /** 名称 */
  name: string;
  /** 分类 */
  category: string;
  /** 主要阶段 */
  stage: string;
  /** 递增档位 */
  growth_tier: string;
  /** 总人力规模 */
  population_cost: number;
  /** 居民净需求 */
  resident_cost: number;
  /** 电力消耗W */
  power_cost: number;
  /** 每秒污染物 */
  pollution_per_sec: number;
  /** 坍塌宽限游戏日 */
  grace_days: number;
  /** 单领地上限 */
  max_per_territory: number;
  /** 是否可开关 */
  is_toggleable: boolean;
  /** 是否防建 */
  is_defense: boolean;
  /** 默认维持类型 */
  upkeep_kind: string;
  /** 拆除返还比例 */
  demolish_refund_ratio: number;
  /** 特殊规则说明 */
  special_effect: string | null;
  /** 描述 */
  description: string;
}
export type BuildingConfig = Building[];
