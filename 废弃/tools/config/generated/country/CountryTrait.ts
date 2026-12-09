/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/country/行政区域/产出/十国行政区划_规范.xlsx / CountryTrait
 */

/** CountryTrait（来自 sheet CountryTrait，10 行） */
export interface CountryTrait {
  /** 国家 */
  country: string;
  /** 方位 */
  bloc: string;
  /** 特征 */
  trait: string;
  /** 兵役 */
  militarization: string;
  /** 常备 */
  standing: number;
  /** 国势 */
  war_state: string;
  /** 人口密度系数 */
  pop_density: number;
  /** 富裕 */
  wealth: number;
  /** 明星 */
  star_name: string;
  /** 明星倍率 */
  star_metric: number;
  /** 要塞 */
  forts: number;
  /** 英雄 */
  hero: number;
  /** 郡 */
  prefecture_count: number;
  /** 县 */
  county_count: number;
  /** 乡 */
  xiang_count: number;
  /** 里村 */
  cun_count: number;
}
export type CountryTraitConfig = CountryTrait[];
