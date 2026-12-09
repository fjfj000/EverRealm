/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Building.xlsx / 基线配置
 */

/** Baseline（来自 sheet 基线配置，7 行） */
export interface Baseline {
  /** 级别 */
  level: string;
  /** 槽位 */
  slot: string;
  /** 必建 */
  mandatory: string;
  /** 占槽 */
  slot_cost: number;
  /** 余量 */
  spare: string;
  /** 选择 */
  options: string;
  /** 说明 */
  comment: string;
}
export type BaselineConfig = Baseline[];
