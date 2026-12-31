/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/职业/产出/Profession_规范.xlsx / Profession_Upkeep
 */

/** Profession_Upkeep（来自 sheet Profession_Upkeep，39 行） */
export interface Profession_Upkeep {
  /** 记录编号 */
  id: string;
  /** 职业编号 */
  profession_id: string;
  /** 维持资源 */
  resource_id: string;
  /** 每日消耗量 */
  daily_amount: number;
  /** 说明 */
  note: string;
}
export type Profession_UpkeepConfig = Profession_Upkeep[];
