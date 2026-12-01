/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Action.xlsx / Action
 */

/** Action（来自 sheet Action，95 行） */
export interface Action {
  /** id */
  id: string;
  /** category */
  category: string;
  /** stage */
  stage: string;
  /** name */
  name: string;
  /** focus */
  focus: string;
  /** cost */
  cost: string;
  /** restriction */
  restriction: string;
  /** failure */
  failure: string;
  /** gain */
  gain: string;
  /** gain_note */
  gain_note: string;
  /** is_player_controlled */
  is_player_controlled: string;
  /** unlock_mode */
  unlock_mode: string;
  /** source */
  source: string;
  /** comment */
  comment: string;
}
export type ActionConfig = Action[];
