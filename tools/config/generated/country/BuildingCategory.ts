/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Building.xlsx / 分类
 */

/** BuildingCategory（来自 sheet 分类，8 行） */
export interface BuildingCategory {
  /** id */
  id: string;
  /** name */
  name: string;
  /** 管 */
  scope: string;
  /** 指标 */
  metric: string;
  /** 部 */
  ministry: string;
  /** 边界 */
  boundary: string;
}
export type BuildingCategoryConfig = BuildingCategory[];
