/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Noble.xlsx / 国家家族配置
 */

/** BlocFamily（来自 sheet 国家家族配置，10 行） */
export interface BlocFamily {
  /** 国家 */
  country: string;
  /** 方位 */
  bloc: string;
  /** 家族数 */
  family_count: number;
  /** 皇族 */
  royal: string;
  /** 外戚 */
  consort: string;
  /** 其余 */
  others: string;
  /** 说明 */
  comment: string;
}
export type BlocFamilyConfig = BlocFamily[];
