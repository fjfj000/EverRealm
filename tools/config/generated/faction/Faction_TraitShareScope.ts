/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/势力/产出/Faction_规范.xlsx / Faction_TraitShareScope
 */

/** Faction_TraitShareScope（来自 sheet Faction_TraitShareScope，2 行） */
export interface Faction_TraitShareScope {
  /** 作用域编号 */
  id: string;
  /** 作用域枚举 */
  code: string;
  /** 作用域名称 */
  name: string;
  /** 前置科技编号 */
  unlock_tech_id: string;
  /** 生效规则 */
  description: string;
}
export type Faction_TraitShareScopeConfig = Faction_TraitShareScope[];
