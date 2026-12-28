/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/势力/产出/Faction_规范.xlsx / Faction_StatusParam
 */

/** Faction_StatusParam（来自 sheet Faction_StatusParam，29 行） */
export interface Faction_StatusParam {
  /** 参数编号 */
  id: string;
  /** 所属分组 */
  group: string;
  /** 参数数值 */
  value: number;
  /** 计量单位 */
  unit: string;
  /** 口径状态 */
  status: string;
  /** 参数说明 */
  description: string;
}
export type Faction_StatusParamConfig = Faction_StatusParam[];
