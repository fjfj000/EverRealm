/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/职业/产出/Profession_规范.xlsx / Profession_TrainingCost
 */

/** Profession_TrainingCost（来自 sheet Profession_TrainingCost，31 行） */
export interface Profession_TrainingCost {
  /** 记录编号 */
  id: string;
  /** 职业编号 */
  profession_id: string;
  /** 培养资源 */
  resource_id: string;
  /** 单人总消耗 */
  total_amount: number;
  /** 说明 */
  note: string;
}
export type Profession_TrainingCostConfig = Profession_TrainingCost[];
