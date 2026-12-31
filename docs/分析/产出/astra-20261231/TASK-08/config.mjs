import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';

export const dir = fileURLToPath(new URL('.', import.meta.url));
const root = resolve(dir, '../../../../..');
const files = {
  resources: '资源/输入/resources.json', buildings: '建筑/输入/buildings.json',
  professions: '职业/输入/professions.json', hierarchy: '领地/输入/territory_hierarchy.json',
  status: '领地/输入/territory_status.json', trade: '贸易/输入/trade_market.json', world: '世界/输入/world_map.json',
  statusDesign: '领地/领地状态模块策划设计文档_v1.2.md', statusTech: '领地/领地状态模块技术设计文档_v1.2.md',
  professionTech: '职业/人口与职业体系技术设计文档_v1.0.md', worldTech: '世界/世界地图与行军规则技术设计文档_v1.0.md',
  tradeTech: '贸易/贸易与市场定价技术设计文档_v1.0.md',
};
export const sha = x => createHash('sha256').update(x).digest('hex');
export const source = {}, snapshots = {};
for (const [k, rel] of Object.entries(files)) {
  const path = `docs/设定/${rel}`, buf = readFileSync(resolve(root, path));
  if (rel.endsWith('.json')) source[k] = JSON.parse(buf);
  snapshots[k] = { path, sha256: sha(buf), version: source[k]?.version ?? rel.match(/v([\d.]+)\.md$/)[1], evidence: '[文档记载]' };
}
export const resourceIds = source.resources.resources.map(x => x.id);
export const inventory = source.resources.resources.map(x => x.domain === 'INVENTORY');
export const profs = source.professions.professions.slice().sort((a,b) => b.settlement_rank-a.settlement_rank);
export const buildings = source.buildings.buildings;
const index = rows => Object.fromEntries(rows.map((x,i) => [x.id,i]));
export const ri = index(source.resources.resources), pi = index(profs), bi = index(buildings);
export const params = rows => Object.fromEntries(rows.map(x => [x.id,x.value]));
export const p = params(source.status.status_params);
export const seconds = source.status.time_benchmark.real_seconds_per_game_day;
export const seasonDays = source.status.time_benchmark.season_game_days;
export const goods = source.trade.trade_goods, nodes = source.world.nodes.slice().sort((a,b) => a.id < b.id ? -1 : 1);
export const factions = 13, near = 10;
export const measures = ['prosperity','happiness','health','morale','congestion','coldness','pollution','efficiency','illness'];
export const totals = { resources_count: resourceIds.length, buildings_count: buildings.length, professions_count: profs.length,
  territories_count: nodes.length, edges_count: source.world.edges.length, goods_count: goods.length,
  upkeep_rows: source.professions.upkeeps.length, binding_rows: source.professions.slot_bindings.length, status_count: measures.length };
assert.deepEqual(Object.values(totals),[44,125,15,130,269,33,39,27,9]);
assert.deepEqual(nodes.map(x=>x.id),source.hierarchy.territories.map(x=>x.id).sort());
assert.equal(seconds,2);
const pairs = (obj, ids) => Object.entries(obj ?? {}).map(([id,n]) => { assert(Number.isInteger(ids[id])); return [ids[id],n]; });
export const configs = buildings.map(b => ({
  ...b, jobs: pairs(b.cost_professions,pi), res: Math.max(0,b.resident_cost), power: b.power,
  modes: [b,b.switch_mode ?? b].map(m=>({input:pairs(m.sec_in,ri),output:pairs(m.sec_out,ri)})),
  med: source.status.medical_building_rates.find(x=>x.building_id===b.id)?.treat_per_game_day ?? 0,
}));
export const payer = profs.map(g => source.professions.upkeeps.filter(x=>x.profession_id===g.id).map(x=>[ri[x.resource_id],x.daily_amount]));
export const direct = profs.flatMap((g,i)=>g.effect_mode==='DIRECT_OUTPUT'?[[i,ri[g.effect_resource_id],g.effect_value]]:[]);
export const replacements = source.professions.slot_bindings.filter(x=>x.binding_kind==='SLOT_REPLACE')
  .sort((a,b)=>b.priority-a.priority || bi[a.building_id]-bi[b.building_id])
  .map(x=>[pi[x.profession_id],bi[x.building_id],x.efficiency_mult]);
export const clothes = source.status.cold_clothing_offsets.slice().sort((a,b)=>a.consume_priority-b.consume_priority)
  .map(x=>[ri[x.resource_id],x.cold_offset_per_unit]);
export const clamp = (x,l,h) => Math.min(h,Math.max(l,x));
export const vec = n => new Float64Array(n);
export const sum = a => a.reduce((x,y)=>x+y,0);
export const numDays = hours => hours*3600/seconds;
export const measured = '[实测脚本]', modeled = '[模型推演]', documented = '[文档记载]';
