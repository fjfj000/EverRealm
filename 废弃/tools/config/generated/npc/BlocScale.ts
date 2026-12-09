/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Noble.xlsx / 单国规模
 */

/** BlocScale（来自 sheet 单国规模，10 行） */
export interface BlocScale {
  /** 国家 */
  country: string;
  /** 君主 */
  monarch: number;
  /** 郡 */
  prefecture: number;
  /** 县 */
  county: number;
  /** 其中京县 */
  capital_county: number;
  /** 其中郡县 */
  prefecture_county: number;
  /** 要塞 */
  fortress: number;
  /** 职位 */
  position_total: number;
  /** 精英池 */
  elite_pool: number;
  /** 未任职 */
  reserve: number;
  /** 任职率 */
  appointment_rate: string;
  /** 家族 */
  family_count: number;
  /** 每家族精英 */
  elite_per_family: number;
}
export type BlocScaleConfig = BlocScale[];
