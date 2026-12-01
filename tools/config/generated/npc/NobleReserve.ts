/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/角色/NPC/产出/NPC名录_规范.xlsx / NobleReserve
 */

/** NobleReserve（来自 sheet NobleReserve，113 行） */
export interface NobleReserve {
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
  /** 候选职位 */
  candidate_position: string;
  /** 家族 */
  family: string;
  /** 举荐 */
  patron: string;
  /** 家族倾向 */
  family_tendency: string;
  /** 人格 */
  persona: string;
  /** 状态 */
  status: string;
}
export type NobleReserveConfig = NobleReserve[];
