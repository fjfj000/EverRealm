/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 国家档位
 */

/** BlocPolicy（来自 sheet 国家档位，5 行） */
export interface BlocPolicy {
  /** 方位 */
  bloc: string;
  /** 国家 */
  country: string;
  /** 默认档 */
  default_tier: string;
  /** 说明 */
  comment: string;
  /** 切换 */
  switch_rule: string;
}
export type BlocPolicyConfig = BlocPolicy[];
