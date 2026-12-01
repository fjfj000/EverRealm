/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Noble.xlsx / 职位层级
 */

/** RankTier（来自 sheet 职位层级，5 行） */
export interface RankTier {
  /** 层级 */
  tier: string;
  /** 职位 */
  position_total: string;
  /** 每国数量 */
  per_country: string;
  /** 全国数量 */
  total: number;
  /** 贵族层 */
  noble_rank: string;
  /** 可继承 */
  is_inheritable: string;
  /** 可征服 */
  conquest_chance: string;
  /** 说明 */
  comment: string;
}
export type RankTierConfig = RankTier[];
