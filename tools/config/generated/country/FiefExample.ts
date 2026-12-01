/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 分封示例
 */

/** FiefExample（来自 sheet 分封示例，3 行） */
export interface FiefExample {
  /** 场景 */
  scenario: string;
  /** 玩家失去 */
  lose: string;
  /** 玩家得到 */
  gain: string;
  /** 经济影响 */
  economy: string;
  /** 说明 */
  comment: string;
  /** 后果 */
  consequence: string;
}
export type FiefExampleConfig = FiefExample[];
