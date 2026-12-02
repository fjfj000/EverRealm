/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/英雄_规范.xlsx / HeroRefillCurve
 */

/** HeroRefillCurve（来自 sheet HeroRefillCurve，8 行） */
export interface HeroRefillCurve {
  /** 第i个 */
  index: number;
  /** 间隔年 */
  delay_years: number;
  /** 累计年 */
  cumulative_years: number;
  /** 说明 */
  note: string;
}
export type HeroRefillCurveConfig = HeroRefillCurve[];
