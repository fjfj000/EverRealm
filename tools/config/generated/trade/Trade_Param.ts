/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/贸易/产出/Trade_规范.xlsx / Trade_Param
 */

/** Trade_Param（来自 sheet Trade_Param，22 行） */
export interface Trade_Param {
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
export type Trade_ParamConfig = Trade_Param[];
