/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/势力/产出/Faction_规范.xlsx / Faction_ExpeditionGrade
 */

/** Faction_ExpeditionGrade（来自 sheet Faction_ExpeditionGrade，5 行） */
export interface Faction_ExpeditionGrade {
  /** 评定编号 */
  id: string;
  /** 评定等级 */
  code: string;
  /** 评定名称 */
  name: string;
  /** 最低总分线 */
  min_score: number;
  /** 最低敌我战力比 */
  min_power_ratio: number;
  /** 最大加权战损率 */
  max_loss_ratio: number;
  /** 最低敌军战力门槛 */
  min_enemy_power: number;
  /** 基础声望点数 */
  prestige_reward: number;
  /** 评定说明 */
  description: string;
}
export type Faction_ExpeditionGradeConfig = Faction_ExpeditionGrade[];
