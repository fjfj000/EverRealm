/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Skill.xlsx / BonusStage
 */

/** BonusStage（来自 sheet BonusStage，5 行） */
export interface BonusStage {
  /** 编号 */
  id: string;
  /** 时期 */
  period: string;
  /** 加成方式 */
  value_setting: string;
  /** 用于 */
  used_in: string;
  /** 说明 */
  comment: string;
}
export type BonusStageConfig = BonusStage[];
