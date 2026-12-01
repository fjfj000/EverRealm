/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Building.xlsx / 级别
 */

/** BuildingLevel（来自 sheet 级别，7 行） */
export interface BuildingLevel {
  /** id */
  id: string;
  /** name */
  name: string;
  /** 官营槽 */
  official_slot: string;
  /** 民造容量 */
  civilian_slot: number;
  /** 官署 */
  office_slot: number;
  /** 中位 */
  median: number;
  /** 说明 */
  comment: string;
}
export type BuildingLevelConfig = BuildingLevel[];
