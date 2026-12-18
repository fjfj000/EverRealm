/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/兵种/产出/Unit_规范.xlsx / Officer_Skill
 */

/** Officer_Skill（来自 sheet Officer_Skill，15 行） */
export interface Officer_Skill {
  /** 技能编号 */
  id: string;
  /** 军官专精流派 */
  skill_tree: string;
  /** 技能名称 */
  name: string;
  /** 技能类型 */
  skill_type: string;
  /** 最低编制档位 */
  min_quota_tier: string;
  /** 冷却时间(BattleTick) */
  cooldown_ticks: number;
  /** 持续时间(BattleTick) */
  duration_ticks: number;
  /** 效果键 */
  effect_key: string;
  /** 效果参数 */
  effect_value: number;
  /** 是否消耗真实战备资源 */
  consumes_real_resource: boolean;
  /** 自动战斗AI触发条件 */
  ai_trigger: string;
  /** 技能说明 */
  description: string;
}
export type Officer_SkillConfig = Officer_Skill[];
