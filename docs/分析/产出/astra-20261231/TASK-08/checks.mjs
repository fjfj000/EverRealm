import assert from 'node:assert/strict';
import { bi, configs, factions, goods, measured, p, pi, ri, seconds, sum, vec } from './config.mjs';
import { advanceCity, declare, integral, newCity, pay, status, updateBounds, weather } from './economy.mjs';
import { verifyAllPairs } from './routes.mjs';
import { advance, marketAdvance, newWorld, snapshot } from './world.mjs';

export function checks(seed) {
  const rows=[];
  const row=(test,observed,target,explanation)=>rows.push({test,observed,target,evidence:measured,assumption:explanation});
  const t02=(name,diff,label)=>{ assert(Number.isFinite(diff)&&diff<1e-9,`${name} ${diff}`); row(name,diff,'绝对差 < 1e-9',label); };
  // 含参考脚本同款的工业负载，不靠缩小起点或把差值换成相对误差过关。
  for(const [name,start,rate,k,cap,duration,scale] of [
    ['pollution_industrial',123456,952,p.pollution_natural_decay_per_real_sec,p.pollution_stock_cap,500,seconds],
    ['pollution_near_cap',p.pollution_stock_cap-1000,4758,p.pollution_natural_decay_per_real_sec,p.pollution_stock_cap,500,seconds],
    ['pollution_saturate_cap',p.pollution_stock_cap-1,1e8,p.pollution_natural_decay_per_real_sec,p.pollution_stock_cap,500,seconds],
    ['pollution_zero_floor',30,-80,p.pollution_natural_decay_per_real_sec,p.pollution_stock_cap,500,seconds],
    ['pollution_linear_k0',100,70,0,p.pollution_stock_cap,500,seconds],
    ['cold_thaw',55000,0,p.cold_natural_thaw_per_game_day,Infinity,100,1],
  ]) {
    const anchor=()=>({key:NaN}), once=integral(anchor(),start,rate,k,cap,0,duration,scale);
    const a=anchor(); let seg=start; for(let i=0;i<100;i++) seg=integral(a,seg,rate,k,cap,i*duration/100,(i+1)*duration/100,scale);
    const expected=Math.min(cap,Math.max(0,k?(start*Math.exp(-k*duration*scale)+rate/k*-Math.expm1(-k*duration*scale)):start+rate*duration*scale));
    assert(Math.abs(once-expected)<=Math.max(1e-10,1e-15*Math.abs(expected)));
    t02(`T02_${name}`,Math.abs(once-seg),`原单位；初值${start}，源${rate}，${duration}日；100段共用最后一次变率锚点`);
  }
  const world=newWorld(seed);
  for(let f=0;f<factions;f++){
    const one=structuredClone(world.markets[f]), many=structuredClone(one);
    marketAdvance(one,100); for(let i=1;i<=100;i++) marketAdvance(many,i);
    const max=Math.max(...one.q.map((v,r)=>Math.abs(v-many.q[r])));
    for(let r=0;r<goods.length;r++) assert(Math.abs(one.q[r]-one.anchor[r]*2**(-100/goods[r].pressure_half_life_days))<1e-14);
    t02(`T02_faction_${f+1}_33_goods`,max,'正负压力；完整100游戏日，无成交混入；同时核对独立半衰期公式');
  }
  // 隔离可整除的库存与人数单测；把人口/存货不足时的非线性另外作为禁止合段的反例。
  function sparse() {const c=newCity(0,seed); c.count.fill(0); c.people.fill(0); c.stock.fill(0); updateBounds(c); return c;}
  const safe=sparse(); safe.people[pi.resident]=123; safe.stock[ri.food]=50000; updateBounds(safe);
  const pieces=structuredClone(safe); pay(safe,100); for(let i=0;i<100;i++) pay(pieces,1);
  t02('T02_funded_population',Math.abs(safe.stock[ri.food]-pieces.stock[ri.food]),'恒人数同价、足额食物，逐日/整段；不外推断供');
  const z=sparse(); z.people[pi.scientist]=z.people[pi.resident]=1; z.stock[ri.food]=100; z.stock[ri.precision_inst]=1; updateBounds(z);
  pay(z,1); assert.deepEqual([z.people[pi.scientist],z.people[pi.resident],z.stock[ri.food]],[0,1,99]); row('zero_gold_no_fallback','0/1/99','科学家/居民/食物=0/1/99','无黄金但其余供料充足');
  const scarce=sparse(); scarce.people[pi.scientist]=scarce.people[pi.resident]=1; scarce.stock.fill(20); scarce.stock[ri.food]=6; updateBounds(scarce);
  pay(scarce,1); assert.deepEqual([scarce.people[pi.scientist],scarce.people[pi.resident]],[1,0]); row('higher_rank_eats_first','1/0','1/0','6食物，仅够高阶科学家');
  const field=sparse(); field.count[bi.paddy]=100; field.people[pi.agronomist]=20; field.people[pi.farmer]=10; field.people[pi.resident]=70;
  declare(field); assert.equal(field.bonus[bi.paddy],40); assert.equal(sum(field.idle),0); assert.equal(sum(field.shortage),0);
  row('one_worker_one_slot',field.bonus[bi.paddy]+100,140,'20名农学家+10名农民+70居民；100田基产等效，不重复占用');
  field.count.fill(0); field.count[bi.medical_center]=1; declare(field);
  assert.deepEqual([field.required[pi.resident],field.required[pi.specialist_doctor],field.required[pi.medical_expert]],[30,20,10]);
  assert.equal(field.dailyInput[ri.antibiotic],configs[bi.medical_center].sec_in.antibiotic*seconds);
  row('declarative_replacement','30/20/10','居民/专科/专家=30/20/10','移除原100田；变更后重算专岗、闲置与真实日消耗');
  const famine=sparse(); famine.people[pi.resident]=5; famine.stock[ri.food]=12; updateBounds(famine);
  const daily=structuredClone(famine);
  advanceCity(daily,0,2,1); advanceCity(famine,0,2,30); assert.equal(famine.pop,5);
  advanceCity(daily,2,3,1); advanceCity(famine,2,3,30);
  assert.equal(famine.pop,2); advanceCity(daily,3,20,1); advanceCity(famine,3,20,30);
  assert.deepEqual(famine.people,daily.people); assert.deepEqual(famine.stock,daily.stock);
  row('stockout_day3',famine.deaths,5,'5居民12粮，第2日末5人、第3日末2人、第4日末全亡；强制逐日与LOD一致');
  for(const [id,kind] of [['steel_plant','PRODUCTION'],['nuclear_power','OPERATION']]){
    const c=sparse(), b=configs[bi[id]], grace=b.grace_days;
    c.count[bi[id]]=1; c.people[pi.resident]=b.res; c.stock[ri.food]=1e6;
    if(b.power>0)c.count[bi.solar_power]=20;
    c.people[pi.resident]+=c.count[bi.solar_power]*configs[bi.solar_power].res; updateBounds(c);
    assert.equal(b.upkeep_kind,kind); advanceCity(c,0,grace-1,30); assert.equal(c.count[bi[id]],1);
    advanceCity(c,grace-1,grace,30); assert.equal(c.count[bi[id]],kind==='OPERATION'?0:1);
    assert.equal(c.live[bi[id]],0);
    row(`grace_${id}`,c.count[bi[id]],kind==='OPERATION'?0:1,`初始1座，缺原料/燃料至${grace}日；第${grace-1}日仍在`);
  }
  for(const pop of [0,500,2000,100000,1000000]){
    const c=sparse(); c.people[pi.resident]=pop; updateBounds(c); status(c,0,1,weather(c,0),4758,0,0);
    assert.equal(c.state.length,9); assert(c.state.every(Number.isFinite)); assert(c.state[2]>=p.health_min && c.state[2]<=1);
    if(pop<=500) assert.equal(c.state[4],0);
    row(`city_${pop}_population`,c.state[7],'9状态有限且健康有界',`单城人口${pop}，实测字段为工作效率；不逐人建对象`);
  }
  // 37日事件不得在前一段内提前提交；在 [37,38) 处理一次，重入到同一终点没有副作用。
  const ew=newWorld(seed); advance(ew,37,30); assert.equal(ew.arrivals,0); advance(ew,38,30);
  assert.equal(ew.arrivals,13); const sig=JSON.stringify(snapshot(ew)); advance(ew,38,30); assert.equal(JSON.stringify(snapshot(ew)),sig);
  row('non_aligned_arrival',ew.arrivals,13,'请求步长30；第37日边界前0笔、后13笔；相同终点不重入');
  const map=verifyAllPairs(); row('astar_vs_floyd_all_pairs',map.max,'绝对差 < 1e-9',`${map.pairs}组：每图8385无序非自对，纯陆/全海路开放；单位游戏日`);
  return rows;
}
