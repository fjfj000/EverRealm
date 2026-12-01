/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Building.xlsx / 国家差异
 */

/** BlocModifier（来自 sheet 国家差异，12 行） */
export interface BlocModifier {
  /** 方位 */
  bloc: string;
  /** 国家 */
  country: string;
  /** 建筑 */
  buildings: string;
  /** 修正 */
  modifier: string;
  /** 说明 */
  comment: string;
}
export type BlocModifierConfig = BlocModifier[];
