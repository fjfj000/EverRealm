/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Noble.xlsx / 京县与郡县
 */

/** CapitalCounty（来自 sheet 京县与郡县，12 行） */
export interface CapitalCounty {
  /** 维度 */
  dimension: string;
  /** 京县 */
  capital: string;
  /** 郡县 */
  prefecture: string;
  /** 说明 */
  comment: string;
}
export type CapitalCountyConfig = CapitalCounty[];
