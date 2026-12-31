/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/世界/产出/WorldMap_规范.xlsx / WorldMap_IntelTier
 */

/** WorldMap_IntelTier（来自 sheet WorldMap_IntelTier，4 行） */
export interface WorldMap_IntelTier {
  /** 情报档位编号 */
  id: string;
  /** 情报等级 */
  tier_order: number;
  /** 情报枚举键 */
  code: string;
  /** 情报档位名称 */
  name: string;
  /** 最低侦查比 */
  min_scout_ratio: number;
  /** 兵力估算误差 */
  troop_error_pct: number;
  /** 抵达时间误差(日) */
  eta_error_days: number;
  /** 是否揭示方向 */
  can_reveal_direction: boolean;
  /** 是否揭示在途路线 */
  can_reveal_route: boolean;
  /** 是否揭示兵种构成 */
  can_reveal_unit_types: boolean;
  /** 是否揭示军阶与军官 */
  can_reveal_ranks_officers: boolean;
  /** 是否揭示物资运输 */
  can_reveal_convoys: boolean;
  /** 脱敏与披露规则 */
  description: string;
}
export type WorldMap_IntelTierConfig = WorldMap_IntelTier[];
