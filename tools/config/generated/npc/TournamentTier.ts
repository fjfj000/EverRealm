/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/英雄_规范.xlsx / TournamentTier
 */

/** TournamentTier（来自 sheet TournamentTier，5 行） */
export interface TournamentTier {
  /** 级别 */
  level: string;
  /** 周期 */
  period: string;
  /** 主办 */
  host: string;
  /** 冠军声望 */
  rep_gain: number;
  /** 参赛下限 */
  entry: string;
  /** 轮次 */
  rounds: number;
}
export type TournamentTierConfig = TournamentTier[];
