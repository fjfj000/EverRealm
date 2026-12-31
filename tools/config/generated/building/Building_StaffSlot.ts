/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/建筑/产出/Building_规范.xlsx / Building_StaffSlot
 */

/** Building_StaffSlot（来自 sheet Building_StaffSlot，13 行） */
export interface Building_StaffSlot {
  /** 编制编号 */
  id: string;
  /** 所属建筑 */
  building_id: string;
  /** 职业编号 */
  profession_id: string;
  /** 单座所需人数 */
  required_count: number;
  /** 是否硬专岗 */
  is_dedicated: boolean;
  /** 编制说明 */
  note: string;
}
export type Building_StaffSlotConfig = Building_StaffSlot[];
