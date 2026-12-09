/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Skill.xlsx / SkillEffect
 */

/** SkillEffect（来自 sheet SkillEffect，102 行） */
export interface SkillEffect {
  /** 技能 */
  skill_id: string;
  /** 属性 */
  attr: string;
  /** 程度 */
  degree: string;
  /** 程度值 */
  degree_value: number;
  /** 权重 */
  weight: number;
  /** 实际加成 */
  actual_value: number;
}
export type SkillEffectConfig = SkillEffect[];
