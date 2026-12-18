/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/势力/产出/Faction_规范.xlsx / Faction_PrestigeAction
 */

/** Faction_PrestigeAction（来自 sheet Faction_PrestigeAction，8 行） */
export interface Faction_PrestigeAction {
  /** 动作编号 */
  id: string;
  /** 动作枚举键 */
  code: string;
  /** 动作名称 */
  name: string;
  /** 收支方向 */
  direction: string;
  /** 绑定战略资源 */
  resource_id: string;
  /** 参考基础值 */
  base_amount: number;
  /** 功能状态 */
  status: string;
  /** 规则说明 */
  description: string;
}
export type Faction_PrestigeActionConfig = Faction_PrestigeAction[];
