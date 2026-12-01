/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 个人额度
 */

/** PersonalQuota（来自 sheet 个人额度，7 行） */
export interface PersonalQuota {
  /** 阶段 */
  stage: string;
  /** 国库 */
  treasury: string;
  /** 次数上限 */
  action_limit: string;
  /** 说明 */
  comment: string;
}
export type PersonalQuotaConfig = PersonalQuota[];
