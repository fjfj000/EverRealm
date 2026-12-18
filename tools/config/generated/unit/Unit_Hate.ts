/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/兵种/产出/Unit_规范.xlsx / Unit_Hate
 */

/** Unit_Hate（来自 sheet Unit_Hate，72 行） */
export interface Unit_Hate {
  /** 条目编号 */
  id: string;
  /** 攻击兵种 */
  attacker_id: string;
  /** 目标兵种组 */
  target_group: string;
  /** 仇恨偏好权重 */
  hate_weight: number;
}
export type Unit_HateConfig = Unit_Hate[];
