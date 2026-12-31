"""消费端验收：从落盘 CSV/JSON 独立检查出口清单、点数守恒及四线积分。"""
import csv
import hashlib
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]


def main():
    m=json.loads((HERE/"metrics.json").read_text())
    assert m["task_id"]=="TASK-02" and len(m["candidate_options"])==3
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
    for r in m["tables"]["route_policy_budget"]:
        assert math.isclose(r["net_faith"],r["temple_faith"]+r["specialized_faith"]-r["shared_faith_gate_paid"],abs_tol=1e-8)
    for r in m["tables"]["route_curves"]:
        lookup={"temple":.72,"monk":2.25,"marx_scholar":3.6,"dbc_media":36}
        assert math.isclose(r["faith_net_before_discretionary"],lookup[r["route"]]*r["cities"]*r["hours"])
    net = m["tables"]["tech_reserve_net"]
    assert all(abs(r["balance"]+r["spent"]-r["earned"])<1e-9 for r in net)
    assert all("faith" not in r["nonfaith_unchanged"] for r in m["tables"]["scale_ledger"])
    assert len({r["sink"] for r in m["tables"]["sink_catalog"] if r["kind"]=="tech"})==5
    fingerprint=hashlib.sha256()
    for path in sorted([HERE/"summary.md",HERE/"metrics.json",*(HERE/"tables").glob("*.csv")]):
        fingerprint.update(str(path.relative_to(HERE)).encode()+b"\0"+path.read_bytes())
    print("TASK-02 CSV/JSON/规则独立验收通过；产物签名",fingerprint.hexdigest())


if __name__=="__main__":
    main()
