/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/兵种/产出/Unit_规范.xlsx / Unit_Training
 */

/** Unit_Training（来自 sheet Unit_Training，77 行） */
export interface Unit_Training {
  /** 消耗编号 */
  id: string;
  /** 所属兵种 */
  unit_id: string;
  /** 消耗作用域 */
  cost_scope: string;
  /** 资源编号 */
  resource_id: string;
  /** 资源数量 */
  amount: number;
}
export type Unit_TrainingConfig = Unit_Training[];
