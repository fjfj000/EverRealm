/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Skill.xlsx / SkillPool
 */

/** SkillPool（来自 sheet SkillPool，7 行） */
export interface SkillPool {
  /** 池 */
  id: string;
  /** 名称 */
  name: string;
  /** 门槛 */
  gate: string;
  /** 归属 */
  owner: string;
  /** 总槽 */
  slot_total: number;
  /** 说明 */
  comment: string;
}
export type SkillPoolConfig = SkillPool[];
