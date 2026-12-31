import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { resolve } from 'node:path';
import { dir, sha, snapshots, totals } from './config.mjs';
import { checks } from './checks.mjs';
import { report } from './report.mjs';
import { advance, newWorld, snapshot } from './world.mjs';

const args=process.argv.slice(2);
assert(args.length===2 && args[0]==='--seed' && /^\d+$/.test(args[1]),'必须指定 --seed 非负整数');
const seed=Number(args[1]); assert(Number.isSafeInteger(seed) && seed<=0xffffffff);
console.log(JSON.stringify({seed,source_snapshots:snapshots,...totals},null,2));
const edges=checks(seed);
const digest=(days,step)=>{const w=newWorld(seed);advance(w,days,step);return sha(JSON.stringify(snapshot(w)));};
const replay=digest(101,14); assert.equal(digest(101,14),replay);
// 顺序运行不同方案，各自独立 Node 新进程，禁止并行争核；计时与 RSS 均来自子进程内部。
function run(step,...extra) {
  const proc=spawnSync(process.execPath,['--single-threaded','--expose-gc',resolve(dir,'worker.mjs'),String(seed),String(step),...extra],
    {encoding:'utf8',maxBuffer:24*1024*1024});
  if(proc.error) throw proc.error;
  assert.equal(proc.status,0,proc.stderr || `worker signal ${proc.signal}`);
  return proc.stdout.trim().split('\n').map(line=>JSON.parse(line));
}
const micro=run(1,'micro')[0], all=[];
for(const step of [1,7,14,30]){
  console.log(`开始远景上限 ${step} 日；近景始终逐日`);
  const result=run(step); all.push(...result);
  console.log(result.map(x=>`${x.hours}h: ${(x.elapsedMs/1000).toFixed(3)}s`).join(' / '));
}
report({seed,edges,replay,micro,all});
