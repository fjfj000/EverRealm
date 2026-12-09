/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Skill.xlsx / SkillSlot
 */

/** SkillSlot（来自 sheet SkillSlot，4 行） */
export interface SkillSlot {
  /** 池 */
  pool_id: string;
  /** 分类 */
  category: string;
  /** 上限 */
  cap: number;
  /** 说明 */
  comment: string;
}
export type SkillSlotConfig = SkillSlot[];
