/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/config/World.xlsx / Country
 */

/** Country（来自 sheet Country，10 行） */
export interface Country {
  /** 编号 */
  id: string;
  /** 名称 */
  name: string;
  /** 方位 */
  bloc: string;
  /** 文化方位 */
  direction: string;
  /** 特征 */
  trait: string;
  /** 领土权重 */
  territory_weight: number;
  /** 兵役 */
  militarization: string;
  /** 要塞 */
  forts: number;
  settlement: {
    /** 郡数 */
    jun: number;
    /** 京畿县数 */
    capital_county: number;
    /** 每郡县数 */
    county_per_prefecture: number;
    /** 每县乡数 */
    xiang_per_county: number;
    /** 每乡里村数 */
    cun_per_xiang: number;
  };
  /** 人口密度系数 */
  pop_density: number;
  /** 富裕 */
  wealth: number;
  /** 产粮 */
  grain: number;
  /** 文化 */
  culture: number;
  /** 制造 */
  make: number;
  /** 城防 */
  defense: number;
  /** 建筑 */
  build: number;
  /** 政治 */
  politics: number;
  /** 科技 */
  tech: number;
  /** 畜牧 */
  herd: number;
  /** 英雄 */
  hero: number;
  /** 地形组 */
  terrains: string;
  /** 郡名组 */
  prefecture_names: string;
  /** 京名 */
  capital_title: string;
  /** 明星名 */
  star_title: string;
  /** 明星指标 */
  star_metrics: string;
  /** 人口倍率 */
  pop_peak: number;
  /** 特色倍率 */
  metric_peak: number;
  /** 兵力加成 */
  army_boost: number;
  /** 兵种强度 */
  unit_q: number[];
}
export type CountryConfig = Country[];
