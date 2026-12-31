"""从磁盘独立核验交接物的覆盖、产耗守恒、单料瓶颈和全表科学工时。"""
import csv
import hashlib
import itertools
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close(a,b):
    return math.isclose(float(a),float(b),rel_tol=1e-9,abs_tol=1e-8)


def main():
    m=json.loads((HERE/"metrics.json").read_text(encoding="utf-8"))
    assert m["task_id"]=="TASK-01" and len(m["candidate_options"])==3 and m["sample_size"]==729
    for path,h in m["source_snapshots"]["sha256"].items():
        assert digest(ROOT/path)==h,path
    for path,h in m["model_file_sha256"].items():
        assert digest(HERE/path)==h,path
    data={}
    for name,p in m["tables"].items():
        file=HERE/p["path"]
        assert digest(file)==p["sha256"]
        with file.open(encoding="utf-8",newline="") as stream:
            data[name]=list(csv.DictReader(stream))
        assert len(data[name])==p["rows"] and all(row["evidence"] in m["evidence_types"] for row in data[name])
    assert len({(r["grid_id"]) for r in data["fit_grid"]})==729
    def src(path):
        return json.loads((ROOT/path).read_text(encoding="utf-8"))
    resources={r["id"] for r in src("docs/设定/资源/输入/resources.json")["resources"]}
    techs={r["id"]:r for r in src("docs/科技/输入/tech_tree.json")["techs"]}
    buildings={r["id"]:r for r in src("docs/设定/建筑/输入/buildings.json")["buildings"]}
    opts={o["option_id"] for o in m["candidate_options"]}
    bonuses=("1","1.6","2.4")
    cities=("1","3","6","15","25")
    eras=[f"T{i}" for i in range(7)]
    matrix=set(itertools.product(opts,bonuses,cities,eras))
    data_keys=defaultdict(set)
    for row in data["resource_rates"]:
        key=tuple(row[k] for k in ("option","bonus","cities","era"))
        r=row["resource"]
        assert r not in data_keys[key]
        data_keys[key].add(r)
        assert close(row["local_net"],float(row["local_gross"])-float(row["local_building_input"])-float(row["local_job_upkeep"]))
        assert close(row["faction_sum_not_transferable"],float(row["local_net"])*int(row["cities"]))
        if r=="power":
            assert row["unit"]=="W"
        elif r=="scout_power":
            assert row["unit"]=="侦查能力"
    assert set(data_keys)==matrix and all(v==resources for v in data_keys.values())
    covered=defaultdict(set)
    aggregates=Counter()
    for row in data["research_items"]:
        key=tuple(row[k] for k in ("option","bonus","cities"))
        tech=techs[row["tech"]]
        assert tech["id"] not in covered[key] and tech["era"]==row["era"]
        covered[key].add(tech["id"])
        h=tech["cost"]["science"]/3600/float(row["faction_science_s"])
        assert close(row["science_only_h"],h)
        aggregates[key+(row["era"],)]+=h
    assert len(covered)==45 and all(v==set(techs) for v in covered.values())
    assert len(data["research_eras"])==len(matrix)
    for row in data["research_eras"]:
        key=tuple(row[k] for k in ("option","bonus","cities","era"))
        assert close(row["era_science_only_h"],aggregates[key])
    roi=defaultdict(set)
    for row in data["payback_bends"]:
        if row["mode"]=="DEFAULT":
            roi[row["option"],row["bonus"]].add(row["building"])
            if not buildings[row["building"]]["sec_out"]:
                assert not row["first_over_100h"] and row["status_100h"]=="NA"
    assert len(roi)==9 and all(v==set(buildings) for v in roi.values())
    for row in data["payback_curve"]:
        limit=buildings[row["building"]]["max_per_territory"]
        assert not limit or int(row["nth"])<=limit
        if row["self_repay_all_costs_h"]:
            assert set(json.loads(row["same_resource_component_h"]))==set(json.loads(row["resource_costs"]))
    assert len(data["military_curve"])==3*3*10
    for row in data["military_curve"]:
        cost=json.loads(row["costs"]); net=json.loads(row["local_net"])
        assert len(cost)==4 and "stone" in cost
        if min(net.values())<=0:
            assert not row["nominal_h"]
        else:
            assert close(row["nominal_h"],max(v/net[r]/3600 for r,v in cost.items()))
        if row["feasible_h"]:
            assert not json.loads(row["local_deficits"])
    chains=defaultdict(set)
    for row in data["chains"]:
        key=tuple(row[k] for k in ("option","bonus","era"))
        chains[key].add(row["chain"])
        c,p,r=row["consumer"],row["producer"],row["resource"]
        assert close(row["upstream_per_downstream"],buildings[c]["sec_in"][r]/(buildings[p]["sec_out"][r]*float(row["bonus"])))
    assert len(chains)==63 and all(len(v)==19 for v in chains.values())
    assert {row["template"] for row in data["layout"]}=={row["template"] for row in data["resource_rates"]}
    assert len({row["template"] for row in data["layout"]})==5
    assert all(row["exit_code"]==0 for row in m["validation"])
    for row in data["operating_constraints"]:
        assert sum(json.loads(row["local_jobs"]).values())==int(row["population"])
        if row["bonus"]=="1.6":
            assert row["nominal_sustainable"]=="True" and int(row["resident_idle"])>=0
    base=m["baseline"][-1]
    assert base["original_military8_four_h"]>base["legacy_three_h"] and base["full_jobs_military8_h"] is None
    ready=m["candidate_options"][1]["key_outcomes"]["prepared_tech_paths"]
    assert ready["配套齐全/1.6"]["owned"]<len(techs)
    assert ready["配套并外授全表声望/1.6"]["owned"]==len(techs)
    assert len(data["inverse_by_building"])==len(buildings)*2
    assert len(data["inverse_tier_ranges"])==10
    assert len(data["research_route_totals"])==18
    c=next(row for row in data["compact_layout_test"] if row["option"]=="OPT_BALANCED" and row["bonus"]=="1.6")
    assert int(c["affordable_chains"])==19 and 18<=float(c["military8_feasible_h"])<=22
    assert int(c["population"])>=10000 and not json.loads(c["deficits"])
    assert len(data["compact_chain_test"])==171
    print(f"通过：{len(data)}份 CSV；{len(matrix)} 个资源/时代/城市场景、{45*len(techs)} 条科技、"
          f"9×{len(buildings)} 条默认回本、63×19 条配套、90 条军事点曲线。")


if __name__=="__main__":
    main()
