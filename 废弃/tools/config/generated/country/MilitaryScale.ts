/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/country/行政区域/产出/十国行政区划_规范.xlsx / MilitaryScale
 */

/** MilitaryScale（来自 sheet MilitaryScale，10 行） */
export interface MilitaryScale {
  /** 类别 */
  kind: string;
  /** 名称 */
  name: string;
  /** 常备占人口 */
  standing_ratio: number;
  /** 加征占人口 */
  levy_ratio: number;
  /** 说明 */
  comment: string;
}
export type MilitaryScaleConfig = MilitaryScale[];
