/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 链条示例
 */

/** ChainExample（来自 sheet 链条示例，6 行） */
export interface ChainExample {
  /** 场景 */
  scenario: string;
  /** 毛税 */
  gross_tax: string;
  /** 军饷 */
  wage: string;
  /** 余额 */
  balance: string;
  /** 留成 55% */
  keep_55: string;
  /** 上解 45% */
  remit_45: string;
  /** 本级支出 */
  local_expense: string;
  /** 结余 */
  surplus: string;
  /** 县级上解 */
  county_remit: string;
  /** 郡留 30% */
  prefecture_keep_30: string;
  /** 上解京畿 */
  remit_capital: string;
  /** 说明 */
  comment: string;
  /** 县层毛税 */
  county_gross_tax: string;
  /** 县层军饷 */
  county_wage: string;
  /** 县级余额 */
  county_balance: string;
  /** 县留 40% */
  county_keep_40: string;
  /** 上解郡 */
  remit_prefecture: string;
  /** 郡留 25% */
  prefecture_keep_25: string;
  /** 郡上解 */
  prefecture_remit: string;
  /** 京畿直收 */
  capital_revenue: string;
  /** 国库年入 */
  treasury_annual: string;
  /** 县留 55% */
  county_keep_55: string;
  /** 县留 65% */
  county_keep_65: string;
  /** 郡留 40% */
  prefecture_keep_40: string;
  /** 县留成 */
  county_keep: string;
  /** 县上解郡 */
  county_remit_prefecture: string;
  /** 郡留成 */
  prefecture_keep: string;
  /** 建筑维护 */
  building_upkeep: string;
}
export type ChainExampleConfig = ChainExample[];
