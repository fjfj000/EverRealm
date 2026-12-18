/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/领地/产出/Territory_Status_规范.xlsx / Cold_ClothingOffset
 */

/** Cold_ClothingOffset（来自 sheet Cold_ClothingOffset，2 行） */
export interface Cold_ClothingOffset {
  /** 抵消项编号 */
  id: string;
  /** 对应资源编号 */
  resource_id: string;
  /** 对应资源名称 */
  resource_name: string;
  /** 每单位抵消寒冷值 */
  cold_offset_per_unit: number;
  /** 优先消耗顺序 */
  consume_priority: number;
  /** 口径状态 */
  status: string;
  /** 规则说明 */
  description: string;
}
export type Cold_ClothingOffsetConfig = Cold_ClothingOffset[];
