import { performance } from 'node:perf_hooks';
import { argv } from 'node:process';
import { near, nodes, numDays } from './config.mjs';
import { advance, newWorld, snapshot } from './world.mjs';

const seed=Number(argv[2]), step=Number(argv[3]), micro=argv[4]==='micro';
const mib=1024**2;
function memory() {
  const u=process.memoryUsage();
  return {rss_mib:u.rss/mib,heap_used_mib:u.heapUsed/mib,array_buffers_mib:u.arrayBuffers/mib,
    os_peak_rss_mib:process.resourceUsage().maxRSS/1024};
}
// 单进程单线程，一条连续时间线。预热与逐次输出快照不计时；进程 RSS 高水位包含此前输出的观测开销。
advance(newWorld(seed),60,step); global.gc();
const w=newWorld(seed), base=memory(), windows=[], samples=[];
if(micro){
  for(let t=0;t<800;t++){
    const start=performance.now(); advance(w,t+1,1); const ms=performance.now()-start;
    samples.push({day:t,kind:t%50===0?'day_13_routes':t%100===37?'day_13_arrivals':'ordinary_day',ms});
  }
  console.log(JSON.stringify({samples,peak:memory()}));
} else {
  let elapsedMs=0;
  for(const hours of [1,8,24]) {
    while(w.day<numDays(hours)){
      const from=w.day,end=Math.min(from+300,numDays(hours)),start=performance.now(); advance(w,end,step);
      const ms=performance.now()-start; elapsedMs+=ms;
      windows.push({from_day:from,to_day:end,elapsed_ms:ms,...memory()});
    }
    const counts={near_daily_calls:w.cities.slice(0,near).reduce((a,c)=>a+c.chunks,0),
      far_calls:w.cities.slice(near).reduce((a,c)=>a+c.chunks,0),guard_daily:w.cities.reduce((a,c)=>a+c.guardDays,0),
      market_entries_updated:w.priceUpdates,route_queries:w.routes,arrivals:w.arrivals,
      live_building_kinds_at_end:w.cities.reduce((a,c)=>a+c.live.filter(n=>n>0).length,0),
      city_count:nodes.length};
    console.log(JSON.stringify({step,hours,base,last:memory(),windows,elapsedMs,counts,snapshot:snapshot(w)}));
    windows.length=0;
  }
}
