"""交付包独立验收：从 CSV 反查源图最短耗时、归属分母、真实边路、整数和临界价格。"""
import csv
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]


def rows(stage, name):
    with (stage/"tables"/(name+".csv")).open(encoding="utf-8",newline="") as f:
        yield from csv.DictReader(f)


def certify_graph(stage):
    spec=json.loads((ROOT/"docs/设定/世界/输入/world_map.json").read_bytes())
    params={r["id"]:r["value"] for r in spec["world_map_params"]}
    nodes={r["id"]:r for r in spec["nodes"]}
    edges={r["id"]:r for r in spec["edges"]}
    index={k:i for i,k in enumerate(sorted(nodes))}
    n=len(index)
    count=0
    for mode in ("land","sea_enabled"):
        # Floyd–Warshall 与生成器的多源 Dijkstra 独立，对每一对检查所有可能中继。
        dist=[[math.inf]*n for _ in range(n)]
        for i in range(n):
            dist[i][i]=0.
        for e in edges.values():
            if mode=="land" and e["edge_kind"]=="SEA_LANE":
                continue
            i,j=index[e["from_territory_id"]],index[e["to_territory_id"]]
            dist[i][j]=dist[j][i]=e["distance"]*params["road_cost_mult_"+e["road_type"].lower()]/params["convoy_base_speed_per_day"]
        for k,rk in enumerate(dist):
            for ri in dist:
                ik=ri[k]
                if math.isfinite(ik):
                    for j,kj in enumerate(rk):
                        if ik+kj<ri[j]:
                            ri[j]=ik+kj
        seen=set()
        for r in rows(stage,"paths"):
            if r["network"]!=mode:
                continue
            a,b=r["a"],r["b"]
            assert a<b and (a,b) not in seen
            seen.add((a,b))
            u=a
            days=0.
            ids=r["edge_ids"].split("|")
            for eid in ids:
                e=edges[eid]
                assert mode=="sea_enabled" or e["edge_kind"]!="SEA_LANE"
                v,w=e["from_territory_id"],e["to_territory_id"]
                assert u in (v,w)
                u=w if u==v else v
                days+=e["distance"]*params["road_cost_mult_"+e["road_type"].lower()]/params["convoy_base_speed_per_day"]
            assert u==b and len(ids)==int(r["hops"])
            assert abs(days-dist[index[a]][index[b]])<1e-9
            assert abs(days-sum(float(v) for col,v in r.items() if col.endswith("_base_days")))<1e-9
            for side,node in (("a",a),("b",b)):
                assert nodes[node]["county_id"]==r["county_"+side]
                assert nodes[node]["prefecture_id"]==r["pref_"+side]
        assert len(seen)==n*(n-1)//2
        count+=len(seen)
    return count


def verify(stage):
    m=json.loads((stage/"metrics.json").read_bytes())
    assert m["task_id"]=="TASK-06" and len(m["candidate_options"])>=3
    for path,sha in m["source_snapshots"]["source_sha256"].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==sha
    for name,meta in m["tables"].items():
        assert hashlib.sha256((stage/meta["path"]).read_bytes()).hexdigest()==meta["sha256"]
        assert sum(1 for r in rows(stage,name) if r["evidence"] in {"[实测脚本]","[文档记载]","[模型推演]"})==meta["rows"]
    total=certify_graph(stage)
    for r in rows(stage,"retention_heatmap"):
        for x in ("min","p10","p50","p90","max","mean"):
            a,b=float(r["delivered_1000_"+x]),float(r["continuous_"+x])
            assert -.000000001<=b-a<=.001000001
        if r["axis"]=="all":
            assert int(r["n"])==8385
    for r in rows(stage,"three_way_by_hop"):
        count,off,off_both=(int(r[x]) for x in ("pairs","remote_costlier_than_market_pairs","remote_not_cheapest_pairs"))
        assert 0<=off<=off_both<=count
        # 组内按留存率升序；下中位路径若远购严格较贵，过半或恰半必须在预算阈值下方。
        assert (float(r["remote_gold"])>float(r["local_market_gold"])) == (off>(count-1)//2)
    for r in rows(stage,"deadline_three_way"):
        assert int(r["remote_on_time_and_not_costlier"])<=int(r["on_time_remote_pairs"])<=int(r["total_pairs"])
        if r["self_days"]:
            assert float(r["self_days"])<=float(r["deadline_game_days"])+1e-10
    assert len({r["building"] for r in rows(stage,"building_audit_125")})==125
    assert len({r["profession"] for r in rows(stage,"professions_15")})==15
    print(f"验收通过：Floyd 独立校验 {total:,} 条全对最短路径；{len(m['tables'])} 张表哈希、分母、证据与订单临界一致。")


def digest():
    m=json.loads((HERE/"metrics.json").read_bytes())
    del m["generated_at"]  # 每次生成的真实 UTC 时间不同，不是模拟结果。
    return (hashlib.sha256(json.dumps(m,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
            hashlib.sha256((HERE/"summary.md").read_bytes()).hexdigest())


if __name__=="__main__":
    if sys.argv[1:]==["--rerun"]:
        before=digest()
        subprocess.run(["bash",str(HERE/"reproduce.sh")],cwd="/",check=True,
                       env=os.environ | {"PYTHONHASHSEED":"117"})
        assert before==digest(), "相同输入复算得到不同数值/表摘要"
        print("复跑一致：全量指标（不含生成时间）、所有 CSV 和报告完全一致。")
    else:
        verify(Path(sys.argv[1]) if len(sys.argv)>1 else HERE)
