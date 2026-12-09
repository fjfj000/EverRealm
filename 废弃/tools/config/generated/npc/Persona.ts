/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Noble.xlsx / 人格
 */

/** Persona（来自 sheet 人格，20 行） */
export interface Persona {
  /** 模板 */
  id: string;
  /** 忠诚增速 */
  loyalty_growth: string;
  /** 野心增速 */
  ambition_growth: string;
  /** 反叛阈值 */
  rebellion_threshold: string;
  /** 赏赐需求 */
  reward_demand: string;
  /** 外交可信 */
  diplomacy_trust: string;
  /** 说明 */
  comment: string;
}
export type PersonaConfig = Persona[];
