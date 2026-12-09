/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/英雄_规范.xlsx / HeroRoster
 */

/** HeroRoster（来自 sheet HeroRoster，100 行） */
export interface HeroRoster {
  /** 编号 */
  id: string;
  /** 姓名 */
  name: string;
  /** 类别 */
  category: string;
  /** 珍稀度 */
  rarity: string;
  /** 方位 */
  direction: string;
  /** 英雄方向 */
  archetype: string;
  /** 绑定事件 */
  event_id: string;
  /** 事件阶段 */
  event_stage: string;
  /** 类型 */
  kind: string;
  /** 力量 */
  strength: number;
  /** 敏捷 */
  agility: number;
  /** 智力 */
  intelligence: number;
  /** 情商 */
  charisma: number;
  /** 幸运 */
  luck: number;
  /** 力量档 */
  band_strength: number;
  /** 敏捷档 */
  band_agility: number;
  /** 智力档 */
  band_intelligence: number;
  /** 情商档 */
  band_charisma: number;
  /** 幸运档 */
  band_luck: number;
  /** 技能 */
  skills: string[];
  /** 人格 */
  persona: string;
  /** 寿命 */
  lifespan_years: number;
}
export type HeroRosterConfig = HeroRoster[];
