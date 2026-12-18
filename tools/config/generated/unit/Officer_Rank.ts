/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/兵种/产出/Unit_规范.xlsx / Officer_Rank
 */

/** Officer_Rank（来自 sheet Officer_Rank，10 行） */
export interface Officer_Rank {
  /** 军官档位编号 */
  id: string;
  /** 军官军衔等级 */
  level: number;
  /** 军衔名称 */
  name: string;
  /** 编制档位 */
  quota_tier: string;
  /** 单领地编制上限 */
  territory_quota_limit: number;
  /** 主动技能槽位 */
  active_skill_slots: number;
  /** 每日食物消耗 */
  daily_food: number;
  /** 每日薪俸黄金 */
  daily_gold: number;
  /** 被动士气加成 */
  morale_bonus: number;
  /** 被动命中加成 */
  hit_bonus: number;
  /** 被动后勤效率加成 */
  logistics_bonus: number;
  /** 常规战败阵亡率 */
  defeat_death_rate: number;
  /** 全歼阵亡率 */
  annihilation_death_rate: number;
  /** 晋升所需战功 */
  exp_to_next: number;
  /** 说明 */
  description: string;
}
export type Officer_RankConfig = Officer_Rank[];
