/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/英雄_规范.xlsx / HeroSimulation
 */

/** HeroSimulation（来自 sheet HeroSimulation，5 行） */
export interface HeroSimulation {
  /** 周期年 */
  period_years: number;
  /** 概率 */
  chance: number;
  /** R5轮回 */
  r5_births: number;
  /** 转R1R4 */
  converted: number;
  /** 间隔小时 */
  interval_hours: number;
  /** 在世 */
  alive: number;
  /** R5在世 */
  r5_alive: number;
}
export type HeroSimulationConfig = HeroSimulation[];
