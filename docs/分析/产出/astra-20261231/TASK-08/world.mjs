import { bi, clamp, factions, goods, near, nodes, params, ri, seasonDays, source, vec } from './config.mjs';
import { advanceCity, newCity, updateBounds } from './economy.mjs';
import { route } from './routes.mjs';

const tp=params(source.trade.trade_params);
export function newWorld(seed) {
  const cities=nodes.map((_,i)=>newCity(i,seed)), stride=nodes.length/factions;
  const markets=Array.from({length:factions},(_,f)=>{
    const q=Float64Array.from(goods,(_,r)=>(((seed%19+f+r)%19)-9)/10);
    const count=cities.slice(f*stride,(f+1)*stride).reduce((a,c)=>a+['bazaar','market','trade_post','expo_center','finance_inst'].reduce((v,id)=>v+c.count[bi[id]],0),0);
    return {q,anchor:q.slice(),last:vec(goods.length),depth:1+tp.trade_depth_building_log_coeff*Math.log1p(count)};
  });
  return {cities,markets,seed,day:0,routes:0,routeCost:0,arrivals:0,impulses:0,priceUpdates:0,eventHash:0};
}
export function marketAdvance(m,day) {
  for(let r=0;r<goods.length;r++)
    m.q[r]=m.anchor[r]*Math.exp(-Math.LN2*(day-m.last[r])/goods[r].pressure_half_life_days);
}
function events(w,t) {
  // 时间戳是新区间左端：抵达、配方切换、压力脉冲先落账，再推进 (t,t+dt]。离线长度不改变事件次数。
  if(t%50===0) for(let f=0;f<factions;f++){
    const a=f*10+(w.seed+Math.floor(t/50))%10;
    const b=(a+1+(w.seed%89+f*7+Math.floor(t/50)*3)%(nodes.length-1))%nodes.length;
    const r=route(a,b,(f+Math.floor(t/50))%2===0);
    w.routes++; w.routeCost+=r.cost; w.eventHash=(Math.imul(w.eventHash,31)+t+r.path.length+b)>>>0;
  }
  if(t%seasonDays===37) for(let f=0;f<factions;f++){
    const c=w.cities[f*10+(Math.floor(t/seasonDays)+f)%10], m=w.markets[f];
    c.stock[ri.wood]+=250; c.mode[bi.paddy]=1-c.mode[bi.paddy]; updateBounds(c); w.arrivals++;
    // 构造一次确定性的买/卖量压力输入；不把这类负载事件当贸易定价或物流损耗模拟。
    const r=(f+Math.floor(t/seasonDays))%goods.length;
    m.anchor[r]=m.q[r]=clamp(m.q[r]+(f%2?1:-1)*100/(goods[r].market_depth*m.depth),-tp.trade_pressure_max_abs,tp.trade_pressure_max_abs);
    m.last[r]=t; w.impulses++; w.eventHash=(Math.imul(w.eventHash,31)+t+c.i+r)>>>0;
  }
}
export function advance(w,end,step) {
  let t=w.day;
  while(t<end){
    events(w,t);
    const phase=t%seasonDays;
    const next=Math.min(end,t+step,t+(seasonDays-phase),t+(phase<37?37-phase:seasonDays+37-phase),t+(50-t%50));
    for(let i=0;i<w.cities.length;i++) advanceCity(w.cities[i],t,next,i<near?1:step);
    for(const m of w.markets) marketAdvance(m,next);
    w.priceUpdates+=w.markets.length*goods.length; t=next;
  }
  w.day=end;
}
export function snapshot(w) {
  return {day:w.day,routes:w.routes,arrivals:w.arrivals,impulses:w.impulses,event_hash:w.eventHash,
    route_cost:w.routeCost,pressure:w.markets.map(m=>Array.from(m.q)),
    cities:w.cities.map(c=>({id:nodes[c.i].id,faction:Math.floor(c.i/10),pop:c.pop,dead:c.deaths,collapsed:c.collapses,
      stock:[...c.stock],gross:[...c.gross],state:[...c.state],people:[...c.people],counts:[...c.count]}))};
}
