/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/职业/产出/Profession_规范.xlsx / Profession
 */

/** Profession（来自 sheet Profession，15 行） */
export interface Profession {
  /** 职业编号 */
  id: string;
  /** 职业名称 */
  name: string;
  /** 职业分类 */
  category: string;
  /** 职业阶次 */
  tier: number;
  /** 日耗结算序 */
  settlement_rank: number;
  /** 前置职业 */
  prereq_profession_id: string | null;
  /** 解锁条件 */
  unlock_condition: string;
  /** 培养建筑 */
  train_building_id: string | null;
  /** 每日转化率% */
  daily_progress_pct: number;
  /** 单人培养游戏日 */
  train_game_days: number;
  /** 生效模式 */
  effect_mode: string;
  /** 产出资源 */
  effect_resource_id: string | null;
  /** 效果数值 */
  effect_value: number;
  /** 领地效果上限 */
  effect_cap: number;
  /** 向下兼容职业 */
  compatible_profession_id: string | null;
  /** 职业说明 */
  description: string;
}
export type ProfessionConfig = Profession[];
