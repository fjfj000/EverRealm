/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/兵种/产出/Unit_规范.xlsx / Unit_Counter
 */

/** Unit_Counter（来自 sheet Unit_Counter，6 行） */
export interface Unit_Counter {
  /** 克制编号 */
  id: string;
  /** 攻击兵种 */
  attacker_id: string;
  /** 命中目标 */
  target_id: string;
  /** 克制倍率 */
  counter_multiplier: number;
  /** 说明 */
  description: string;
}
export type Unit_CounterConfig = Unit_Counter[];
