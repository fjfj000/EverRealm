/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/领地/产出/Territory_Status_规范.xlsx / Medical_BuildingRate
 */

/** Medical_BuildingRate（来自 sheet Medical_BuildingRate，4 行） */
export interface Medical_BuildingRate {
  /** 档位编号 */
  id: string;
  /** 医疗等级 */
  tier: number;
  /** 对应建筑编号 */
  building_id: string;
  /** 对应建筑名称 */
  building_name: string;
  /** 每秒治疗生病值 */
  treat_per_real_sec: number;
  /** 每游戏日治疗生病值 */
  treat_per_game_day: number;
  /** 一级诊所等效倍数 */
  tier1_equivalent: number;
  /** 口径状态 */
  status: string;
  /** 规则说明 */
  description: string;
}
export type Medical_BuildingRateConfig = Medical_BuildingRate[];
