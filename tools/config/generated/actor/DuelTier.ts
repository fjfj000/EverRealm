/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Action.xlsx / DuelTier
 */

/** DuelTier（来自 sheet DuelTier，5 行） */
export interface DuelTier {
  /** level */
  level: string;
  /** entry_fee */
  entry_fee: number;
  /** reputation_threshold */
  reputation_threshold: number;
  /** strength_exp */
  strength_exp: number;
  /** agility_exp */
  agility_exp: number;
  /** reputation_gain */
  reputation_gain: number;
  /** reputation_loss */
  reputation_loss: number;
  /** comment */
  comment: string;
}
export type DuelTierConfig = DuelTier[];
