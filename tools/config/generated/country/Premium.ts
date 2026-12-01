/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Building.xlsx / 溢价
 */

/** Premium（来自 sheet 溢价，5 行） */
export interface Premium {
  /** 座次 */
  id: string;
  /** 倍数 */
  multiplier: string;
  /** 工期倍数 */
  build_factor: string;
  /** 说明 */
  comment: string;
}
export type PremiumConfig = Premium[];
