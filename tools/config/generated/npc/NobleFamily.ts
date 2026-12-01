/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/NPC名录_规范.xlsx / NobleFamily
 */

/** NobleFamily（来自 sheet NobleFamily，35 行） */
export interface NobleFamily {
  /** 国家 */
  country: string;
  /** 方位 */
  bloc: string;
  /** 家族 */
  name: string;
  /** 角色 */
  role: string;
  /** 阶层 */
  rank: string;
  /** 倾向 */
  tendency: string;
  /** 在任人数 */
  active_count: number;
  /** 候补人数 */
  reserve_count: number;
}
export type NobleFamilyConfig = NobleFamily[];
