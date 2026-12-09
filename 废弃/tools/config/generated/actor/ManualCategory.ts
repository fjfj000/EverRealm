/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Skill.xlsx / ManualCategory
 */

/** ManualCategory（来自 sheet ManualCategory，9 行） */
export interface ManualCategory {
  /** 类别 */
  id: string;
  /** 获取 */
  acquisition: string;
  /** 加成阶段 */
  bonus_stage: string;
  /** 学识门槛 */
  knowledge_threshold: number;
  /** 说明 */
  comment: string;
}
export type ManualCategoryConfig = ManualCategory[];
