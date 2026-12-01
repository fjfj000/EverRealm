/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Building.xlsx / 阶级
 */

/** BuildingTier（来自 sheet 阶级，9 行） */
export interface BuildingTier {
  /** id */
  id: string;
  /** name */
  name: string;
  /** 占槽 */
  slot_cost: number;
  /** 民造 */
  is_civilian: boolean;
  /** 木石 */
  materials: number;
  /** 工期 */
  build_days: number;
  /** 说明 */
  comment: string;
  /** 造价基数 */
  cost_base: number;
  /** 维护基数 */
  upkeep_base: number;
  /** 造价 */
  cost: number;
  /** 维护 */
  upkeep: number;
}
export type BuildingTierConfig = BuildingTier[];
