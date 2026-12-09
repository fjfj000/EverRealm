/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/Fiscal.xlsx / 反叛判定
 */

/** RebellionCheck（来自 sheet 反叛判定，6 行） */
export interface RebellionCheck {
  /** 因素 */
  id: string;
  /** 方向 */
  direction: string;
  /** 权重 */
  weight: string;
  /** 说明 */
  comment: string;
}
export type RebellionCheckConfig = RebellionCheck[];
