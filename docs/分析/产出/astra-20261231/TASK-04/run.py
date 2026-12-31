#!/usr/bin/env python3
"""读取游戏的现行数值源；独立派生每一格/局的随机流，并把原生内核汇总成可审计统计。"""
import argparse
import csv
import hashlib
import itertools
import json
import math
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from report import publish

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
FILES = {
    "units": "docs/设定/兵种/输入/units.json",
    "buildings": "docs/设定/建筑/输入/buildings.json",
    "world": "docs/设定/世界/输入/world_map.json",
    "tech": "docs/科技/输入/tech_tree.json",
    "professions": "docs/设定/职业/输入/professions.json",
    "cloud": "docs/政策/云端知识库同步与跨模块联调待办清单.md",
    "game": "docs/战斗/出征与战斗系统策划设计文档_v2.2.md",
    "spec": "docs/战斗/出征与战斗系统技术设计文档_v2.2.md",
    "unit_design": "docs/设定/兵种/兵种与军官培养设计文档_v1.0.md",
    "handoff": "docs/分析/数据统计与数值模拟任务交接文档_v1.0.md",
    "legacy_kernel": "docs/分析/工具/simulate_project_ops.py",
}
I, M, S, A, W, P = "infantry", "machine_gunner", "sniper", "anti_armor", "war_machine", "artillery"
D, K, E, F = "mech_dog", "monk_soldier", "engineer", "FIXED_DEFENSE"
AA = [4, 6, 8, 12, 16, 25, 50]
SN = [3, 5, 8, 10]
HE = [1.5, 2.0, 2.5]
ME = [1.5, 2.0, 2.5]
SCORES = [27., 31.6, 36.]
EVIDENCE = "[实测脚本]"


def load_sources():
    docs, snapshots = {}, {}
    for key, rel in FILES.items():
        raw = (ROOT / rel).read_bytes()
        snapshots[key] = {"path": rel, "sha256": hashlib.sha256(raw).hexdigest()}
        print(f"{key} {snapshots[key]['sha256']}", flush=True)
        docs[key] = json.loads(raw) if rel.endswith(".json") else raw.decode()
    u = docs["units"]
    # 解析台账中未入表的云端面板；文档版式变化需显式复查，而不是沿用缓存常量。
    body = docs["cloud"].split("- **`僧侣兵`（建议 ID：`monk_soldier`）**：")[1].split("- **`机械狗`")[0]
    vals = list(map(float, re.findall(r"`×?(\d+(?:\.\d+)?)(?:/轮)?`", body.split("面板：")[1].split("（普通")[0])))
    atk, interval, hp, taken, surv, ammo, cap = vals
    costs = re.search(r"每日 `([\d.]+) 食物, ([\d.]+) 黄金, ([\d.]+) 信仰`", body)
    units = {v["id"]: v for v in u["units"]}
    units[K] = dict(id=K, category="COMBAT", attack=atk, attack_interval_rounds=int(interval), max_hp=hp,
                    damage_taken_mult=taken, survival_rate=surv, ammo_per_round=ammo, battlefield_capacity=cap,
                    morale_immune=False, daily_upkeep=dict(zip(("food", "gold", "faith"), map(float, costs.groups()))),
                    power_score=SCORES[1], max_rank_tier=3)
    assert next(b for b in docs["buildings"]["buildings"] if b["id"] == "pillbox")["defense"]
    # 炮楼只在代理场景启用；源表仅规定是耗弹防建，不捏造“正式”攻血。
    units[F] = dict(id=F, category="FIXED", attack=18, attack_interval_rounds=3, max_hp=450, damage_taken_mult=1,
                    survival_rate=0, ammo_per_round=3, battlefield_capacity=0, morale_immune=True, daily_upkeep={},
                    power_score=0, max_rank_tier=0)
    env = {p["id"]: p["value"] for p in docs["world"]["world_map_params"]}
    # 规则常数若被文档修订，拒绝无声地把新版本指纹套在旧结算公式上。
    checks = ("PREFERRED_TARGET_SHARE_CAP = 0.85","MIN_NON_PREFERRED_SHARE = 0.10","HATE_EXPONENT = 2.0",
              "clamp(1 - exp(-lethalHazard), 0, 0.35)","min(3000, 500 + 100 * frontlineEngineerCount)",
              "300 * 0.6 = 180","| 健康 | 1.00 |","| 轻伤 | 0.50 |","| 重伤 | 0.25 |",
              "| 昏迷 | 0 |","轻伤：60%","重伤：30%","昏迷：10%")
    assert all(v in docs["spec"] for v in checks),"v2.2常数发生变化，必须复核离散内核"
    env["base_hit"]=float(re.search(r"首版基础命中率建议 (\d+)%",docs["spec"])[1])/100
    names={"平原":"plain","山林":"forest","高地":"highland"}
    env["terrain"]={}
    for cname,name in names.items():
        capVal,effect = re.search(rf"^\| {cname} \| [\d.]+ \| ([\d,]+) \| (.+?) \|$",docs["spec"],re.M).groups()
        mult=[float(x) for x in re.findall(r"×([\d.]+)",effect)]
        env["terrain"][name]=(int(capVal.replace(",","")),mult[0],1,1) if "每轮" in effect else \
                             (int(capVal.replace(",","")),1,mult[1],mult[0])
    ids = sorted(units)
    snap = dict(units_count=len(u["units"]), buildings_count=len(docs["buildings"]["buildings"]),
                professions_count=len(docs["professions"]["professions"]), techs_count=len(docs["tech"]["techs"]),
                ranks_count=len(u["soldier_ranks"]), officers_count=len(u["officer_ranks"]), skills_count=len(u["officer_skills"]),
                world_nodes=len(docs["world"]["nodes"]), files=snapshots, monk_source="cloud", pillbox_panel="model_proxy")
    return docs, units, env, ids, snap


def compositions(units):
    rows = []

    def add(family, name, a, b, **kwargs):
        rows.append(dict(family=family, scenario=name, attack=a, defense=b, aa=50, sn=10, hate=2., monkCounter=2.,
                         monkScore=31.6, monkHate=5., dogCap=0.5, terrain="plain", officerA=0, officerB=0,
                         fatigue=-1, ticks=20, fort=0, ammoA=1e8, ammoB=1e8) | kwargs)

    def ranks(n):
        return [n // 4 + int(i < n % 4) for i in range(4)]

    jointA, jointB = {A:12, S:11, I:45}, {W:2, M:14, I:40}
    for aa in AA:
        for scenario, a, b in [
                ("duel_5v1", {A:5}, {W:1}), ("duel_10v2", {A:10}, {W:2}),
                ("equal_duel", {A:73}, {W:12})]:
            add("armor", scenario, a, b, aa=aa)
        for exp in HE:
            for name, a, b in [
                    ("uncovered", {A:73, I:32}, {W:12}),
                    ("screened", {A:73, I:32}, {W:12, I:32}),
                    ("low_specialist", {A:5, I:95}, {W:1, I:99})]:
                add("armor", name, a, b, aa=aa, hate=exp)
            for sn in SN:
                add("joint", "equal_mixed", jointA, jointB, aa=aa, sn=sn, hate=exp)
                add("siege", "tower_trench", jointA | {P:4}, jointB | {E:5},
                    aa=aa,sn=sn,hate=exp,terrain="highland",fort=1)
    # 独立确认粗网格4→6跨过目标带的位置；不把插值当作另一格实测。
    for aa in [4.5,5.,5.5]:
        add("armor_refine","equal_duel",{A:73},{W:12},aa=aa)
        add("armor_refine","screened",{A:73,I:32},{W:12,I:32},aa=aa)
    for name, terrain, eng, fort in [("plain", "plain",0,0),("highland","highland",0,0),
                                     ("trench_only","highland",5,0),("tower_only","highland",0,1)]:
        add("siege_control", name, jointA | {P:4}, jointB | ({E:eng} if eng else {}),
            terrain=terrain, fort=fort)
    for sn, exp in itertools.product(SN, HE):
        for name, a, b in [
                ("equal_pure",{S:72},{M:64}),("equal_screened",{S:72,I:32},{M:64,I:32}),
                ("hate_A",{M:10,I:100},{S:10,I:100}),("hate_B",{M:10,S:10},{S:20}),
                ("hate_B_control",{M:10},{S:20})]:
            add("sniper",name,a,b,sn=sn,hate=exp)
    # 僧侣未入表，固定人数比较军阶效果；另以同一预算重配人数检查静态分定价。
    for counter, mode in itertools.product(ME, ["R0","R1","R2","R3","mixed_R0_R3"]):
        n = 20
        monks = ranks(n) if mode.startswith("mixed") else [n if mode==f"R{i}" else 0 for i in range(4)]
        for opp in (I,M,S,P):
            target = round(n*31.6/units[opp]["power_score"])
            add("monk",f"{mode}_vs_{opp}", {K:monks,I:12}, {opp:target + (12 if opp==I else 0), **({I:12} if opp!=I else {})},
                monkCounter=counter)
        for h in [2.,5.,8.]:
            add("monk_mix",f"{mode}_four_types",{K:monks,I:12},{I:12,M:12,S:6,P:12},
                monkCounter=counter,monkHate=h)
    for price, counter in itertools.product(SCORES,ME):
        add("monk_price","budget_1580", {K:round(790/price),I:50},{I:34,M:32,S:6,P:14},
            monkScore=price,monkCounter=counter)
    for cap in [.5,.75,1.]:
        for name, a, b in [("capacity_fill",{D:int(400/cap)},{I:400}),
                           ("fixed_roster_reserves",{D:1000},{I:500}),
                           ("equal_power",{D:158},{I:100})]:
            add("dog",name,a,b,dogCap=cap,terrain="forest")
    add("dog","equal_ammo_shortage",{D:158},{I:100},ammoA=360,ammoB=360)
    add("edge","zero_ammo",{D:80},{I:50},ammoA=0,ammoB=0)
    for terrain,ticks,off in itertools.product(("plain","highland"),(10,20,100),(0,1)):
        for tired in (-1,1):
            add("fatigue","mirror_arrival",{I:48,M:12},{I:48,M:12},terrain=terrain,ticks=ticks,
                officerA=off,officerB=off,fatigue=tired)
    for off in (0,1):
        add("officer","one_card",{I:48,M:12},{I:48,M:12},officerB=off)
    add("rank","mixed_cohorts",{I:ranks(64),M:ranks(16)}, {I:ranks(64),M:ranks(16)})
    for n in (50,100,200):
        add("scale",f"infantry_{n}",{I:n},{I:n})
    # 现行9个可攻击兵种+1僧侣代理，全有向(含自身)；整数十分制最小公倍数确保精确等分。
    combat=sorted(k for k,u in units.items() if u["category"]=="COMBAT")
    for a,b in itertools.product(combat,repeat=2):
        ap,bp = (round(10*units[x]["power_score"]) for x in (a,b))
        total=math.lcm(ap,bp)
        total *= max(1,round(12000/total))
        add("fair",a+"__"+b,{a:total//ap},{b:total//bp})
    for r in rows:
        for side in ("attack","defense"):
            r[side] = {k:([v,0,0,0] if isinstance(v,int) else v) for k,v in sorted(r[side].items())}
    return rows


def make_input(row, data, trials, seed):
    docs, units, env, ids, _ = data
    u=docs["units"]
    cap,ammoMult,dayMult,dmg=env["terrain"][row["terrain"]]
    rank = u["soldier_ranks"]
    off=u["officer_ranks"][0]
    passive=next(p for p in u["officer_skills"] if p["id"]=="OSK_INF_P1")
    infBuff=float(re.search(r"基础攻击\+(\d+)%",passive["desc"])[1])/100
    clock=u["time_benchmark"]
    args=[trials,seed,cap,row["ticks"],ammoMult,dayMult*2,dmg,clock["real_seconds_per_game_day"],
          clock["battle_ticks_per_real_second"],row["fatigue"],env["reinforce_arrival_fatigue_days"],
          env["reinforce_arrival_morale_penalty"],env["base_hit"],ids.index(I),ids.index(M),ids.index(F),ids.index(E),
          off["morale_bonus"],off["hit_bonus"],off["daily_food"],off["daily_gold"],passive["effect_value"],infBuff,
          u["combat_knowledge_benchmark"]["kill_expected_per_enemy_death"],u["combat_knowledge_benchmark"]["victory_multiplier"],
          1,.75,.50,.25,1,.5,.25,0,len(ids)]
    for uid in ids:
        unit=units[uid]
        args += [unit["attack"],unit["max_hp"],unit["ammo_per_round"],row["dogCap"] if uid==D else unit["battlefield_capacity"],
                 unit["damage_taken_mult"],unit["survival_rate"],*(unit["daily_upkeep"].get(k,0) for k in ("food","gold","faith","steel","oil")),
                 unit["attack_interval_rounds"],int(unit["morale_immune"])]
    weights={v["attacker"]:v["weights"] for v in u["hate_matrix"]}
    counters={(v["attacker_id"],v["target_id"]):v["multiplier"] for v in u["counter_matrix"]}
    counters.update({(A,W):row["aa"],(S,M):row["sn"],(S,S):row["sn"],(M,K):row["monkCounter"]})
    for a,b in itertools.product(ids,repeat=2):
        src=weights.get(I if a==K else a,{})
        dest=I if b==K else ("auxiliary" if units[b]["category"]=="AUXILIARY" else b)
        if a==F:w=1.
        elif b==F:w=8. if a in (P,"chariot_cannon") else 1.
        elif a==M and b==K:w=row["monkHate"]
        elif units[a]["category"]=="AUXILIARY":w=0.
        else:w=src[dest]
        args += [w**row["hate"],counters.get((a,b),1.)]
    for r in rank:args.extend(r[k] for k in ("attack_mult","hp_mult","survival_bonus","daily_upkeep_mult"))
    derived={}
    for side,letter in (("attack","A"),("defense","B")):
        comp=row[side]
        args += [len(comp),row["officer"+letter],row["ammo"+letter],units[F]["max_hp"] if row["fort"] and side=="defense" else 0]
        strength=capacity=count=0
        for uid,ns in comp.items():
            args += [ids.index(uid),*ns]
            assert all(not n or r<=units[uid]["max_rank_tier"] for r,n in enumerate(ns))
            for r,n in enumerate(ns):
                strength += n*(row["monkScore"] if uid==K else units[uid]["power_score"])*math.sqrt(rank[r]["attack_mult"]*rank[r]["hp_mult"])
            capacity += sum(ns)*(row["dogCap"] if uid==D else units[uid]["battlefield_capacity"])
            count+=sum(ns)
        derived["power"+letter]=strength*(1+(off["morale_bonus"]+off["hit_bonus"])*row["officer"+letter])
        derived["capacity"+letter]=capacity
        derived["units"+letter]=count
    derived["battleCapacity"]=cap
    return " ".join(map(str,args)),derived


def wilson(k,n):
    z=1.959963984540054
    p=k/n
    center=(p+z*z/(2*n))/(1+z*z/n)
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return [0. if k==0 else max(0.,center-half),1. if k==n else min(1.,center+half)]


def mean_ci(mean,sum_squared,n):
    """独立对局的均值 CLT 区间，使用无偏样本方差；与胜率 Wilson 区间区别。"""
    err=math.sqrt(max(0.,sum_squared-n*mean**2)/(n-1)/n)
    return mean-1.959963984540054*err,mean+1.959963984540054*err


def execute(job):
    index,row,data,exe,trials,seed=job
    # 逐格用编码规则和完整场景得稳定的键。无共享采样轨迹、无参数格复用。
    key=json.dumps(row,sort_keys=True,separators=(",",":"))
    stream=int.from_bytes(hashlib.sha256(f"{seed}:{key}".encode()).digest()[:8],"big")
    text,derived=make_input(row,data,trials,stream)
    out=subprocess.run([exe],input=text,text=True,capture_output=True,check=True)
    grid=dict(cell=f"C{index:04}",evidence=EVIDENCE,**row,**derived,n=trials,stream=str(stream),
              ammoStockA=row["ammoA"],ammoStockB=row["ammoB"])
    ids=data[3]
    units,targets,hist=[],[],[]
    for line in out.stdout.splitlines():
        code,*p=line.split()
        if code=="W":
            wa,wb,draw,timeout,first,firstB,rounds=map(int,p)
            assert wa+wb+draw+timeout==trials
            for k,v in zip(("winA","winB","draw","timeout","round1End","round1DefenseGone"),(wa,wb,draw,timeout,first,firstB)):
                grid[k]=v/trials
                grid[k+"Count"]=v
                grid[k+"Lo95"],grid[k+"Hi95"]=wilson(v,trials)
            grid["roundMean"]=rounds/trials
        elif code=="H":
            hist=list(zip(map(int,p[::2]),map(int,p[1::2])))
            assert sum(i[1] for i in hist)==trials
            counts=list(itertools.accumulate(v for _,v in hist))
            for q in (10,50,90):
                grid[f"roundP{q}"]=next(r for (r,_),cnt in zip(hist,counts) if cnt>=math.ceil(q*trials/100))
            grid["roundMeanLo95"],grid["roundMeanHi95"]=mean_ci(grid["roundMean"],sum(r*r*v for r,v in hist),trials)
        elif code=="L":
            side="AB"[int(p[0])]
            for k,v in zip(("shots","hits","ammo","personDays","food","gold","faith","dead","wounded","knowledge","firstCandidates","trenchDamage","trenchRounds","towerDamage","fills","steel","oil","emergencyRounds"),p[1:]):
                grid[k+side]=float(v)/trials
            grid["misses"+side]=grid["shots"+side]-grid["hits"+side]
            grid["lossRate"+side]=grid["dead"+side]/grid["units"+side]
            grid["combatLossRate"+side]=(grid["dead"+side]+grid["wounded"+side])/grid["units"+side]
        elif code=="V":
            side="AB"[int(p[0])]
            for name,total in zip(("dead","wounded","ammo","food","personDays","knowledge"),map(float,p[1:])):
                k=name+side
                grid[k+"MeanLo95"],grid[k+"MeanHi95"]=mean_ci(grid[k],total,trials)
                if name=="dead":
                    grid["lossRate"+side+"MeanLo95"]=grid[k+"MeanLo95"]/grid["units"+side]
                    grid["lossRate"+side+"MeanHi95"]=grid[k+"MeanHi95"]/grid["units"+side]
        elif code=="U":
            side="AB"[int(p[0])]
            uid=ids[int(p[1])]
            detail=dict(cell=grid["cell"], evidence=EVIDENCE,side=side,unit=uid,
                        **dict(zip(("postDeaths","postWounds","preLight","preHeavy","preUnconscious","healthy","receivedDamage","preDeaths"),
                                   (float(x)/trials for x in p[2:]))))
            start=sum(row["attack" if side=="A" else "defense"][uid])
            assert abs(detail["postDeaths"]+detail["postWounds"]+detail["healthy"]-start)<1e-8
            units.append(detail)
        elif code=="A":
            targets.append(dict(cell=grid["cell"],evidence=EVIDENCE,side="AB"[int(p[0])],unit=ids[int(p[1])],
                                target=ids[int(p[2])],shots=float(p[3])/trials,firstShots=float(p[4])/trials,
                                preProtectionDamage=float(p[5])/trials))
    for t in targets:
        refs=[o for o in targets if (o["side"],o["unit"])==(t["side"],t["unit"])]
        t["shotShare"]=t["shots"]/sum(o["shots"] for o in refs)
        first=sum(o["firstShots"] for o in refs)
        t["firstShare"]=t["firstShots"]/first if first else 0
    return grid,units,targets,dict(hist)


def save_csv(path,rows):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open("w",encoding="utf-8",newline="") as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k:json.dumps(v,ensure_ascii=False,separators=(",",":")) if isinstance(v,(list,dict)) else
                        format(v,".12g") if isinstance(v,float) else v for k,v in r.items()})


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--seed",type=int,required=True)
    parser.add_argument("--trials",type=int,default=2000)
    parser.add_argument("--jobs",type=int,default=min(6,os.cpu_count() or 1))
    args=parser.parse_args()
    assert args.trials>=2000 and args.jobs>0
    data=load_sources()
    rows=compositions(data[1])
    print(f"seed={args.seed} 格={len(rows)} 每格={args.trials} 总局数={len(rows)*args.trials}",flush=True)
    with tempfile.TemporaryDirectory(prefix=".work-",dir=HERE) as tmp:
        tmp=Path(tmp)
        exe=tmp/"battle"
        # macOS 的 clang 临时文件也留在专属工作目录内。
        env=dict(os.environ,TMPDIR=str(tmp),CLANG_MODULE_CACHE_PATH=str(tmp/"module-cache"))
        subprocess.run([os.environ.get("CXX","c++"),"-std=c++17","-O3","-ffp-contract=off","-Wall","-Wextra",str(HERE/"battle.cpp"),"-o",str(exe)],
                       env=env,check=True)
        subprocess.run([exe,"--self-test"],check=True)
        results=[]
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for i,res in enumerate(pool.map(execute,((i,r,data,exe,args.trials,args.seed) for i,r in enumerate(rows)))):
                results.append(res)
                if (i+1)%50==0:print(f"{i+1}/{len(rows)}",flush=True)
        assert len({r[0]["stream"] for r in results})==len(rows)
        tables=tmp/"tables"
        save_csv(tables/"grid.csv",[r[0] for r in results])
        save_csv(tables/"units.csv",[x for r in results for x in r[1]])
        save_csv(tables/"targets.csv",[x for r in results for x in r[2]])
        publish(tmp,results,data[4],data[1],args.seed,args.trials,save_csv)
        dest=HERE/"tables";dest.mkdir(exist_ok=True)
        for p in tables.iterdir():os.replace(p,dest/p.name)
        for name in ("summary.md","metrics.json"):os.replace(tmp/name,HERE/name)
    print("校验及发布完成",flush=True)


if __name__=="__main__":
    main()
