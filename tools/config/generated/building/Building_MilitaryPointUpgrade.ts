/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/建筑/产出/Building_规范.xlsx / Building_MilitaryPointUpgrade
 */

/** Building_MilitaryPointUpgrade（来自 sheet Building_MilitaryPointUpgrade，10 行） */
export interface Building_MilitaryPointUpgrade {
  /** 等级编号 */
  id: string;
  /** 军事点等级 */
  level: number;
  /** 驻兵人数上限 */
  garrison_capacity: number;
  /** 升级消耗石头 */
  cost_stone: number;
  /** 升级消耗水泥 */
  cost_cement: number;
  /** 升级消耗钢 */
  cost_steel: number;
  /** 升级消耗黄金 */
  cost_gold: number;
  /** 等级说明 */
  description: string;
}
export type Building_MilitaryPointUpgradeConfig = Building_MilitaryPointUpgrade[];
