"""落盘文件验收，独立从职业人数和39项原始日耗重算三阶段的逐资源扣款。"""
import csv
import hashlib
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]


def main():
    m=json.loads((HERE/"metrics.json").read_text())
    assert m["task_id"]=="TASK-05" and len(m["candidate_options"])==3
    for path,sha in m["source_snapshots"]["sha256"].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==sha
    for name,rows in m["tables"].items():
        with (HERE/"tables"/(name+".csv")).open(newline="") as f:
            data=list(csv.DictReader(f))
        assert len(data)==len(rows)
        for saved,raw in zip(data,rows):
            assert saved["evidence"] in ("[模型推演]","[文档记载]","[实测脚本]")
            for k,v in raw.items():
                assert saved[k]==(json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(dict,list)) else "" if v is None else str(v))
    prof=json.loads((ROOT/"docs/设定/职业/输入/professions.json").read_bytes())
    pops={(r["stage"],r["density"],r["upkeep"],r["profession"]):r["total"] for r in m["tables"]["stage_population"]}
    gammas={x["label"]:x["params"]["upkeep_premium_multiplier"] for x in m["candidate_options"]}
    for r in m["tables"]["stage_resource_net"]:
        prefix=r["stage"],r["density"],r["upkeep"]
        g=gammas[r["upkeep"]]
        expected=0
        for u in prof["upkeeps"]:
            if u["resource_id"]==r["resource"]:
                floorFood=1 if r["resource"]=="food" else 0
                expected+=pops[prefix+(u["profession_id"],)]*(floorFood+(u["daily_amount"]-floorFood)*g)
        assert math.isclose(r["occupation_upkeep"],expected/prof["time_benchmark"]["game_day_real_seconds"],abs_tol=1e-8)
        if r["final_net"] is not None:
            assert math.isclose(r["final_net"],r["building_gross"]-r["building_input"]+r["occupation_output_delta"]-r["occupation_upkeep"],abs_tol=1e-8)
    sample={x["profession"]:x for x in m["tables"]["roi_15"]}
    assert len(sample)==15 and math.isclose(sample["scientist"]["delta_output_day"]["science"],.09)
    assert sample["agronomist"]["priced_net_gold_day"]<0 and sample["marx_scholar"]["post_training_payback_days"] is None
    assert all(not x["delta_for_next"] for x in m["tables"]["engineer_cap_grid"] if x["engineers"]>=100)
    fingerprint=hashlib.sha256()
    for path in sorted([HERE/"summary.md",HERE/"metrics.json",*(HERE/"tables").glob("*.csv")]):
        fingerprint.update(str(path.relative_to(HERE)).encode()+b"\0"+path.read_bytes())
    print("TASK-05 CSV/JSON/逐人维持独立验收通过；产物签名",fingerprint.hexdigest())


if __name__=="__main__":
    main()
