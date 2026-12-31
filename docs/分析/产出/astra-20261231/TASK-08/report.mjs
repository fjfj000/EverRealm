import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { arch, cpus, platform, release } from 'node:os';
import { resolve } from 'node:path';
import { dir, documented, factions, goods, measured, measures, modeled, near, nodes, numDays, resourceIds, sha, snapshots, totals } from './config.mjs';
import { advance, newWorld, snapshot } from './world.mjs';

const root=resolve(dir,'tables');
const write=(k,data)=>writeFileSync(resolve(dir,k),data);
const f=(v,d=3)=>v.toFixed(d);
function csv(name,rows) {
  const keys=Object.keys(rows[0]), q=x=>`"${String(x??'').replaceAll('"','""')}"`;
  assert(rows.every(x=>x.evidence && x.assumption),`无证据标签: ${name}`);
  write(`tables/${name}.csv`,[keys.map(q).join(','),...rows.map(r=>keys.map(k=>q(r[k])).join(','))].join('\n')+'\n');
}
function quant(values,q) {
  const a=values.slice().sort((x,y)=>x-y), pos=(a.length-1)*q, lo=Math.floor(pos);
  return a[lo]+(a[Math.ceil(pos)]-a[lo])*(pos-lo);
}
function compare(base,next,initial) {
  const cities=[],resources=[],states=[];
  assert.deepEqual(next.pressure,base.pressure);
  for(const key of ['day','routes','arrivals','impulses','route_cost','event_hash']) assert.equal(next[key],base[key]);
  // 同一种商品内作比较，不将 1 食物与 1 科学相加当作经济价值；不用巨大期初储备稀释库存误差。
  for(let r=0;r<resourceIds.length;r++){
    let gross0=0,gross1=0,absGross=0,absStock=0,turnover=0,maxLocalGross=0;
    for(let i=near;i<nodes.length;i++){
      const a=base.cities[i], b=next.cities[i]; gross0+=a.gross[r];gross1+=b.gross[r];
      absGross+=Math.abs(b.gross[r]-a.gross[r]); absStock+=Math.abs(b.stock[r]-a.stock[r]);
      if(a.gross[r]>0) maxLocalGross=Math.max(maxLocalGross,100*Math.abs(b.gross[r]-a.gross[r])/a.gross[r]);
      // 参照交易量 = 总产出 + 总扣款，木材到货的外源量另加；避免把净额跨零除作百分比。
      const incoming=resourceIds[r]==='wood'?250*arrivalCount(i,base.day):0;
      const spent=initial.cities[i].stock[r]+a.gross[r]+incoming-a.stock[r];
      turnover+=a.gross[r]+Math.max(0,spent);
    }
    resources.push({resource:resourceIds[r],daily_gross:gross0,lod_gross:gross1,abs_gross_error:absGross,
      gross_error_pct:gross0?100*absGross/gross0:null,max_city_gross_pct:maxLocalGross,abs_end_stock_error:absStock,
      daily_turnover:turnover,stock_error_pct_turnover:turnover?100*absStock/turnover:null});
  }
  for(let k=0;k<measures.length;k++)
    states.push({status:measures[k],max_abs_error:Math.max(...base.cities.slice(near).map((a,i)=>Math.abs(a.state[k]-next.cities[i+near].state[k])))});
  for(let i=0;i<nodes.length;i++) {
    const a=base.cities[i],b=next.cities[i]; if(i<near) assert.deepEqual(a,b);
    assert(a.stock.every(x=>Number.isFinite(x)&&x>=-1e-8)); assert(b.stock.every(x=>Number.isFinite(x)&&x>=-1e-8));
    assert(b.state.every(Number.isFinite)); assert(b.people.every(x=>Number.isSafeInteger(x)&&x>=0));
    const errors=b.stock.map((x,r)=>Math.abs(x-a.stock[r])), worst=Math.max(...errors);
    cities.push({territory:a.id,faction:a.faction+1,lod:i<near?'near':'far',daily_population:a.pop,lod_population:b.pop,
      daily_deaths:a.dead,lod_deaths:b.dead,daily_collapses:a.collapsed,lod_collapses:b.collapsed,
      max_stock_abs:worst,stock_resource:resourceIds[errors.indexOf(worst)]});
  }
  const worst=resources.reduce((a,b)=>(b.max_city_gross_pct>a.max_city_gross_pct?b:a));
  const wstock=resources.reduce((a,b)=>((b.stock_error_pct_turnover||0)>(a.stock_error_pct_turnover||0)?b:a));
  return {cities,resources,states,key:{worst_city_resource_gross_pct:worst.max_city_gross_pct,worst_gross_resource:worst.resource,
    max_resource_aggregate_gross_pct:Math.max(...resources.map(x=>x.gross_error_pct||0)),
    max_resource_stock_pct_of_turnover:wstock.stock_error_pct_turnover||0,worst_stock_resource:wstock.resource,
    max_population_difference:Math.max(...cities.map(x=>Math.abs(x.lod_population-x.daily_population))),
    max_abs_status_difference:Math.max(...states.map(x=>x.max_abs_error)),near_snapshot_exact:true,market_all_exact:true,
    hard_event_trace_matches:true}};
}
function arrivalCount(i,end) {
  const f=Math.floor(i/10), slot=i%10;
  const first=(slot-f%10+10)%10*100+37;
  return end<=first?0:1+Math.floor((end-1-first)/1000);
}
const dense='同一固定种子；13×10城，10近景/120远景，按事件切段的稠密供给负载。';
const economyNote='同城同资源对逐日参照；逐城绝对差后汇总。百分比相对产出或双向吞吐，不除以开局储备。';

function warmedWindows(seed) {
  const rows=[], base=newWorld(seed);
  for(const start of [30,100,300,399,800]){
    advance(base,start,1);
    // 从完全相同的已逐日结算存档分叉；只比较随后30日的新增产出，不拿既有产出稀释。
    const ref=structuredClone(base); advance(ref,start+30,1);
    for(const step of [7,14,30]){
      const trial=structuredClone(base); advance(trial,start+30,step);
      let pct=0,resource='',city='';
      for(let i=near;i<nodes.length;i++) for(let r=0;r<resourceIds.length;r++){
        const baseline=ref.cities[i].gross[r]-base.cities[i].gross[r]; if(baseline<=0) continue;
        const e=100*Math.abs(trial.cities[i].gross[r]-ref.cities[i].gross[r])/baseline;
        if(e>pct){pct=e;resource=resourceIds[r];city=nodes[i].id;}
      }
      rows.push({step_days:step,from_day:start,to_day:start+30,worst_local_output_pct:pct,city,resource,
        evidence:measured,assumption:'相同已逐日预热的全图存档分叉，只看随后30日新增产出；含换季、冬季与37日硬事件附近窗口。'});
    }
  }
  return rows;
}

export function report({seed,edges,replay,micro,all}) {
  mkdirSync(root,{recursive:true});
  const initial=snapshot(newWorld(seed)), timing=[],windows=[],cityRows=[],resourceRows=[],statusRows=[],curve=[],digests=[];
  const microSummary=['ordinary_day','day_13_routes','day_13_arrivals'].map(kind=>{
    const v=micro.samples.filter(x=>x.kind===kind).map(x=>x.ms);
    return {kind,n:v.length,p10_ms:quant(v,.1),p50_ms:quant(v,.5),p90_ms:quant(v,.9),p99_ms:quant(v,.99),
      p50_ms_amortized_per_city:quant(v,.5)/nodes.length,evidence:measured,assumption:'800连续日中按事件互斥分组；包含13×33压力。每城为世界耗时÷130，不是独立单城延迟。'};
  });
  const tag=(rows,step,day,assumption)=>rows.map(x=>({step_days:step,day,...x,evidence:measured,assumption}));
  function recordDiff(base,state,step,includeDetails) {
    const cmp=compare(base,state,initial), day=base.day;
    curve.push(...tag([cmp.key],step,day,economyNote));
    if(includeDetails){
      cityRows.push(...tag(cmp.cities,step,day,economyNote));resourceRows.push(...tag(cmp.resources,step,day,economyNote));
      statusRows.push(...tag(cmp.states,step,day,economyNote));
    }
  }
  for(const run of all) {
    const base=all.find(x=>x.step===1 && x.hours===run.hours);
    assert.equal(run.snapshot.day,numDays(run.hours)); assert.equal(run.counts.near_daily_calls,near*run.snapshot.day);
    assert.equal(run.snapshot.routes,Math.ceil(run.snapshot.day/50)*factions);
    assert.equal(run.snapshot.impulses,Math.ceil((run.snapshot.day-37)/100)*factions);
    for(const c of run.snapshot.cities) assert.equal(c.pop+c.dead,initial.cities.find(y=>y.id===c.id).pop);
    windows.push(...tag(run.windows,run.step,run.snapshot.day,'连续300日短窗；不含输出、启动和预热。RSS为进程累计高水位。'));
    const prefix=windows.filter(v=>v.step_days===run.step);
    const msPerDay=prefix.map(x=>x.elapsed_ms/(x.to_day-x.from_day));
    timing.push({hours:run.hours,days:run.snapshot.day,far_step:run.step,elapsed_s:run.elapsedMs/1000,
      speedup:base.elapsedMs/run.elapsedMs,world_ms_per_day:run.elapsedMs/run.snapshot.day,
      window_p10_ms_per_day:quant(msPerDay,.1),window_p90_ms_per_day:quant(msPerDay,.9),
      rss_peak_mib:run.last.os_peak_rss_mib,heap_sample_max_mib:Math.max(run.base.heap_used_mib,...prefix.map(v=>v.heap_used_mib)),
      ...run.counts,evidence:measured,assumption:`${dense}单线程端到端，计时不含初始化/IO；1/8/24h为同一进程前缀，不是独立重复。`});
    digests.push({hours:run.hours,step:run.step,sha256:sha(JSON.stringify(run.snapshot)),evidence:measured,assumption:'全城库存/累计产出/人数/状态/建筑和全势力压力/事件终态；哈希不含计时、日期和主机。'});
    recordDiff(base.snapshot,run.snapshot,run.step,true);
  }
  // 冷启动效率反馈的偏差在长窗容易被稀释；独立重放到短时终点，观察不切碎原长窗。
  for(const day of [7,30,100]) {
    const b=newWorld(seed); advance(b,day,1); const base=snapshot(b);
    for(const step of [1,7,14,30]){
      const w=newWorld(seed); advance(w,day,step); recordDiff(base,snapshot(w),step,false);
    }
  }
  const warmed=warmedWindows(seed);
  const candidates=[7,14,30].map((step,i)=>{
    const long=timing.find(x=>x.far_step===step && x.hours===24);
    const outcomes=curve.filter(x=>x.step_days===step);
    return {option_id:['OPT_CONSERVATIVE','OPT_BALANCED','OPT_AGGRESSIVE'][i],label:['保守','均衡','吞吐优先'][i],
      params:{near_days:1,far_max_days:step},key_outcomes:{elapsed_24h_s:long.elapsed_s,speedup_24h:long.speedup,peak_rss_mib:long.rss_peak_mib,
        worst_local_output_pct_all_checkpoints:Math.max(...outcomes.map(x=>x.worst_city_resource_gross_pct)),
        worst_warmed_30day_increment_pct:Math.max(...warmed.filter(x=>x.step_days===step).map(x=>x.worst_local_output_pct)),
        worst_local_output_pct_24h:outcomes.find(x=>x.day===numDays(24)).worst_city_resource_gross_pct,
        horizons:timing.filter(x=>x.far_step===step).map(x=>({hours:x.hours,elapsed_s:x.elapsed_s,speedup:x.speedup}))},
      evidence:measured,assumption:`远景最大${step}日而非硬凑；实际遇库存/季节/外部事件先截断。`};
  });
  const assumptions=[
    `${dense}130个节点及每个ID来自地图/层级；按ID排序后每10城并为1个假设势力，首10城近景。初始史实数据是130城130势力，13×10是合并后压测情景。`,
    '3个官方预设取各自数量/开关、每城每种补至至少1座，受单城数量上限约束；按全负载补核电、按居民/专岗位需求补足人口。密度负载不是可建存档，不验证互斥政策、培训进度、住房演化或真实建设路径。',
    '期初食物10亿、其余INVENTORY每种1000万，其他域初始0；目的为持续测满负载，非资源平衡建议。库存逐城隔离，科学/文化计作生产地流量，不推进势力政策或研究；信仰只记本地产出贡献。',
    '基准结算：民用15群按rank降序、多料取整扣款，剩余不足死亡；按当前建筑含开关重算居民/专岗/闲置/日耗。专岗先分、普通可替换岗位按优先级，水手先占专岗、短缺借渔民；不模拟军官、驻军、训练队列和所有向下兼容组合。',
    '发电机先跑，有电逐类型供负载；建筑类型不足整份原料时该类停机。建筑投入取段初，产出用段初效率，段末统一环境更新。缺编/欠电/欠运作按宽限，冲突取最长欠供、同长按目录；不是游戏低阶随机坍塌全文实现。',
    '真实12格季天矩阵确定性交替，衣物可按经济库存小数消耗；治疗、污染净化、季节、电力、工程师、职业直接产出及替岗参与。幸福度额外短缺/节庆/奢侈/政策/特色项置0，温泉用配置增量并受幸福总上限；未模拟事件死亡或特殊建筑全部文本钩子。',
    '市场每势力各存33项有符号压力，衰减按各品半衰期；区间每50日每势力1次A*（含0），每100日的第37日每势力1笔到货+配方切换及1项压力脉冲，季界100日。脉冲/250木材是已排入队列的外源测试输入，非完整市场交易/在途模拟。行军采用标准速度、静态道路倍率、陆路或全海开放，所有通行权假定允许，不模拟侦查、ZoC与动态战争。',
    '恒速连续量保留变率锚点和整数日，解析至观察日；污染、回暖、429项市场压力及恒供人口断言严格绝对差<1e-9。不能将算子一致性外推到冻结效率、离散死亡/扣款或整套经济。',
    '仅有把握整个窗口足额支付、无缺编/欠电/宽限且不跨外部硬事件时才合并远景；无法证明则每日重算。新战争/任务/易主、训练完成、阈值触发命令若接入，必须进边界队列或退回逐日；本基准不实现这些系统。',
    '固定seed产生确定性场景，无Monte Carlo；6个离线经济核对点为7/30/100/1800/14400/43200日。单机Node单线程实测，800个单日样本和每模式144段300日观测，非独立同分布实验；不用虚构置信区间或跨机器毫秒保证。',
    '进程RSS峰值取OS累计maxRSS（KiB），含Node/V8、先期预热、静态图和先前检查点输出；JS heap仅窗口采样最大值，非堆高水位。各方案独立进程，父进程整理表、初始化、UI渲染、持久化、GC启动与存档IO不计入推进耗时，正常GC停顿计入。'
  ];
  const red=[
    {severity:'P1',metric:'short_window_economic_error',observed:candidates.at(-1).key_outcomes.worst_local_output_pct_all_checkpoints,target_range:[0,1],
      note:'取样中最大单城单资源累计产出偏差。1%是示例误差预算，不是项目SLA；短期冷启动不应只看24h摊薄值。',evidence:measured,assumption:economyNote},
    {severity:'P1',metric:'daily_catchup_24h_seconds',observed:timing.find(x=>x.hours===24&&x.far_step===1).elapsed_s,target_range:null,
      note:'这段耗时若直接阻塞主线程会影响交互；需分帧调度/另测目标设备。未设跨设备毫秒承诺。',evidence:measured,assumption:dense},
    {severity:'P1',metric:'collapse_on_operation_shortage_day',observed:configsGrace(),target_range:[60,60],
      note:'禁止把职业减员、生产停机、运作宽限和到货统一为段末净额。',evidence:measured,assumption:'无燃料核电站：59日仍在，第60日末移除。'},
  ];
  function configsGrace(){assert(edges.some(x=>x.test==='grace_nuclear_power'&&x.observed===0));return 60;}
  const host={cpu:cpus()[0]?.model || '基准进程未获CPU型号',arch:arch(),os:platform(),kernel:release(),node:process.version,v8:process.versions.v8,
    worker_flags:['--single-threaded','--expose-gc'],clock:'performance.now()',parallel_workers:0};
  const sources={...totals,files:snapshots};
  const scripts=['benchmark.mjs','config.mjs','routes.mjs','economy.mjs','world.mjs','checks.mjs','worker.mjs','report.mjs','verify.mjs','reproduce.sh'];
  const metrics={task_id:'TASK-08',generated_at:new Date().toISOString(),seed,sample_size:micro.samples.length,
    sample_units:{one_day_observations:800,paired_modes:4,full_24h_trajectories:4,windows_per_mode:144,window_days:300,monte_carlo:false},
    source_snapshots:sources,benchmark_sha256:Object.fromEntries(scripts.map(k=>[k,sha(readFileSync(resolve(dir,k)))])),host,assumptions,red_flags:red,
    sweeps:[{param_name:'far_lod_days',values:[1,7,14,30],results:timing},{param_name:'economic_error_at_day',values:[7,30,100,1800,14400,43200],results:curve},{param_name:'warmed_30day_increment_at_start_day',values:[30,100,300,399,800],results:warmed}],
    candidate_options:candidates,microbenchmark:microSummary,boundary_tests:edges,replay:{seed,step:14,days:101,sha256:replay,evidence:measured,assumption:'独立创建两个世界同种子同输入重放比对。'},numeric_fingerprints:digests,
    tables:{offline:'offline.csv',raw_windows:'windows.csv',raw_one_day:'single_day.csv',single_day_percentiles:'single_day_stats.csv',economy_by_resource:'resources.csv',city_outcomes:'cities.csv',status_error:'status.csv',economic_error_scan:'accuracy.csv',warmed_windows:'warmed_windows.csv',tests:'boundaries.csv',fingerprints:'fingerprints.csv'},
    scope_note:{evidence:documented,assumption:'配置与几何真实、AI行为/负载构造；原型不调用Cocos引擎。',counts:totals}};
  csv('offline',timing);csv('windows',windows);csv('single_day',micro.samples.map(x=>({...x,evidence:measured,assumption:'同一800日连续逐日推进；无输出与预热耗时。'})));
  csv('single_day_stats',microSummary);csv('accuracy',curve);csv('resources',resourceRows);csv('cities',cityRows);csv('status',statusRows);csv('boundaries',edges);csv('fingerprints',digests);csv('warmed_windows',warmed);
  write('metrics.json',JSON.stringify(metrics,null,2)+'\n');
  const same=timing.filter(x=>x.far_step===1),ordinary=microSummary[0],burst=microSummary[1];
  const hcols=timing.filter(x=>x.hours===24), t02=edges.filter(x=>x.test.startsWith('T02_')), a=edges.at(-1);
  const rec=candidates.filter(x=>x.key_outcomes.worst_local_output_pct_all_checkpoints<=1);
  const warmRec=candidates.filter(x=>x.key_outcomes.worst_warmed_30day_increment_pct<=1);
  const advice=(rec.length?`在示例 1% 误差预算内，实测通过的远景上限为 ${rec.map(x=>x.params.far_max_days).join('、')} 日；不要把未实测的中间步长视为逐档验收。`:'若要求所有冷启动短窗的单城单资源产出误差 ≤1%，本次三档均不能无条件启用；冷启动保留逐日。')+
    ` 对已逐日预热的 5 个存档，另比随后 30 日**增量**：7/14/30 日最坏误差 ${candidates.map(x=>f(x.key_outcomes.worst_warmed_30day_increment_pct,3)+'%').join(' / ')}。`+
    (warmRec.length?`在该额外样本内可候选 ${warmRec.map(x=>x.params.far_max_days).join('、')} 日上限。`:'在这些预热样本内，严格 1% 预算仍应逐日。');
  write('summary.md',`# TASK-08｜130 城离线补算实测\n\n[实测脚本] ${host.cpu} / ${host.arch}，${host.os} ${host.kernel}，Node ${host.node}。四个独立单线程进程分别真实推进至 43,200 游戏日；下面的 1 / 8 / 24 真实小时是同一轨迹的前缀，均非外推。**10 座近景城始终逐日；只有 120 座远景城可以合段。**\n\n`+
    `|远景最大步长|1h / 8h / 24h 推进耗时（秒）|24h 加速|24h RSS 峰值（MiB）|7日至24h各检查点中最坏单城单资源产出相对差|\\n|---|---:|---:|---:|---:|\\n`.replaceAll('\\n','\n')+
    [1,7,14,30].map((step,i)=>`|${step} 日${step===1?'（不合并）':''}|${timing.filter(x=>x.far_step===step).map(x=>f(x.elapsed_s,2)).join(' / ')}|${f(hcols[i].speedup,2)}×|${f(hcols[i].rss_peak_mib,1)}|${i?f(candidates[i-1].key_outcomes.worst_local_output_pct_all_checkpoints,3):'0'}%|`).join('\n')+
    `\n\n[实测脚本] 普通全图日 P10 / P50 / P90 = ${[ordinary.p10_ms,ordinary.p50_ms,ordinary.p90_ms].map(v=>f(v)).join(' / ')} ms；P50 摊到每城 ${f(ordinary.p50_ms_amortized_per_city,4)} ms。含同日 13 次 A* 的全图日 P50 ${f(burst.p50_ms)} ms / 130 城（${f(burst.p50_ms_amortized_per_city,4)} ms/城，${burst.n} 日）。不要把摊销耗时当成单独测一座城。原始 800 日与所有 300 日短窗见 \`tables/\`。\n\n`+
    `**LOD 取舍。** [模型推演] ${advice} 在不敏感的远方 AI 允许更大显示偏差时可比较 14/30 日吞吐；人口、库存紧张、生产停机、宽限、到货和玩家可见交互应按硬事件切分，必要时立即回逐日。[实测脚本] 7/14/30 日在 24h 的最坏单城单资源累计产出偏差分别为 ${candidates.map(x=>f(x.key_outcomes.worst_local_output_pct_24h,4)+'%').join(' / ')}；近景终态、全势力压力和硬事件轨迹各检查点完全匹配。产出按同城同资源比较，另有各资源库存绝对差/吞吐归一化误差，不以巨额期初库存淡化误差。\n\n`+
    `**硬边界。** [实测脚本] ${t02.length} 项整段 vs 100 分段核对（污染原始单位、回暖、13×33 压力、恒供人口）最大绝对差 ${Math.max(...t02.map(x=>x.observed))}，阈值严格 <1e-9。无变率时保留同一积分锚点；不是反复串接 double 衰减的精度保证。A* 在纯陆/全海两图共 16,770 对，与独立 Floyd 解最大差 ${a.observed.toExponential(2)} 游戏日。断金科学家直死、舍低保高、缺粮第三日减员、生产缺料不坍塌、核电59/60日、37日到货、零/10万/100万人口均有独立断言。\n\n`+
    `**红灯与不覆盖。** [实测脚本] 逐日 24h=${f(same.at(-1).elapsed_s,2)} 秒，不宜一次长时间阻塞交互。RSS 是 Node 进程实测高水位，含运行时和诊断；不是 JS 堆精确峰值。计时、RSS 与生成时间不会跨机器确定。 [模型推演] 三阶段真实预设叠加每城 125 种建筑、补电/补编、富库存是稠密压力情景；13 势力×10 城是模型所有权，不是 130 独立势力的开局。未运行 Cocos/浏览器、渲染、存档、全量 AI/交易/战争、电网调度、真实政策组合或各型号设备，结果不构成上线 SLA。\n\n`+
    `复现：任意 cwd 直接运行本目录 \`reproduce.sh\`（Node 20+，不装包）；开头输出各输入 SHA。业务回放指纹与墙钟分开；\`metrics.json\` 含证据、假设、3 候选及完整统计，\`tables/accuracy.csv\`、\`resources.csv\`、\`boundaries.csv\` 支持决策复核。\n`);
  assert.equal(curve.length,24); assert.equal(timing.length,12); assert.equal(windows.length,576); assert.equal(candidates.length,3);
  console.log('验证通过，已生成 TASK-08 数据包。');
}
