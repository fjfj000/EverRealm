/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Building.xlsx / 官署
 */

/** Ministry（来自 sheet 官署，7 行） */
export interface Ministry {
  /** 编号 */
  id: string;
  /** 名称 */
  name: string;
  /** 额度 */
  quota: number;
  /** 解锁 */
  unlock_level: string;
  /** 前置 */
  require_id: string;
  /** 效果 */
  effect: string;
  /** 分期 */
  phase: string;
  /** 备注 */
  comment: string;
  /** 前置说明 */
  require_note: string;
}
export type MinistryConfig = Ministry[];
