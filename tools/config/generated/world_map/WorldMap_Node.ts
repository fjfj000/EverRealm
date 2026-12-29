/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/世界/产出/WorldMap_规范.xlsx / WorldMap_Node
 */

/** WorldMap_Node（来自 sheet WorldMap_Node，130 行） */
export interface WorldMap_Node {
  /** 领地节点编号 */
  id: string;
  /** 领地名称 */
  name: string;
  /** 所属一级府 */
  prefecture_id: string;
  /** 所属二级县 */
  county_id: string;
  /** 节点默认地形 */
  terrain: string;
  /** 画布X坐标 */
  x: number;
  /** 画布Y坐标 */
  y: number;
  /** 战略枢纽等级 */
  hub_tier: string;
  /** 是否沿海海港 */
  is_coastal_port: boolean;
}
export type WorldMap_NodeConfig = WorldMap_Node[];
