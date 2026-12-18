/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/领地/产出/Territory_Status_规范.xlsx / Territory_StatusParam
 */

/** Territory_StatusParam（来自 sheet Territory_StatusParam，40 行） */
export interface Territory_StatusParam {
  /** 参数编号 */
  id: string;
  /** 所属指标组 */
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
export type Territory_StatusParamConfig = Territory_StatusParam[];
