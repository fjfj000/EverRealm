/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/世界/产出/WorldMap_规范.xlsx / WorldMap_Edge
 */

/** WorldMap_Edge（来自 sheet WorldMap_Edge，269 行） */
export interface WorldMap_Edge {
  /** 通路编号 */
  id: string;
  /** 起点领地 */
  from_territory_id: string;
  /** 终点领地 */
  to_territory_id: string;
  /** 通路大类 */
  edge_kind: string;
  /** 道路细类 */
  road_type: string;
  /** 通路距离 */
  distance: number;
  /** 野战遭遇地形 */
  battle_terrain: string;
  /** 解锁前置科技 */
  unlock_tech_id: string | null;
  /** 是否双向通行 */
  is_bidirectional: boolean;
  /** 地理通道备注 */
  note: string;
}
export type WorldMap_EdgeConfig = WorldMap_Edge[];
