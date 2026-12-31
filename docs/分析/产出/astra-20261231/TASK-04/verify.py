#!/usr/bin/env python3
"""不执行战斗的独立验收：从发布文件反向对账，可单独运行以审查或比较两次复现。"""
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path


HERE=Path(__file__).resolve().parent


def verify():
    d=json.loads((HERE/"metrics.json").read_text())
    with (HERE/"tables/grid.csv").open(newline="",encoding="utf-8") as handle:
        grid={r["cell"]:r for r in csv.DictReader(handle)}
    byCell={r["cell"]:r for sweep in d["sweeps"] for r in sweep["results"]}
    assert len(grid)==len(byCell)==d["total_cells"] and set(grid)==set(byCell)
    assert all(isinstance(s["values"],list) for s in d["sweeps"])
    assert sum(r["n"] for r in byCell.values())==d["total_trials"]
    assert len({r["stream"] for r in byCell.values()})==len(grid)
    shots=Counter()
    dead=Counter()
    for t in d["target_details"]:
        assert t["evidence"]=="[实测脚本]" and 0<=t["firstShots"]<=t["shots"]
        shots[t["cell"],t["side"]]+=t["shots"]
    for u in d["unit_details"]:
        cell,side,unit=u["cell"],u["side"],u["unit"]
        comp=byCell[cell]["attack" if side=="A" else "defense"]
        assert math.isclose(sum(comp[unit]),u["healthy"]+u["postWounds"]+u["postDeaths"],abs_tol=1e-8)
        assert math.isclose(sum(comp[unit]),u["healthy"]+u["preDeaths"]+u["preLight"]+u["preHeavy"]+u["preUnconscious"],abs_tol=1e-8)
        dead[cell,side]+=u["postDeaths"]
    for cell,r in byCell.items():
        assert r["n"]>=2000 and r["evidence"]=="[实测脚本]"
        assert sum(r[k+"Count"] for k in ("winA","winB","draw","timeout"))==r["n"]
        hist=d["round_histograms"][cell]["rounds_to_frequency"]
        assert sum(hist.values())==r["n"] and r["roundP10"]<=r["roundP50"]<=r["roundP90"]
        for side in "AB":
            win="win"+side
            assert 0<=r[win+"Lo95"]<=r[win]<=r[win+"Hi95"]<=1
            assert math.isclose(float(grid[cell][win]),r[win],abs_tol=1e-10)
            assert math.isclose(shots[cell,side],r["shots"+side],abs_tol=1e-6)
            assert math.isclose(dead[cell,side],r["dead"+side],abs_tol=1e-8)
            assert math.isclose(r["hits"+side]+r["misses"+side],r["shots"+side],abs_tol=1e-8)
            assert 0<=r["lossRate"+side]<=1 and 0<=r["ammo"+side]<=r["ammoStock"+side]+1e-9
            for name in ("ammo","food","knowledge","personDays","lossRate"):
                key=name+side
                assert r[key+"MeanLo95"]<=r[key]<=r[key+"MeanHi95"]
    assert len(d["fairness"])==100 and all(abs(byCell[h["cell"]]["powerA"]-byCell[h["cell"]]["powerB"])<1e-7 for h in d["fairness"])
    for item in d["source_snapshots"]["files"].values():
        assert hashlib.sha256((HERE.parents[4]/item["path"]).read_bytes()).hexdigest()==item["sha256"]
    # 摘要包括全量 JSON、全文摘要与每张表，文件名也纳入，因此不能遗漏或互换表格。
    hashAll=hashlib.sha256()
    paths=[HERE/"metrics.json",HERE/"summary.md",*sorted((HERE/"tables").glob("*.csv"))]
    for p in paths:
        hashAll.update(str(p.relative_to(HERE)).encode()+b"\0"+hashlib.sha256(p.read_bytes()).digest())
    print(f"对账通过：{len(grid)}格 / {d['total_trials']}局；{len(paths)}个产物内容签名 {hashAll.hexdigest()}")


if __name__=="__main__":
    verify()
