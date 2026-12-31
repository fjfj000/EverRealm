/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/贸易/产出/Trade_规范.xlsx / Trade_Goods
 */

/** Trade_Goods（来自 sheet Trade_Goods，33 行） */
export interface Trade_Goods {
  /** 资源编号 */
  id: string;
  /** 资源名称 */
  name: string;
  /** 贸易流通等级 */
  trade_tier: number;
  /** 解锁商贸建筑 */
  unlock_building_id: string;
  /** 100%基准卖价(金) */
  base_price: number;
  /** 基础市场深度 */
  market_depth: number;
  /** 回暖半衰期(游戏日) */
  pressure_half_life_days: number;
  /** 世界行情标签 */
  season_volatility_tag: string;
  /** 骆驼商队权重 */
  caravan_weight: number;
  /** 走私商人权重 */
  smuggler_weight: number;
  /** 商队基础限量 */
  caravan_base_stock: number;
  /** 走私基础限量 */
  smuggler_base_stock: number;
  /** 是否吃享乐主义 */
  is_hedonism_affected: boolean;
  /** 定价说明 */
  description: string;
}
export type Trade_GoodsConfig = Trade_Goods[];
