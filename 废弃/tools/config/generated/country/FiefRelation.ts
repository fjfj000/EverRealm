/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 分封关系
 */

/** FiefRelation（来自 sheet 分封关系，6 行） */
export interface FiefRelation {
  /** 项 */
  label: string;
  /** 规则 */
  rule: string;
  /** 说明 */
  comment: string;
}
export type FiefRelationConfig = FiefRelation[];
