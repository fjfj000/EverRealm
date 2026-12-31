import assert from 'node:assert/strict';
import { nodes, params, source, vec } from './config.mjs';

const n = nodes.length, index = new Map(nodes.map((x,i)=>[x.id,i]));
const wp = params(source.world.world_map_params);
const graphs = [false,true].map(sea => {
  const adj = Array.from({length:n},()=>[]); let minRate = Infinity;
  for (const e of source.world.edges) {
    if (e.edge_kind==='SEA_LANE' && !sea) continue;
    const a=index.get(e.from_territory_id), b=index.get(e.to_territory_id);
    const cost = e.distance * wp[`road_cost_mult_${e.road_type.toLowerCase()}`] / wp.march_base_speed_per_day;
    assert(cost>0 && Number.isFinite(cost));
    const chord = Math.hypot(nodes[a].x-nodes[b].x,nodes[a].y-nodes[b].y);
    if (chord) minRate = Math.min(minRate,cost/chord);
    adj[a].push([b,cost]); if (e.is_bidirectional) adj[b].push([a,cost]);
  }
  // 用每条实际边的单位弦长最小时间保证可采纳；不假定地图坐标与道路距离同量纲。
  const h = nodes.map(a=>Float64Array.from(nodes,b=>Math.hypot(a.x-b.x,a.y-b.y)*minRate));
  adj.forEach(row=>row.sort((a,b)=>a[0]-b[0]));
  return {adj,h};
});
const earlier = (a,b) => a[0]<b[0] || (a[0]===b[0] && (a[1]<b[1] || (a[1]===b[1] && a[2]<b[2])));
function push(heap,v) {
  let i=heap.length; heap.push(v);
  while (i) { const j=(i-1)>>1; if (!earlier(v,heap[j])) break; heap[i]=heap[j]; i=j; }
  heap[i]=v;
}
function pop(heap) {
  const result=heap[0], last=heap.pop(); if (!heap.length) return result;
  let i=0;
  for (;;) {
    let j=i*2+1; if (j>=heap.length) break;
    if (j+1<heap.length && earlier(heap[j+1],heap[j])) ++j;
    if (!earlier(heap[j],last)) break;
    heap[i]=heap[j]; i=j;
  }
  heap[i]=last; return result;
}
export function route(a,b,sea) {
  const {adj,h}=graphs[+sea], g=vec(n).fill(Infinity), parent=new Int16Array(n).fill(-1);
  g[a]=0; const heap=[[h[a][b],0,a]];
  while (heap.length) {
    const [,time,u]=pop(heap); if (time!==g[u]) continue;
    if (u===b) {
      const path=[]; for (let k=b;k>=0;k=parent[k]) path.push(k);
      return {cost:time,path:path.reverse()};
    }
    for (const [v,w] of adj[u]) if (time+w<g[v]) {
      g[v]=time+w; parent[v]=u; push(heap,[g[v]+h[v][b],g[v],v]);
    }
  }
  throw new Error('地图不连通');
}
export function verifyAllPairs() {
  let max=0, pairs=0;
  // 独立 Floyd–Warshall 参考解只用于验证，不参与压测路线查询。
  for (const sea of [false,true]) {
    const graph=graphs[+sea].adj, dist=graph.map((row,i)=>{
      const d=vec(n).fill(Infinity); d[i]=0; for (const [j,w] of row) d[j]=Math.min(d[j],w); return d;
    });
    for (let k=0;k<n;k++) for(let i=0;i<n;i++) for(let j=0;j<n;j++)
      dist[i][j]=Math.min(dist[i][j],dist[i][k]+dist[k][j]);
    for(let i=0;i<n;i++) for(let j=i+1;j<n;j++) {
      const r=route(i,j,sea); assert.equal(r.path.at(0),i); assert.equal(r.path.at(-1),j);
      max=Math.max(max,Math.abs(r.cost-dist[i][j])); ++pairs;
    }
  }
  assert(max<1e-9); return {pairs,max};
}
