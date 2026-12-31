/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/贸易/产出/Trade_规范.xlsx / Trade_SpecialTrader
 */

/** Trade_SpecialTrader（来自 sheet Trade_SpecialTrader，2 行） */
export interface Trade_SpecialTrader {
  /** 行商编号 */
  id: string;
  /** 行商枚举键 */
  code: string;
  /** 行商名称 */
  name: string;
  /** 基础年触发率 */
  annual_base_prob: number;
  /** 基础停留日数 */
  duration_game_days: number;
  /** 延寿前置科技 */
  tech_duration_bonus_id: string | null;
  /** 科技延寿日数 */
  tech_duration_bonus_days: number;
  /** 最低货池等级 */
  min_tier: number;
  /** 最高货池等级 */
  max_tier: number;
  /** 是否越级解锁 */
  can_bypass_building_tier: boolean;
  /** 售卖货槽数 */
  sell_slot_count: number;
  /** 高价收购槽数 */
  buyback_slot_count: number;
  /** 1级买入倍率 */
  tier1_buy_price_mult: number;
  /** 2级买入倍率 */
  tier2_buy_price_mult: number;
  /** 3~4级买入倍率 */
  tier34_buy_price_mult: number;
  /** 收购溢价比例 */
  buyback_bonus_ratio: number;
  /** 是否免疫滑点 */
  is_immune_to_pressure: boolean;
  /** 机制说明 */
  description: string;
}
export type Trade_SpecialTraderConfig = Trade_SpecialTrader[];
