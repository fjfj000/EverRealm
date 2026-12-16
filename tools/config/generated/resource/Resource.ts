/**
 * 由导表工具自动生成，不要手改。
 * 来源：/Users/felix/Documents/business/EverRealm/docs/设定/资源/产出/Resource_规范.xlsx / Resource
 */

/** Resource（来自 sheet Resource，43 行） */
export interface Resource {
  /** 资源编号 */
  id: string;
  /** 名称 */
  name: string;
  /** 资源域 */
  domain: string;
  /** 稀有等级 */
  level: number;
  /** 主要阶段 */
  stage: string;
  /** 获取方式 */
  acquire_mode: string;
  /** 贸易流通等级 */
  trade_tier: number;
  /** 消耗出口标签 */
  sink_tags: string[];
  /** 合成配方说明 */
  recipe_note: string | null;
  /** 描述 */
  description: string;
}
export type ResourceConfig = Resource[];
