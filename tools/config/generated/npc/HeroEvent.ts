/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/英雄_规范.xlsx / HeroEvent
 */

/** HeroEvent（来自 sheet HeroEvent，50 行） */
export interface HeroEvent {
  /** 编号 */
  id: string;
  /** 维度 */
  dimension: string;
  /** 阶段 */
  stage: string;
  /** 珍稀度 */
  rarity: string;
  /** 英雄方向 */
  archetype: string;
  /** 触发条件 */
  trigger: string;
  /** 招募条件 */
  recruit: string;
  /** 程序校验 */
  check: string;
  /** 说明 */
  note: string;
}
export type HeroEventConfig = HeroEvent[];
