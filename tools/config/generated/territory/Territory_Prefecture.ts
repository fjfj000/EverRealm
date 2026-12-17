/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/领地/产出/Territory_规范.xlsx / Territory_Prefecture
 */

/** Territory_Prefecture（来自 sheet Territory_Prefecture，5 行） */
export interface Territory_Prefecture {
  /** 一级府编号 */
  id: string;
  /** 一级府名称 */
  name: string;
  /** 现实原型 */
  prototype: string;
  /** 设计定位 */
  archetype: string;
  /** 下属县数 */
  county_count: number;
  /** 晋升称号 */
  promotion_title: string;
  /** 晋升说明 */
  promotion_desc: string;
}
export type Territory_PrefectureConfig = Territory_Prefecture[];
