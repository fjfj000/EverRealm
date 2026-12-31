/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/职业/产出/Profession_规范.xlsx / Profession_SlotBinding
 */

/** Profession_SlotBinding（来自 sheet Profession_SlotBinding，27 行） */
export interface Profession_SlotBinding {
  /** 绑定编号 */
  id: string;
  /** 职业编号 */
  profession_id: string;
  /** 目标建筑 */
  building_id: string;
  /** 绑定类型 */
  binding_kind: string;
  /** 单岗倍率 */
  efficiency_mult: number;
  /** 替换优先级 */
  priority: number;
  /** 说明 */
  note: string;
}
export type Profession_SlotBindingConfig = Profession_SlotBinding[];
