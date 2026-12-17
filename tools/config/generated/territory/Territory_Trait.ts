/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/领地/产出/Territory_规范.xlsx / Territory_Trait
 */

/** Territory_Trait（来自 sheet Territory_Trait，71 行） */
export interface Territory_Trait {
  /** 特色编号 */
  id: string;
  /** 生效层级 */
  owner_level: string;
  /** 归属层级编号 */
  owner_id: string;
  /** 特色名称 */
  name: string;
  /** 效果类型 */
  effect_type: string;
  /** 作用范围 */
  target_scope: string;
  /** 目标标识列表 */
  target_ids: string[];
  /** 数值幅度 */
  value: number;
  /** 平衡预算分 */
  budget_score: number;
  /** 效果说明 */
  description: string;
}
export type Territory_TraitConfig = Territory_Trait[];
