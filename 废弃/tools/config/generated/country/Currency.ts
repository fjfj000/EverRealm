/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 币值_Global
 */

/** Currency（来自 sheet 币值_Global，1 行） */
export interface Currency {
  /** 单位 */
  unit: string;
  /** 税基公式 */
  tax_formula: string;
  /** 默认税率 */
  default_tax_rate: number;
  /** 建筑折算 */
  build_scale: number;
  /** 士兵日俸 */
  soldier_daily_wage: number;
  /** 士兵年饷 */
  soldier_annual_wage: number;
  /** 同伴日俸 */
  companion_daily_wage: number;
  /** 锚点校验 */
  anchor_check: string[];
}
export type CurrencyConfig = Currency;
