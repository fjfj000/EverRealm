/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Troop.xlsx / 兵种清单
 */

/** TroopRoster（来自 sheet 兵种清单，44 行） */
export interface TroopRoster {
  /** 编号 */
  id: string;
  /** 名称 */
  name: string;
  /** 归属 */
  owner: string;
  /** 阶 */
  tier: string;
  /** 原型 */
  prototype: string;
  /** 继承基础 */
  base_ref: string;
}
export type TroopRosterConfig = TroopRoster[];
