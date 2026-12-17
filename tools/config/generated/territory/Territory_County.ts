/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/领地/产出/Territory_规范.xlsx / Territory_County
 */

/** Territory_County（来自 sheet Territory_County，26 行） */
export interface Territory_County {
  /** 二级县编号 */
  id: string;
  /** 所属一级府 */
  prefecture_id: string;
  /** 二级县名称 */
  name: string;
  /** 现实原型 */
  prototype: string;
  /** 代表地形 */
  default_terrain: string;
  /** 自主称号 */
  promotion_title: string;
}
export type Territory_CountyConfig = Territory_County[];
