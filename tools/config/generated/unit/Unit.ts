/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/兵种/产出/Unit_规范.xlsx / Unit
 */

/** Unit（来自 sheet Unit，14 行） */
export interface Unit {
  /** 兵种编号 */
  id: string;
  /** 兵种名称 */
  name: string;
  /** 兵种类别 */
  category: string;
  /** 培养建筑 */
  training_building_id: string;
  /** 前置转职兵种 */
  prerequisite_unit_id: string | null;
  /** 前置科技 */
  unlock_tech_id: string | null;
  /** 前置领地特色 */
  unlock_trait_id: string | null;
  /** 是否可升军阶 */
  can_rank_up: boolean;
  /** 最高军阶 */
  max_rank_tier: number;
  /** 基础攻击 */
  attack: number;
  /** 攻击轮次间隔 */
  attack_interval_rounds: number;
  /** 基础最大血量 */
  max_hp: number;
  /** 每轮弹药消耗 */
  ammo_per_round: number;
  /** 战场占用容量 */
  battlefield_capacity: number;
  /** 承伤倍率 */
  damage_taken_mult: number;
  /** 基准战力分 */
  power_score: number;
  /** 是否免疫士气 */
  is_morale_immune: boolean;
  /** 基础伤员生存率 */
  survival_rate: number;
  /** 消耗人口/乘员 */
  train_pop: number;
  /** 基础训练耗时(真实秒) */
  train_real_sec: number;
  /** 兵种定位说明 */
  description: string;
}
export type UnitConfig = Unit[];
