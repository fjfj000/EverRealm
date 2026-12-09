/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/NPC名录_规范.xlsx / NobleRoster
 */

/** NobleRoster（来自 sheet NobleRoster，188 行） */
export interface NobleRoster {
  /** 编号 */
  id: string;
  /** 姓名 */
  name: string;
  /** 姓 */
  surname: string;
  /** 氏 */
  shi: string;
  /** 性别 */
  gender: string;
  /** 年龄 */
  age: number;
  /** 国家 */
  country: string;
  /** 方位 */
  bloc: string;
  /** 职位 */
  position: string;
  /** 任职地 */
  seat: string;
  /** 上级编号 */
  parent_id: string;
  /** 家族 */
  family: string;
  /** 举荐 */
  patron: string;
  /** 家族倾向 */
  family_tendency: string;
  /** 出身 */
  origin: string;
  /** 人格 */
  persona: string;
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
  /** 忠诚 */
  loyalty: number;
  /** 野心 */
  ambition: number;
  /** 能力 */
  ability: number;
  /** 部曲 */
  retinue: number;
  /** 状态 */
  status: string;
}
export type NobleRosterConfig = NobleRoster[];
