/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/领地/产出/Territory_Status_规范.xlsx / Season_Weather
 */

/** Season_Weather（来自 sheet Season_Weather，12 行） */
export interface Season_Weather {
  /** 组合编号 */
  id: string;
  /** 季节 */
  season: string;
  /** 天气 */
  weather: string;
  /** 季节持续游戏日 */
  duration_game_days: number;
  /** 水稻田产率倍率 */
  paddy_mult: number;
  /** 药圃产率倍率 */
  herb_mult: number;
  /** 渔船产率倍率 */
  boat_mult: number;
  /** 水力发电倍率 */
  hydro_power_mult: number;
  /** 风力发电倍率 */
  wind_power_mult: number;
  /** 每人每游戏日产寒值 */
  cold_per_person_per_day: number;
  /** 效果说明 */
  description: string;
}
export type Season_WeatherConfig = Season_Weather[];
