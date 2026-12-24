/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/建筑/产出/Building_规范.xlsx / Building_Cost
 */

/** Building_Cost（来自 sheet Building_Cost，351 行） */
export interface Building_Cost {
  /** 条目编号 */
  id: string;
  /** 所属建筑 */
  building_id: string;
  /** 消耗类型 */
  cost_kind: string;
  /** 目标标识 */
  target_id: string;
  /** 首座数量 */
  first_amount: number;
  /** 递增系数 */
  growth_rate: number;
}
export type Building_CostConfig = Building_Cost[];
