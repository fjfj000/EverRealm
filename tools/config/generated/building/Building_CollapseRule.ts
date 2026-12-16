/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/建筑/产出/Building_规范.xlsx / Building_CollapseRule
 */

/** Building_CollapseRule（来自 sheet Building_CollapseRule，3 行） */
export interface Building_CollapseRule {
  /** 规则编号 */
  id: string;
  /** 阶段序号 */
  stage_order: number;
  /** 阶段名称 */
  stage_name: string;
  /** 触发条件 */
  trigger_condition: string;
  /** 常规宽限日 */
  grace_days_normal: number;
  /** 核心宽限日 */
  grace_days_core: number;
  /** 单周期坍塌座数 */
  collapse_count_per_cycle: number;
  /** 处理行为 */
  behavior: string;
}
export type Building_CollapseRuleConfig = Building_CollapseRule[];
