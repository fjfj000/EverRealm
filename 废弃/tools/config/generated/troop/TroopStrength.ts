/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Troop.xlsx / 兵种强度
 */

/** TroopStrength（来自 sheet 兵种强度，10 行） */
export interface TroopStrength {
  /** 国家 */
  country: string;
  /** B1 平民 */
  b1: number;
  /** B2 地民 */
  b2: number;
  /** B3 轻步 */
  b3: number;
  /** B4 重步 */
  b4: number;
  /** B5 枪兵 */
  b5: number;
  /** B6 轻骑 */
  b6: number;
  /** B7 重骑 */
  b7: number;
  /** B8 特殊骑 */
  b8: number;
  /** B9 步弓 */
  b9: number;
  /** B10 骑射 */
  b10: number;
  /** B11 步投 */
  b11: number;
  /** B12 骑投 */
  b12: number;
  /** 合计 */
  total: number;
}
export type TroopStrengthConfig = TroopStrength[];
