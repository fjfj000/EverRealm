/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/世界/产出/WorldMap_规范.xlsx / WorldMap_LogisticsTier
 */

/** WorldMap_LogisticsTier（来自 sheet WorldMap_LogisticsTier，5 行） */
export interface WorldMap_LogisticsTier {
  /** 物流档位编号 */
  id: string;
  /** 档位序号 */
  tier_order: number;
  /** 复用商贸建筑 */
  building_id: string | null;
  /** 档位名称 */
  name: string;
  /** 途耗减免比例 */
  loss_reduce_ratio: number;
  /** 运速加成比例 */
  speed_bonus_ratio: number;
  /** 规则说明 */
  description: string;
}
export type WorldMap_LogisticsTierConfig = WorldMap_LogisticsTier[];
