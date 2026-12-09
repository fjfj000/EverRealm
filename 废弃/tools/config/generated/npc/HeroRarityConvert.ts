/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/英雄_规范.xlsx / HeroRarityConvert
 */

/** HeroRarityConvert（来自 sheet HeroRarityConvert，3 行） */
export interface HeroRarityConvert {
  /** 出生来源 */
  source: string;
  /** R5未满时 */
  r5_free: string;
  /** R5已满时 */
  r5_full: string;
}
export type HeroRarityConvertConfig = HeroRarityConvert[];
