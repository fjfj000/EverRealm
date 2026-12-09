/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/country/行政区域/产出/行政区域规则表_规范.xlsx / DistrictRule
 */

/** DistrictRule（来自 sheet DistrictRule，54 行） */
export interface DistrictRule {
  /** 指标 */
  metric: string;
  /** 指标键 */
  metric_key: string;
  /** 级别 */
  level: string;
  /** 级别名 */
  level_name: string;
  /** 下限 */
  min_value: number;
  /** 上限 */
  max_value: number;
  /** 相对前级倍率 */
  ratio_to_prev: number;
}
export type DistrictRuleConfig = DistrictRule[];
