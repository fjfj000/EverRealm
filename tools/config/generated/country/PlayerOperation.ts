/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 玩家操作
 */

/** PlayerOperation（来自 sheet 玩家操作，5 行） */
export interface PlayerOperation {
  /** 时机 */
  timing: string;
  /** 动作 */
  action: string;
  /** 说明 */
  comment: string;
}
export type PlayerOperationConfig = PlayerOperation[];
