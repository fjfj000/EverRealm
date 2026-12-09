/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Building.xlsx / 建筑
 */

/** Building（来自 sheet 建筑，74 行） */
export interface Building {
  /** 编号 */
  id: string;
  /** 名称 */
  name: string;
  /** 类 */
  category: string;
  /** 阶 */
  tier: string;
  /** 解锁 */
  unlock_level: string;
  /** 效果 */
  effect: string;
  /** 前置 */
  require_id: string;
  /** 地形 */
  terrain: string;
  /** 分期 */
  phase: string;
  /** 备注 */
  comment: string;
  /** 前置说明 */
  require_note: string;
}
export type BuildingConfig = Building[];
