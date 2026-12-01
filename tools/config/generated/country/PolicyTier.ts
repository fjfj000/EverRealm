/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 国策档
 */

/** PolicyTier（来自 sheet 国策档，5 行） */
export interface PolicyTier {
  /** id */
  id: string;
  /** 名称 */
  name: string;
  /** 县留 */
  county_keep: number;
  /** 郡留 */
  prefecture_keep: number;
  /** 说明 */
  comment: string;
  /** 风险 */
  risk: string;
}
export type PolicyTierConfig = PolicyTier[];
