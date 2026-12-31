import { bi, buildings, clamp, clothes, configs, direct, inventory, measures, p, payer, pi, profs, replacements, resourceIds, ri, seasonDays, seconds, source, sum, vec } from './config.mjs';

const B=buildings.length, P=profs.length, R=resourceIds.length;
const eng=profs[pi.civ_engineer], baseTreat=source.status.medical_building_rates[0].treat_per_game_day;
const purifier=configs[bi.eco_purifier].special;
const cleanRate=Number(purifier.match(/削减本领地([\d.]+)污染/)[1]);
const ecoTax=Number(purifier.match(/经济收益-([\d.]+)%/)[1])/100;
const taxCap=Number(purifier.match(/封顶-([\d.]+)%/)[1])/100;
const seasons=['SPRING','SUMMER','AUTUMN','WINTER'], skies=['COLD','NORMAL','WARM'];
const climates=seasons.map(s=>skies.map(w=>source.status.season_weather_matrix.find(x=>x.season===s && x.weather===w)));
export const weather=(city,day)=>climates[Math.floor(day/seasonDays)%4][(city.sky+Math.floor(day/seasonDays))%3];

export function newCity(i,seed) {
  const c={ i,sky:(i+seed)%3, count:vec(B), mode:vec(B), people:vec(P), stock:vec(R), gross:vec(R),
    required:vec(P), idle:vec(P), shortage:vec(P), available:vec(P), dailyInput:vec(R), upper:vec(R),
    left:vec(B), bonus:vec(B), staffed:vec(B), grace:vec(B), live:vec(B), scratch:vec(R),
    state:vec(measures.length), cold:0, disease:0,pollution:0,eff:1,deaths:0,collapses:0,
    polAnchor:{start:0,day:0,key:NaN},thawAnchor:{start:0,day:0,key:NaN}, chunks:0,guardDays:0 };
  // 三个实际阶段的存量为底，再补齐全部建筑作为稠密负载；不是声称政策可同时解锁。
  const preset=source.buildings.stage_presets[i%3];
  for(let j=0;j<B;j++){
    const b=configs[j]; c.count[j]=Math.min(b.max_per_territory||Infinity,Math.max(1,preset.buildings[b.id]||0));
    c.mode[j]=+(preset.switches.includes(b.id)); 
  }
  // 确保常态窗口内不是在测全图停机后的空循环；发电余量按冬季水电停发估算。
  const load=configs.reduce((a,b,j)=>a+Math.max(0,b.power)*c.count[j],0);
  c.count[bi.nuclear_power]=Math.max(c.count[bi.nuclear_power],Math.ceil(load/-configs[bi.nuclear_power].power)+1);
  c.people.fill(3+(i+seed)%8);
  for(let j=0;j<B;j++){
    const b=configs[j]; c.people[pi.resident]+=b.res*c.count[j];
    for (const [k,v] of b.jobs) c.people[k]+=v*c.count[j];
  }
  for(let r=0;r<R;r++) if(inventory[r]) c.stock[r]=r===ri.food?1e9:1e7;
  c.cold=500+(i%11)*50; c.disease=sum(c.people)*0.1; c.pollution=3000+i*50;
  updateBounds(c); return c;
}

// 以不计任何段内新产出的“最大扣款”作保守下界；无法证明全段都能付款，就退回逐日。
// 拆建、人口变化必重算 bounds；建材/职位不因试探步长被提前扣掉。
export function updateBounds(c) {
  c.upper.fill(0);
  for(let k=0;k<P;k++) for(const [r,v] of payer[k]) c.upper[r]+=c.people[k]*v;
  const need=vec(P); let worstPower=0;
  for(let j=0;j<B;j++) {
    const b=configs[j], n=c.count[j];
    for(const [r,v] of b.modes[c.mode[j]].input) c.upper[r]+=v*seconds*n;
    need[pi.resident]+=n*b.res; for(const [k,v] of b.jobs) need[k]+=v*n;
    // 不指望专业替岗或冬季水电；保守界不能保证足额时，欠电/缺编归逐日处理。
    const factor=j===bi.hydro_power?0:j===bi.wind_power?0.5:1; worstPower+=b.power*n*factor;
  }
  c.hardRisk=worstPower>0 || need.some((v,k)=>v>c.people[k]);
  c.pop=sum(c.people);
}
export function canGroup(c,dt,w) {
  if(c.hardRisk || c.grace.some(v=>v>0)) return false;
  for(let r=0;r<R;r++) if(c.upper[r]*dt>c.stock[r]) return false;
  // 按固定优先级给两种布都估计上界会对没有棉衣的城误降频；逐档扣除可覆盖寒量。
  let cold=c.cold+c.pop*w.cold_per_person_per_day*dt;
  if (w.cold_per_person_per_day>0 && cold>0) {
    for(const [r,offset] of clothes) {
      const usable=Math.max(0,c.stock[r]-c.upper[r]*dt);
      if(cold<=usable*offset) return true;
      if(usable>0) return false; // 段内有库存耗尽/切换布种，逐日观察边界。
      // 当前无布但当段可能产布；仍按日，避免新产布在段末追溯抵寒。
      if(c.count[bi.weaver_home]+c.count[bi.weaving_mill]+c.count[bi.textile_bureau]>0) return false;
    }
  }
  return true;
}
export function pay(c,days) {
  let lost=0;
  // 多材料取能同时供养的人数最小值；先支付高阶，低阶只能看到剩余库存。
  for(let k=0;k<P;k++){
    const n=c.people[k]; let live=n;
    for(const [r,v] of payer[k]) live=Math.min(live,Math.floor((c.stock[r]+1e-12)/(v*days)));
    for(const [r,v] of payer[k]) c.stock[r]=Math.max(0,c.stock[r]-live*v*days);
    c.people[k]=live; lost+=n-live;
  }
  c.deaths+=lost; if(lost) updateBounds(c);
  return lost;
}
export function declare(c) {
  c.required.fill(0); c.dailyInput.fill(0); c.bonus.fill(0); c.available.set(c.people); c.staffed.fill(1);
  for(let j=0;j<B;j++){
    const b=configs[j], n=c.count[j];
    c.left[j]=b.res*n; c.required[pi.resident]+=c.left[j];
    for (const [k,v] of b.jobs) c.required[k]+=n*v;
    for (const [r,v] of b.modes[c.mode[j]].input) c.dailyInput[r]+=n*v*seconds;
  }
  // 专岗优先，水手不足时允许闲置渔民兼容；一人只能被一个建筑消费。
  for(let j=0;j<B;j++) for(const [k,v] of configs[j].jobs) {
    const need=v*c.count[j]; if(!need) continue;
    const own=Math.min(need,c.available[k]); c.available[k]-=own; let fill=own;
    if(k===pi.sailor && fill<need) {
      const fish=Math.min(need-fill,c.available[pi.fisherman]); c.available[pi.fisherman]-=fish; fill+=fish;
      c.required[k]-=fish; c.required[pi.fisherman]+=fish;
      if(j!==bi.merchant_ship) c.bonus[j]+=fish/v*(profs[pi.fisherman].effect_value-1);
    }
    c.staffed[j]=Math.min(c.staffed[j],fill/need);
  }
  for(const [k,j,mult] of replacements){
    const take=Math.min(c.available[k],c.left[j]); if(!take) continue;
    c.available[k]-=take; c.left[j]-=take; c.required[k]+=take; c.required[pi.resident]-=take;
    c.bonus[j]+=take/Math.max(1,configs[j].res)*(mult-1);
  }
  for(let k=0;k<P;k++){
    c.idle[k]=Math.max(0,c.people[k]-c.required[k]); c.shortage[k]=Math.max(0,c.required[k]-c.people[k]);
  }
  // 普通居民还有缺额时，各建筑剩余居民岗等比分享，不重复占用人数。
  const rr=Math.min(1,c.people[pi.resident]/Math.max(1,c.required[pi.resident]));
  if(rr<1) for(let j=0;j<B;j++) if(c.left[j]>0)
    c.staffed[j]=Math.min(c.staffed[j],1-(1-rr)*c.left[j]/(c.count[j]*configs[j].res));
}

// 保留“速率最后发生变化时”的真实存量、整数世界日：无事件的100次观察不会积累舍入。
// 不是把误差改报相对误差；负源、上下限、速率变化都会先延续到真实变更边界再换锚。
export function integral(anchor,stock,rate,k,cap,start,end,scale) {
  if(anchor.key!==rate) {anchor.key=rate; anchor.start=stock; anchor.day=start;}
  const t=(end-anchor.day)*scale;
  if(rate===0 && k>0) return clamp(anchor.start*Math.exp(-k*t),0,cap);
  return clamp(anchor.start+(k ? (rate/k-anchor.start)*-Math.expm1(-k*t):rate*t),0,cap);
}
export function status(c,start,dt,w,emission,healing,springs) {
  const n=c.pop, s=c.state;
  c.pollution=integral(c.polAnchor,c.pollution,emission,p.pollution_natural_decay_per_real_sec,p.pollution_stock_cap,start,start+dt,seconds);
  s[6]=Math.log1p(c.pollution/p.pollution_scale)/Math.log1p(p.pollution_stock_cap/p.pollution_scale);
  if(n*w.cold_per_person_per_day) {
    c.thawAnchor.key=NaN; c.cold+=n*w.cold_per_person_per_day*dt;
    for(const [r,offset] of clothes) {
      const take=Math.min(c.stock[r],c.cold/offset); c.stock[r]-=take; c.cold=Math.max(0,c.cold-take*offset);
    }
  } else c.cold=integral(c.thawAnchor,c.cold,0,p.cold_natural_thaw_per_game_day,Infinity,start,start+dt,1);
  s[5]=clamp(c.cold/Math.max(1,n*p.cold_reference_load_per_person),0,1);
  const pivot=p.disease_log_pivot_pop, m0=p.disease_growth_start_pop, e=p.disease_mid_power_exp;
  const m=n<=pivot ? Math.max(1,(n/m0)**e) : (pivot/m0)**e+p.disease_tail_log_coeff*Math.log(n/pivot);
  c.disease=Math.max(0,c.disease+(n/p.disease_base_pop_per_tier1*m*baseTreat*(1+p.disease_env_pollution_weight*s[6]+p.disease_env_cold_weight*s[5])-healing)*dt);
  const perCap=c.disease/Math.max(n,1); s[8]=perCap/(perCap+p.illness_half_saturation);
  s[0]=!n?0:n>p.prosperity_max_pop?p.prosperity_max_level:clamp(Math.ceil((p.prosperity_max_level-1)*Math.log1p(n/p.prosperity_pop_scale)/Math.log1p(p.prosperity_max_pop/p.prosperity_pop_scale)),1,p.prosperity_max_level-1);
  s[1]=clamp(1-p.happiness_pop_penalty_coeff*Math.log1p(Math.max(0,n-p.happiness_pop_start)/p.happiness_pop_start)+springs*p.hot_spring_unhappiness_reduce,p.happiness_min,p.happiness_max);
  s[2]=clamp(1-s[5]*p.health_cold_weight-s[6]*p.health_pollution_weight-s[8]*p.health_illness_weight,p.health_min,1);
  s[3]=clamp(1+(s[2]-1)*p.morale_health_weight+(s[1]-1)*p.morale_happiness_weight,p.morale_min,p.morale_max);
  const cv=n/p.congestion_pop_divisor, z=p.congestion_zero_threshold;
  s[4]=cv<=z?0:clamp(Math.ceil(100*Math.log(cv/z)/Math.log(p.congestion_full_threshold/z))/100,0,1);
  c.eff=s[7]=clamp(s[1]*p.work_eff_happiness_weight+s[2]*p.work_eff_health_weight,p.work_eff_min,p.work_eff_max);
}
const genOrder=configs.map((_,j)=>j).sort((a,b)=>+(configs[b].power<0)-+(configs[a].power<0));
const fallbackGrace=source.buildings.collapse_rules[1].grace_days_normal;
function step(c,start,dt,w) {
  pay(c,dt); declare(c);
  const aura=Math.min(eng.effect_cap,c.people[pi.civ_engineer]*eng.effect_value);
  let supply=0, emission=0, healing=0, collapse=-1;
  for(const j of genOrder) {
    const b=configs[j], n=c.count[j], m=b.modes[c.mode[j]], full=n*c.staffed[j];
    let active=full;
    // 发电机先于负载；投入取段初库存，当段产出最后统一入库，不能同段凭空互喂。
    if (b.power>0 && b.power*active>supply+1e-9) active=0;
    for (const [r,v] of m.input) if (c.stock[r]+1e-12 < v*active*dt*seconds) {active=0; break;}
    for (const [r,v] of m.input) c.stock[r]=Math.max(0,c.stock[r]-v*active*dt*seconds);
    const powerFactor=j===bi.hydro_power?w.hydro_power_mult:j===bi.wind_power?w.wind_power_mult:1;
    supply-=b.power*active*(b.power<0?powerFactor*(1+aura):1);
    c.live[j]=active; emission+=active*b.pollution; healing+=active*b.med;
    const deficient=n>0 && (c.staffed[j]<1 || (full>0 && active===0 && (b.upkeep_kind==='OPERATION' || (b.power>0 && supply<b.power*full))));
    c.grace[j]=deficient?c.grace[j]+dt:0;
    if(c.grace[j]>=(b.grace_days||fallbackGrace) && (collapse<0 || c.grace[j]>c.grace[collapse])) collapse=j;
  }
  const tax=1-Math.min(taxCap,c.live[bi.eco_purifier]*ecoTax), eff=c.eff;
  for(let j=0;j<B;j++){
    const b=configs[j], n=c.live[j]; if(!n) continue;
    const climate=j===bi.paddy?w.paddy_mult:j===bi.herb_garden?w.herb_mult:(j===bi.small_boat || j===bi.modern_boat)?w.boat_mult:1;
    const industrial=b.cat==='工业', commercial=b.cat==='商业';
    const strength=(n*(1+(industrial?aura:0))+c.bonus[j]*n/Math.max(1,c.count[j]))*eff*climate*(industrial||commercial?tax:1)*dt*seconds;
    for(const [r,v] of b.modes[c.mode[j]].output){ const out=strength*v; c.stock[r]+=out; c.gross[r]+=out; }
  }
  for(const [k,r,rate] of direct){ const out=c.people[k]*rate*dt*seconds; c.stock[r]+=out; c.gross[r]+=out; }
  status(c,start,dt,w,emission-c.live[bi.eco_purifier]*cleanRate,healing,c.live[bi.hot_spring]);
  if(collapse>=0){ c.count[collapse]--; c.grace[collapse]=0; c.collapses++; updateBounds(c); declare(c); }
  c.chunks++;
}
export function advanceCity(c,start,end,maxStep) {
  let t=start;
  while(t<end){
    const w=weather(c,t);
    let dt=Math.min(maxStep,end-t,seasonDays-t%seasonDays);
    if(dt>1 && !canGroup(c,dt,w)) { dt=1; c.guardDays++; }
    step(c,t,dt,w); t+=dt;
  }
}
