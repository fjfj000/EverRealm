/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/country/行政区域/产出/十国行政区划_规范.xlsx / CountrySummary
 */

/** CountrySummary（来自 sheet CountrySummary，10 行） */
export interface CountrySummary {
  /** 国家 */
  country: string;
  /** 方位 */
  bloc: string;
  /** 兵役 */
  militarization: string;
  /** 国势 */
  war_state: string;
  /** 级别 */
  level: string;
  /** 编号 */
  id: string;
  /** 名称 */
  name: string;
  /** 明星 */
  is_star: string;
  /** 明星名 */
  star_name: string;
  /** 地形 */
  terrain: string;
  /** 面积 */
  area_km2: number;
  /** 人口 */
  population: number;
  /** 兵力 */
  army: number;
  /** 兵力占人口 */
  army_ratio: number;
  /** 制造 */
  manufacture: number;
  /** 城防 */
  defense: number;
  /** 文化 */
  culture: number;
  /** 经济 */
  economy: number;
  /** 产粮 */
  grain: number;
  /** 建筑 */
  building: number;
  /** 畜牧 */
  herd: number;
  /** 政治 */
  politics: number;
  /** 科技 */
  tech: number;
  /** 英雄 */
  hero: number;
  /** 综合战力 */
  combat_score: number;
  /** 人口倍率 */
  pop_ratio: number;
  /** 特色倍率 */
  star_ratio: number;
  /** 乡数量 */
  xiang_count: number;
  /** 里村数量 */
  cun_count: number;
  /** 特征 */
  trait: string;
}
export type CountrySummaryConfig = CountrySummary[];
