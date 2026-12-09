/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Skill.xlsx / BonusDegree
 */

/** BonusDegree（来自 sheet BonusDegree，7 行） */
export interface BonusDegree {
  /** 程度 */
  id: string;
  /** 排序 */
  sort_order: number;
  /** 固定值 */
  fixed_candidate: number;
  /** 百分比 */
  percent_candidate: string;
  /** 说明 */
  comment: string;
}
export type BonusDegreeConfig = BonusDegree[];
