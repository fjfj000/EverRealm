/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/英雄_规范.xlsx / HeroRarityWeight
 */

/** HeroRarityWeight（来自 sheet HeroRarityWeight，5 行） */
export interface HeroRarityWeight {
  /** 等级 */
  rarity: string;
  /** 权重 */
  weight: number;
  /** 占比 */
  share: string;
  /** 30人里 */
  in_cap30: string;
}
export type HeroRarityWeightConfig = HeroRarityWeight[];
