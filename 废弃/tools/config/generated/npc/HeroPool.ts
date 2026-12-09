/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/英雄_规范.xlsx / HeroPool
 */

/** HeroPool（来自 sheet HeroPool，6 行） */
export interface HeroPool {
  /** 序号 */
  id: number;
  /** 项 */
  item: string;
  /** 值 */
  value: string;
  /** 说明 */
  note: string;
}
export type HeroPoolConfig = HeroPool[];
