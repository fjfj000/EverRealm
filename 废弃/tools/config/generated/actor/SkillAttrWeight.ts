/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Skill.xlsx / SkillAttrWeight
 */

/** SkillAttrWeight（来自 sheet SkillAttrWeight，1 行） */
export interface SkillAttrWeight {
  /** 属性 */
  attr: string;
  /** 来源 */
  source: string;
  /** 每点产出 */
  per_point: string;
  /** 权重 */
  weight: number;
  /** 状态 */
  kind: string;
  /** 说明 */
  comment: string;
}
export type SkillAttrWeightConfig = SkillAttrWeight[];
