/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/建筑/产出/Building_规范.xlsx / Building_Flow
 */

/** Building_Flow（来自 sheet Building_Flow，209 行） */
export interface Building_Flow {
  /** 流条目编号 */
  id: string;
  /** 所属建筑 */
  building_id: string;
  /** 运行模式 */
  mode: string;
  /** 开关名称 */
  switch_label: string | null;
  /** 流向 */
  direction: string;
  /** 维持类型 */
  upkeep_kind: string;
  /** 资源编号 */
  resource_id: string;
  /** 每秒数量 */
  amount_per_sec: number;
}
export type Building_FlowConfig = Building_Flow[];
