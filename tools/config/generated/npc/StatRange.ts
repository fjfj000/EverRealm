/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/NobleValues.xlsx / 五维区间
 */

/** StatRange（来自 sheet 五维区间，5 行） */
export interface StatRange {
  /** 职位 */
  position_total: string;
  /** 力量 */
  strength: number[];
  /** 敏捷 */
  agility: number[];
  /** 智力 */
  intelligence: number[];
  /** 情商 */
  charisma: number[];
  /** 幸运 */
  luck: number[];
  /** 说明 */
  comment: string;
}
export type StatRangeConfig = StatRange[];
