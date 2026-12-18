/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/兵种/产出/Unit_规范.xlsx / Unit_Rank
 */

/** Unit_Rank（来自 sheet Unit_Rank，4 行） */
export interface Unit_Rank {
  /** 军阶编号 */
  id: string;
  /** 军阶档位 */
  rank_tier: number;
  /** 军阶名称 */
  name: string;
  /** 原军衔映射 */
  legacy_mapping: string;
  /** 攻击倍率 */
  attack_mult: number;
  /** 血量上限倍率 */
  hp_mult: number;
  /** 生存率加成 */
  survival_bonus: number;
  /** 三段消耗倍率 */
  daily_upkeep_mult: number;
  /** 晋升所需实战经验 */
  exp_to_next: number;
  /** 前置科技 */
  unlock_tech_id: string | null;
  /** 说明 */
  description: string;
}
export type Unit_RankConfig = Unit_Rank[];
