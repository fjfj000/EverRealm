/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Noble.xlsx / 征服
 */

/** Conquest（来自 sheet 征服，5 行） */
export interface Conquest {
  /** 层级 */
  tier: string;
  /** 概率 */
  chance: string;
  /** 条件 */
  condition: string;
  /** 说明 */
  comment: string;
  /** 项 */
  label: string;
  /** 规则 */
  rule: string;
}
export type ConquestConfig = Conquest[];
