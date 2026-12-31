#!/usr/bin/env python3
"""运行 TASK-01 全因子/分档扫描；文件一律写在脚本所在目录。"""
import argparse
import csv
import itertools
import json
import math
import statistics
import subprocess
import sys
from collections import Counter, defaultdict

from model import (BONUSES, CITIES, DOC, DOC_E, HERE, MODEL, ROOT, SOURCES, TEST, TIERS, TYPES,
                   Facts, bottleneck, digest_text, issues, layout, rates, sha)
from payback import TARGETS, build_cost, capital, emit_roi, fundable, inverse_growth, roi_model, tier_fit
from reporting import outcome, redflags, write_summary
from research import PATH_CITIES, constrained_path, emit_research

GRID = ((1.25,1.32,1.40), (1.45,1.60,1.75), (1.87,1.89,1.91), (2.40,2.70,3.00), (4.0,4.5,5.0))
OPTS = ("OPT_CONSERVATIVE","OPT_BALANCED","OPT_HARD")
LABELS = ("保守","均衡","偏硬核")
ASSUMPTIONS = [
    "确定性成熟快照而非真实玩家日志；1日=2真实秒，日耗除2；所有速率按真实秒，工时按3600秒。无随机抽样。",
    "五个模板族，保护期末和高精科研城各含两个成长时点。取现行预设存量、过滤晚于时代的科技解锁、增配科研/财政；自动补足1.6×常态本地供给、人力。T4~T6预留黄金2.8、石1.4、水泥0.6、钢3.2各自单位/s，是构造实验条件不是世界掉率。",
    "1.0/1.6/2.4为交接指定的政策+科技+职业产出情景总括，不代表互斥政策同时可点。只放大毛产（含发电/职业直产），不扣减输入、不乘人口/侦查力；工程师等岗位效率未再重复乘入。季节、九状态、特色、训练队列和人口灾害未跑。",
    "计入建筑表的显式默认/开关产耗、人口、硬编制全额特色日耗、科学家与教师直产；科研另加超算每座本地+5%和在运对撞机每座势力+3%（同一加法池，未假定光环上限）。不单列其他说明文字的建筑被动、政策副作用、解锁后副产的时序或T5逐科技复利。",
    "本地部门受约束：所有39种库存和4种战略域及电力均单列，power为W，scout_power为雷达静态能力，不对其积分，声望只认外部事件；多城只列同型城统计合计、非共享仓库。未算吞并损失、运输途耗、冬季与坍塌；有负余量时只报额定产速、不能当稳态。",
    "科研工时先算共享科学能力（理论无转交摩擦），次料只从单个支付城市取，不把多城库存抵消；逐项预设科技前置已完，另列缺失建筑和地域门槛。时代全表含遗迹，地域与外部声望未满足时不可全清。累计纯科研不即实际开局历时。",
    "造价对每资源保留原差异：g'=1+(g-1)*(候选档顶-1)/(现行档顶-1)。采购瓶颈=max单料零库存等待，各料同时生产；不跨城、不包括施工时间。替换值计已消耗的前置建筑净流，但直接资本仅为当座资源；未定价前置建筑本身的重建、训练、时变光环/电力服务。",
    "回本主指标以参考产线秒统一：各资源量/该资源最快一座默认建筑毛产能，分别转成同单位才求和；分母为新厂扣原料、人力日耗并减去转化前旧厂净流的参考产线秒/s。是线性机会成本假设，非实物自偿。另列每种同物资分项与33件市场基准卖价估值（E=1，无行情滑点、非交易执行价）。",
    "边际居民按新增作业需维持全额口粮估值，若用的是既有闲人会高估增量口粮；不含新建配电、外部性、非产出用途、50%主动拆除。无直接收益、非正边际或无估值均NA；拐点为首次超过20/100/300h；硬上限先到另标。",
    "城数轴固定1/3/6/15/25；阶段组合1/1/1/3/6/15/25。第8座锚定T5万级单城，不用全势力分母；由旧三项核验扩至石头在内全部4料。投资门槛100h、链包扩建预警300h、战略3~10/软限2~8是分析阈值，并非策划承诺。",
    "模板是既有存量的产能实验。建设压力以全部第1..n座直接资源成本在成熟产速下估算，未计拆迁、重建、初始库存及预算竞争，不是完工时间。无历史库存时不会将名义科技时长包装成完整实现。",
    "科研配套反事实另试：补齐当时代各前置建筑至少一座及可自产次料0.0001/s净余，按1.6×重配本地支持产线；保持科技DAG，按最早可支付项推进、时代全清再切下一快照；有遗迹特色。扩至3/6城不早于100/300h；所有阶段切换假设已拥有模板，不从局部材料推断真实建成。外授声望仅在单列的反事实中初始化全表所需85点，不是无源收入。",
    "批次生成时间采用固定可复现构建纪元，不参与数值。超高人口与零金仅用来测断供边界；不模拟跨日死亡链、连续衰减或用分段方法替代人口结算。",
]


class Tables:
    def __init__(self):
        self.data = defaultdict(list)

    def add(self, table, evidence=MODEL, **kwargs):
        self.data[table].append(dict(evidence=evidence, **kwargs))

    def save(self):
        folder = HERE / "tables"
        folder.mkdir(exist_ok=True)
        manifest = {}
        for key,rows in sorted(self.data.items()):
            path = folder / (key+".csv")
            with path.open("w",encoding="utf-8",newline="") as stream:
                w = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
                w.writeheader()
                for row in rows:
                    w.writerow({k:digest_text(v) if isinstance(v,(dict,list,tuple)) else
                                format(v,".12g") if isinstance(v,float) else v for k,v in row.items()})
            manifest[key] = dict(path=f"tables/{key}.csv", rows=len(rows), sha256=sha(path))
        return manifest


def grid(f, layouts, models, tables):
    fits = {(t,g):tier_fit(f,models,t,g) for t,gs in zip(TIERS,GRID) for g in gs}
    cand = [[] for _ in OPTS]
    for style in range(3):
        net = rates(f,*layouts[style][5],1.6)["net"]
        end_net = rates(f,*layouts[style][6],1.6)["net"]
        sci = [rates(f,*layouts[style][i],1.6,c)["net"]["science"]*c for i,c in enumerate(PATH_CITIES)]
        sci_err = statistics.mean(abs(math.log(v/e["typical_science_per_sec"])) for v,e in zip(sci,f.eras))
        for idx in itertools.product(range(3),repeat=5):
            caps = dict(zip(TIERS,(GRID[j][i] for j,i in enumerate(idx))))
            h,_ = bottleneck(build_cost(f,f.b["military_point"],caps,8),net)
            chain_pass = 0
            for _,cid,r,pid,ceil in f.chains:
                c,p = f.b[cid],f.b[pid]
                k = math.ceil(c["sec_in"][r]/(p["sec_out"][r]*1.6)-1e-12)
                counts = layouts[style][5][0]
                package = Counter(build_cost(f,c,caps,counts[cid]+1))
                for n in range(1,k+1):
                    package.update(build_cost(f,p,caps,counts[pid]+n))
                wait,_ = bottleneck(package,net)
                legal = all(not b["max_per_territory"] or counts[b["id"]]+extra<=b["max_per_territory"]
                            for b,extra in ((c,1),(p,k)))
                chain_pass += bool(wait is not None and wait<=300 and legal and k<=math.ceil(ceil))
            roi_penalty = 0.0
            fund_penalty = 0.0
            for j,(tier,g) in enumerate(caps.items()):
                fit = fits[tier,g]
                if fit["quantifiable"]:
                    roi_penalty += 1-fit["inside"]/fit["quantifiable"]
                else:
                    # 软限/奇观的经济净回本未必存在：单独用全材料融资座数，不偷换命名。
                    ns = [fundable(f,b,g,end_net,100)[1] for b in f.b.values() if b["tier"] == tier]
                    fund_penalty += sum(not TARGETS[j][0]<=n<=TARGETS[j][1] for n in ns if n is not None)/len(ns)
            # 三种决策偏好是显式正则，而不是统计推断；低/高/中均独立衡量科研、军点、ROI及出资。
            scores = [2*abs(math.log(h/20)) + 4*(h<18 or h>22) + sci_err + roi_penalty/3 +
                      fund_penalty/2 + 1-chain_pass/len(f.chains) + 0.7*abs(style-target) + 0.18*sum(abs(i-target) for i in idx)
                      for target in range(3)]
            tag = f"L{style}-"+''.join(map(str,idx))
            for k,score in enumerate(scores):
                cand[k].append((score,tag,style,caps))
            tables.add("fit_grid", grid_id=tag, layout=style, **caps, military8_neutral_h=h,
                       typical_science_rates_s=sci, science_mean_abs_log_error=sci_err,
                       late_chain_packages_within_300h=chain_pass,
                       payback_miss_fraction_sum=roi_penalty, affordability_miss_fraction_sum=fund_penalty,
                       score_conservative=scores[0], score_balanced=scores[1], score_hard=scores[2])
    return [min(v,key=lambda x:(x[0],x[1])) for v in cand], fits


def template_tables(f, layouts, opt, caps, tables):
    for i,(count,switch,jobs) in enumerate(layouts):
        head = dict(option=opt, template=TYPES[i], era=f"T{i}")
        for bid,n in sorted(count.items()):
            tables.add("layout", **head, building=bid, count=n, mode="SWITCH" if bid in switch else "DEFAULT")
        for bonus in BONUSES:
            s = rates(f,count,switch,jobs,bonus)
            red = issues(s)
            tables.add("operating_constraints", **head, bonus=bonus, population=s["population"], resident_idle=s["idle"],
                       local_jobs=dict(s["jobs"]), power_surplus_W=s["net"]["power"], local_deficits=red,
                       nominal_sustainable=not red, pollution_per_s=sum(f.b[b]["pollution"]*n for b,n in count.items()))
            costs = capital(f,count,caps)
            h,r = bottleneck(costs,s["net"])
            tables.add("build_pressure", **head, bonus=bonus, summed_direct_cost_by_resource=dict(costs),
                       hours_at_terminal_rate=h, binding_or_absent=r,
                       largest_finite_component_h=max((q/s["net"][k]/3600 for k,q in costs.items() if s["net"][k]>1e-10),default=0))
            for cities in CITIES:
                z = rates(f,count,switch,jobs,bonus,cities)
                for r,resource in f.r.items():
                    # 势力合计是报表，不是单城可用库存。W 与侦查能力在独立单位栏。
                    unit = "W" if r=="power" else "侦查能力" if r=="scout_power" else "单位/真实秒"
                    tables.add("resource_rates", **head, bonus=bonus, cities=cities, resource=r, domain=resource["domain"],
                               unit=unit, local_base_building=z["out"][r], local_base_profession=z["direct"][r],
                               local_gross=z["gross"][r], local_building_input=z["inputs"][r], local_job_upkeep=z["upkeep"][r],
                               local_net=z["net"][r], faction_sum_not_transferable=z["net"][r]*cities,
                               sustainable_full_load=not red)
            if i==5:
                point = f.b["military_point"]
                for n in range(1,11):
                    cost = build_cost(f,point,caps,n)
                    h,r = bottleneck(cost,s["net"])
                    tables.add("military_curve", **head, bonus=bonus, population=s["population"], nth=n,
                               costs=cost, local_net={r:s["net"][r] for r in cost},
                               individual_hours={r:bottleneck({r:v},s["net"])[0] for r,v in cost.items()},
                               binding_or_absent=r, nominal_h=h, feasible_h=h if not red else None,
                               local_deficits=red, within_target=n==8 and h is not None and 18<=h<=22 and not red)
            for name,consumer,r,producer,ceiling in f.chains:
                b,p = f.b[consumer],f.b[producer]
                need = b["sec_in"][r]
                supply = p["sec_out"][r]*bonus
                ratio = need/supply
                extra = math.ceil(ratio-1e-12)
                costs = Counter(build_cost(f,b,caps,count[consumer]+1))
                for n in range(count[producer]+1,count[producer]+extra+1):
                    costs.update(build_cost(f,p,caps,n))
                h,binding = bottleneck(costs,s["net"])
                legal = all(not v["max_per_territory"] or count[v["id"]]+k<=v["max_per_territory"] for v,k in ((b,1),(p,extra)))
                era_ok = all(f.unlocked.get(v,0)<=i for v in (consumer,producer))
                tables.add("chains", **head, bonus=bonus, chain=name, consumer=consumer, producer=producer, resource=r,
                           upstream_per_downstream=ratio, reference_ceiling=ceiling, ratio_pass=ratio<=ceiling,
                           single_resource_own_supply=count[producer]*supply, own_demand=count[consumer]*need,
                           all_users_local_net=s["net"][r], next_package_extra_upstream=extra, package_direct_cost=costs,
                           package_funding_h=h, binding_or_absent=binding, legal_hard_cap=legal, era_unlocked=era_ok,
                           existing_downstream=count[consumer], existing_upstream=count[producer],
                           expansion_within_300h=bool(h is not None and h<=300 and legal and era_ok and not red))
            if i == 6:
                for bid,b in f.b.items():
                    for horizon in (20,100,300):
                        natural,legal = fundable(f,b,caps[b["tier"]],s["net"],horizon)
                        tables.add("funding_caps", **head, bonus=bonus, building=bid, budget_h=horizon,
                                   material_only_natural_last_n=natural, after_hard_cap=legal,
                                   sustainable_full_load=not red)


def baseline_and_stress(f, layouts, tables):
    baseline = []
    for p in f.presets:
        count = Counter(p["buildings"])
        s = rates(f,count,set(p.get("switches",[])),{},1)
        core = f.b["military_point"]
        cost = build_cost(f,core,f.caps,8)
        raw = {r:s["gross"][r]-s["inputs"][r] for r in cost}
        record = dict(preset=p["name"], population=s["population"], original_science_s=s["net"]["science"],
                      original_military8_four_h=bottleneck(cost,raw)[0], original_military8_four_binding=bottleneck(cost,raw)[1],
                      legacy_three_h=bottleneck({r:cost[r] for r in ("gold","cement","steel")},raw)[0],
                      full_jobs_military8_h=bottleneck(cost,s["net"])[0], full_jobs_binding=bottleneck(cost,s["net"])[1],
                      full_jobs_local_deficits=issues(s))
        baseline.append(record)
        tables.add("baseline", **record)
    count,switch,jobs = layouts[6]
    for pop in (100000,1000000):
        s = rates(f,count,switch,jobs,2.4)
        assert pop>=s["population"]
        net = s["net"]["food"]-(pop-s["population"])*f.up["resident"]["food"]
        tables.add("stress", case=f"既有产线人口冲击{pop}", output="local_food_net", value=net, unit="食物/s", details="只加居民不加产线；不声称有住房或可长期养活")
    bounded = f.p["civ_engineer"]
    for n in (100,10000):
        tables.add("stress", case=f"工程师{n}", output="industrial_energy_aura", value=min(n*bounded["effect_value"],bounded["effect_cap"]),
                   unit="加法比例", details="单城满光环响应；非全部政策合法共存")
    scientist = f.up["scientist"]
    alive = min(1,math.floor(0/(scientist["gold"]*f.day)))
    assert alive == 0
    tables.add("stress", case="零金库存且零供给", output="scientists_alive_of_1", value=alive, unit="人",
               details="其余资源足够；当日先结算科学家，断金直接死亡；不回退居民")
    for cities in (25,130):
        s = rates(f,count,switch,jobs,2.4,cities)
        tables.add("stress", case=f"{cities}座同型奇观城极限", output="nominal_faction_science", value=cities*s["net"]["science"],
                   unit="科学/s", details="2.4×加全部已建对撞机势力光环；不代表互斥政策全开")
    return baseline


def compact_test(f,style,caps,opt,tables):
    """与同一科技配建、同一加成配对，只改变T5工业/住宅存量，检验19条链可扩建性。"""
    count,switch,jobs=layout(f,5,style,compact=True)
    rows=[]
    for z in BONUSES:
        s=rates(f,count,switch,jobs,z)
        red=issues(s)
        waits=[]
        for label,c,r,p,_ in f.chains:
            bc,bp=f.b[c],f.b[p]
            k=math.ceil(bc["sec_in"][r]/(bp["sec_out"][r]*z)-1e-12)
            cost=Counter(build_cost(f,bc,caps,count[c]+1))
            for n in range(1,k+1):
                cost.update(build_cost(f,bp,caps,count[p]+n))
            h,binding=bottleneck(cost,s["net"])
            legal=all(not b["max_per_territory"] or count[b["id"]]+extra<=b["max_per_territory"]
                      for b,extra in ((bc,1),(bp,k)))
            waits.append(h if not red and legal else None)
            tables.add("compact_chain_test",option=opt,bonus=z,chain=label,resource=r,extra_upstream=k,
                       package_cost=cost,wait_h=h,binding=binding,hard_cap_legal=legal,local_deficits=red)
        mh,br=bottleneck(build_cost(f,f.b["military_point"],caps,8),s["net"])
        h,_=bottleneck(capital(f,count,caps),s["net"])
        row=dict(option=opt,bonus=z,population=s["population"],jobs=s["jobs"],buildings=count,switches=sorted(switch),
                 local_net_by_resource=s["net"],gross_by_resource=s["gross"],deficits=red,
                 affordable_chains=sum(v is not None and v<=300 for v in waits),
                 longest_chain_package_h=max(v for v in waits if v is not None) if any(v is not None for v in waits) else None,
                 military8_feasible_h=mh if not red else None,binding=br,science15_s=15*s["net"]["science"],
                 direct_capital_funding_at_terminal_rate_h=h)
        tables.add("compact_layout_test",**row)
        rows.append(row|{"evidence":MODEL})
    return rows


def main(seed):
    f = Facts()
    print("seed =",seed, digest_text(f.counts),flush=True)
    print(digest_text(f.snaps),flush=True)
    checks = []
    for key in ("economy_check","tech_check","profession_check"):
        res = subprocess.run([sys.executable,"-B",str(DOC/SOURCES[key])],cwd=ROOT,
                             text=True, capture_output=True,check=True)
        checks.append(dict(evidence=TEST, path="docs/"+SOURCES[key],exit_code=res.returncode,
                           last_line=res.stdout.strip().splitlines()[-1]))
    layouts = [[layout(f,i,k) for i in range(7)] for k in range(3)]
    tables = Tables()
    for k,ls in enumerate(layouts):
        for i,(count,switch,extras) in enumerate(ls):
            tables.add("layout_grid_inputs", layout=k, template=TYPES[i], era=f"T{i}", buildings=count,
                       active_switches=sorted(switch), extra_direct_output_jobs=extras)
    for r in f.r:
        tables.add("valuation_units",evidence=TEST,resource=r,ref_units_per_line_s=f.reference[r],
                   market_sell_gold_per_unit=f.sell.get(r))
    models = {(bid,z,s):roi_model(f,b,z,s) for bid,b in f.b.items() for z in BONUSES
              for s in ([False,True] if b.get("switch_mode") else [False])}
    selections,fits = grid(f,layouts,models,tables)
    inverse_growth(f,models,rates(f,*layouts[selections[1][2]][6],1.6)["net"],tables.add)
    for (tier,g),row in fits.items():
        tables.add("growth_response",tier=tier,cap=g,**row)
    options=[]
    for k,(score,tag,style,caps) in enumerate(selections):
        opt,ls = OPTS[k],layouts[style]
        template_tables(f,ls,opt,caps,tables)
        emit_roi(f,models,caps,opt,tables.add)
        prepared=[layout(f,i,style,True) for i in range(7)]
        for i,(before,after) in enumerate(zip(ls,prepared)):
            # 原存量中有巨额造价；按发生变化的边际座数求差，避免两个天文数相减吞掉新增成本。
            change=Counter()
            for bid in sorted(after[0].keys()|before[0].keys()):
                a,b=before[0][bid],after[0][bid]
                for n in range(min(a,b)+1,max(a,b)+1):
                    for r,q in build_cost(f,f.b[bid],caps,n).items():
                        change[r]+=q if b>a else -q
            tables.add("research_ready_layout",option=opt,era=f"T{i}",buildings=after[0],
                       switches=sorted(after[1]),jobs_extra=after[2],direct_capital_delta=change)
        alternate={}
        results,route=[],{}
        for z in BONUSES:
            results.extend(emit_research(f,ls,opt,z,tables.add))
            route[str(z)]=constrained_path(f,ls,opt,z,tables.add)
            for name,prestige in (("配套齐全",0),("配套并外授全表声望",sum(t["cost"].get("prestige",0) for t in f.tech))):
                result=constrained_path(f,prepared,opt,z,tables.add,name,prestige)
                alternate[f"{name}/{z}"]=result
                tables.add("research_route_totals",option=opt,case=name,bonus=z,**result)
        compact=compact_test(f,style,caps,opt,tables)
        options.append(dict(option_id=opt,label=LABELS[k],evidence=MODEL,
                            params=dict(tier_caps=caps,layout=style,grid_id=tag,score=score),
                            key_outcomes=outcome(tables.data,opt,results,route)|{"prepared_tech_paths":alternate,
                                                                                "compact_T5_experiment":compact}))
    baseline=baseline_and_stress(f,layouts[selections[1][2]],tables)
    flags=redflags(tables.data,baseline,options)
    manifest=tables.save()
    metrics=dict(task_id="TASK-01",generated_at="2026-12-31T16:51:00+08:00",seed=seed,
                 sample_size=len(tables.data["fit_grid"]),sample_unit="确定性增长×配建格点；非随机或独立玩家数",
                 source_snapshots=dict(**f.counts,sha256=f.snaps),assumptions=ASSUMPTIONS,red_flags=flags,
                 evidence_types=[TEST,MODEL,DOC_E], baseline=baseline, validation=checks,
                 model_file_sha256={s:sha(HERE/s) for s in ("model.py","payback.py","research.py","reporting.py","run.py","verify.py","reproduce.sh")},
                 sweeps=[
                     dict(param_name="five_growth_caps_and_layout",values=dict(zip(TIERS,GRID))|{"layout":[0,1,2]},
                          results=tables.data["fit_grid"],evidence=MODEL),
                     dict(param_name="independent_bonus_and_city_count",values={"bonus":BONUSES,"cities":CITIES},
                          results=tables.data["research_eras"],evidence=MODEL),
                     dict(param_name="payback_by_tier",values=GRID,results=tables.data["growth_response"],evidence=MODEL),
                     dict(param_name="inverse_tier_caps",values={"min":1.01,"max":6,"step":0.01},results=tables.data["inverse_tier_ranges"],evidence=MODEL),
                     dict(param_name="military_point_count",values=list(range(1,11)),results=tables.data["military_curve"],evidence=MODEL),
                     dict(param_name="stress",values=["零金","极高人口","满工程师","极多奇观城"],results=tables.data["stress"],evidence=MODEL),
                     dict(param_name="full_detail_tables",values=list(manifest),results=list(manifest.values()),evidence=TEST)],
                 candidate_options=options,tables=manifest)
    (HERE/"metrics.json").write_text(json.dumps(metrics,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    write_summary(metrics)
    print("输出",len(manifest),"张表，共",sum(p["rows"] for p in manifest.values()),"行")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,required=True,help="确定性实验标识，不抽样")
    main(parser.parse_args().seed)
