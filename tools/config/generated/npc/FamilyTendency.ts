/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/NobleValues.xlsx / 家族倾向
 */

/** FamilyTendency（来自 sheet 家族倾向，25 行） */
export interface FamilyTendency {
  /** 倾向 */
  id: string;
  /** 说明 */
  comment: string;
  /** key */
  key: string;
  /** 权重 */
  weight: number;
}
export type FamilyTendencyConfig = FamilyTendency[];
