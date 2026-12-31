import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { dir, near, numDays, sha, snapshots } from './config.mjs';
import { advance, newWorld, snapshot } from './world.mjs';

// 独立检查已落盘的交付包；再跑确定性经济指纹，不对本机或跨机器的计时作相等断言。
const text=name=>readFileSync(resolve(dir,name),'utf8');
const m=JSON.parse(text('metrics.json'));
assert.equal(m.task_id,'TASK-08'); assert.equal(m.seed,20261231);
assert.deepEqual(m.source_snapshots.files,snapshots);
for(const [file,hash] of Object.entries(m.benchmark_sha256)) assert.equal(sha(readFileSync(resolve(dir,file))),hash,file);
assert.equal(m.candidate_options.length,3); assert.equal(m.numeric_fingerprints.length,12);
assert.equal(m.sample_size,800); assert(m.assumptions.length>=8 && m.red_flags.length>=1);
const t=m.sweeps.find(x=>x.param_name==='far_lod_days').results;
for(const step of [1,7,14,30]){
  let prev=0;
  for(const hours of [1,8,24]){
    const x=t.find(row=>row.far_step===step&&row.hours===hours);
    assert(x.evidence==='[实测脚本]'&&x.assumption); assert(x.elapsed_s>prev && x.rss_peak_mib>0);
    assert.equal(x.days,numDays(hours)); assert.equal(x.near_daily_calls,near*x.days);
    assert(x.live_building_kinds_at_end>0 && x.live_building_kinds_at_end<=130*125);
    if(hours===1) assert.equal(x.live_building_kinds_at_end,130*125);
    assert.equal(x.route_queries,13*Math.ceil(x.days/50)); prev=x.elapsed_s;
  }
}
for(const test of m.boundary_tests.filter(x=>x.test.startsWith('T02_'))) assert(test.observed<1e-9);
const counts={offline:12,windows:576,single_day:800,single_day_stats:3,accuracy:24,warmed_windows:15,
  resources:12*44,cities:12*130,status:12*9,boundaries:m.boundary_tests.length,fingerprints:12};
for(const [name,n] of Object.entries(counts)) {
  const [header,...lines]=text(`tables/${name}.csv`).trimEnd().split('\n');
  assert(header.includes('"evidence"')&&header.includes('"assumption"')); assert.equal(lines.length,n,name);
  assert(lines.every(line=>line.includes('[实测脚本]')),name);
}
const world=newWorld(m.seed); advance(world,m.replay.days,m.replay.step);
assert.equal(sha(JSON.stringify(snapshot(world))),m.replay.sha256);
// 对独立进程的1h终点也复核一次；与正在复现的 timing 无关，不写回/修饰结果。
const h=newWorld(m.seed);
for(let d=300;d<=numDays(1);d+=300) advance(h,d,14);
assert.equal(sha(JSON.stringify(snapshot(h))),m.numeric_fingerprints.find(x=>x.hours===1&&x.step===14).sha256);
console.log(`验收通过：12 个端到端点、${m.boundary_tests.length} 项边界、11 张 CSV、101/1800 日回放指纹；不对计时断言相等。`);
