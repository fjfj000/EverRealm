/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/领地/产出/Territory_规范.xlsx / Territory
 */

/** Territory（来自 sheet Territory，130 行） */
export interface Territory {
  /** 三级领地编号 */
  id: string;
  /** 所属一级府 */
  prefecture_id: string;
  /** 所属二级县 */
  county_id: string;
  /** 三级领地名 */
  name: string;
  /** 初始势力编号 */
  default_faction_id: string;
  /** 默认势力名称 */
  default_faction_name: string;
  /** 允许玩家自定义名 */
  allow_player_rename: boolean;
  /** 本体地形 */
  terrain: string;
  /** 初始普通军事点数 */
  init_normal_points: number;
}
export type TerritoryConfig = Territory[];
