/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Skill.xlsx / Skill
 */

/** Skill（来自 sheet Skill，80 行） */
export interface Skill {
  /** 编号 */
  id: string;
  /** 旧编号 */
  legacy_id: string;
  /** 名称 */
  name: string;
  /** 池 */
  pool: string;
  /** 状态 */
  status: string;
  /** 分类 */
  category: string;
  /** 主方向 */
  direction: string;
  /** 秘籍类别 */
  manual_category: string;
  /** 加成阶段 */
  bonus_mode: string;
  /** 占槽 */
  slot_cost: number;
  /** 练法消耗 */
  cost: string;
  /** 练法限制 */
  practice_limit: string;
  /** 来源 */
  source: string;
  /** 说明 */
  comment: string;
}
export type SkillConfig = Skill[];
