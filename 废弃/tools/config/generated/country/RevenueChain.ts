/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 留成链
 */

/** RevenueChain（来自 sheet 留成链，6 行） */
export interface RevenueChain {
  /** 级别 */
  level: string;
  /** 留成 */
  keep_ratio: string;
  /** 上交 */
  remit: string;
  /** 军饷 */
  wage: string;
  /** 说明 */
  comment: string;
  /** 上解 */
  remit_ratio: string;
}
export type RevenueChainConfig = RevenueChain[];
