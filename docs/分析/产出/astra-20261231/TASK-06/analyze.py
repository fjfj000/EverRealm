#!/usr/bin/env python3
"""TASK-06 独立数据包。先验证再发布；所有生成文件及暂存都在本任务目录内。"""
import argparse
import csv
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from logistics import PROFILES, coefficients, enumerate_graph, logistics, qtile, retention
from market import SCENES, affordable, deadlines_and_slippage, depth, effective, local_production, market_checks, quote, three_way
from recipes import scan
from verify import verify

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
MODEL, MEASURED, DOC="[模型推演]", "[实测脚本]", "[文档记载]"
FILES={key:f"docs/设定/{mod}/输入/{key}.json" for mod,key in (
    ("建筑","buildings"),("世界","world_map"),("贸易","trade_market"),("领地","territory_hierarchy"),
    ("资源","resources"),("职业","professions"),("兵种","units"),("势力","faction_status"),("领地","territory_status"))}
FILES.update(tech_tree="docs/科技/输入/tech_tree.json",one_time_actions="docs/一次性行动/输入/one_time_actions.json",
             policy="docs/政策/政策模块策划设计文档_v2.0.md")
for mod,doc in (("世界","跨城物流与战时支援侦查"),("贸易","贸易与市场定价")):
    for kind in ("策划","技术"):
        FILES[mod+kind]=f"docs/设定/{mod}/{doc}{kind}设计文档_v1.0.md"
FILES["建筑文档"]="docs/设定/建筑/建筑体系设计文档_v1.0.md"
CHECKS={f"check_{key}":f"docs/设定/{mod}/工具/check_{key}.py" for mod,key in
        (("世界","world_map"),("贸易","trade_system"),("职业","profession_system"),("建筑","economy_balance"))}


def load(seed):
    print(f"--seed {seed}；无随机抽样。输入 SHA-256：",flush=True)
    data, hashes={},{}
    for key,path in (FILES | CHECKS).items():
        blob=(ROOT/path).read_bytes()
        hashes[path]=hashlib.sha256(blob).hexdigest()
        print(hashes[path],path,flush=True)
        if path.endswith(".json"):
            data[key]=json.loads(blob)
        elif key=="policy":
            # 仅计第5/6节结构化表：通用行首为ID，府特色多一列府名。
            pat=r"^\| (?:\*\*[^|\n]+\*\* \| )?`([A-Z][A-Z_0-9]+)` \| [^|\n]+ \| [1-6] \|"
            data["policy_ids"]=set(re.findall(pat,blob.decode(),re.M))
    snapshots=dict(source_sha256=hashes,versions={key:v["version"] for key,v in data.items()
                                                  if isinstance(v,dict) and "version" in v},evidence=DOC)
    for key,sub,count in (("buildings","buildings",125),("professions","professions",15),("resources","resources",44),
                          ("tech_tree","techs",121),("units","units",14),("one_time_actions","actions",100),
                          ("trade_market","trade_goods",33),("world_map","nodes",130),("world_map","edges",269),
                          ("territory_hierarchy","counties",26),("territory_hierarchy","prefectures",5)):
        snapshots[sub+"_count"]=len(data[key][sub])
        assert snapshots[sub+"_count"]==count,(sub,snapshots[sub+"_count"])
    snapshots["policies_count"]=len(data["policy_ids"])
    assert snapshots["policies_count"]==109,snapshots["policies_count"]
    checks=[]
    for key,path in CHECKS.items():
        run=subprocess.run([sys.executable,"-B",str(ROOT/path)],capture_output=True,encoding="utf-8",check=True)
        checks.append(dict(check=key,exit_code=run.returncode,output=run.stdout.strip(),evidence=MEASURED))
    return data,snapshots,checks


def table(stage, name, rows, evidence=MODEL):
    path=stage/"tables"/(name+".csv")
    keys=list(rows[0])
    if "evidence" not in keys:
        keys.append("evidence")
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,keys,lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k:(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")) if isinstance(v,dict)
                                else v) for k,v in ({"evidence":evidence} | row).items()})
    return dict(path="tables/"+path.name,rows=len(rows),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),evidence=evidence)


def write_metrics(path, metrics):
    """顶层字段与明细行均可逐行读取；保持标准 JSON，避免整份扫描挤成单行。"""
    dump=lambda v:json.dumps(v,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    with path.open("w",encoding="utf-8") as f:
        f.write("{\n")
        for i,(k,v) in enumerate(metrics.items()):
            if i:
                f.write(",\n")
            f.write(dump(k)+":")
            if k!="sweeps":
                f.write(dump(v))
                continue
            f.write("[\n")
            for j,s in enumerate(v):
                if j:
                    f.write(",\n")
                meta={c:d for c,d in s.items() if c!="results"}
                f.write(dump(meta)[:-1]+',\"results\":[\n')
                f.write(",\n".join(dump(row) for row in s["results"]))
                f.write("\n]}")
            f.write("\n]")
        f.write("\n}\n")


def make_options(world, graphs, params, p, goods, best, worst):
    # 只改变待校准的四类基础日耗，不改战时2×、硬封顶和价格。所有候选共享样本与采购需求。
    tier=world["logistics_tiers"][1]
    routes=graphs[False]
    g=goods["food"]
    qty=SCENES["standard"][3]
    local=quote(qty,side="buy",price=g["base_price"]*p["trade_base_buy_to_sell_ratio"]*.97,
                depth=depth(g,2,p),q=0,p=p)
    def remote(n):
        return quote(n,side="buy",price=g["base_price"]*p["trade_base_buy_to_sell_ratio"]*.97/effective(1.35,p),
                     depth=depth(g,2,p),q=0,p=p)
    cap=affordable(local,remote)
    opts=[]
    for label,ident,scale in (("保守损耗","OPT_LIGHT",.8),("现行基线","OPT_BASE",1.),("偏硬核","OPT_HARD",1.2)):
        speed,logs=coefficients(params,tier,tier,1,True,scale)
        ret=[retention(r,speed,logs) for r in routes]
        flags=Counter(r["hops"] for r,v in zip(routes,ret) if v<qty/cap)
        totals=Counter(r["hops"] for r in routes)
        opts.append(dict(option_id=ident,label=label,params=dict(base_daily_loss_scale=scale,
                          common_scenario="T1_land/LT1/under_attack/food/standard",raw_war_mult=params["convoy_under_attack_loss_mult"]),
                         key_outcomes=dict(median_delivered_per_1000=qtile(sorted(math.floor(v*1000)/1000 for v in ret),.5),
                         local_market_cheaper_share=sum(flags.values())/len(routes),
                         first_majority_hop=next((h for h in sorted(totals) if 2*flags[h]>=totals[h]),None),
                         local_market_gold=local,self_gold=qty*best["food"]["unit_gold"],
                         extreme_material_ratio_unchanged=worst),evidence=MODEL))
    return opts


def main(seed):
    data,snap,baseline=load(seed)
    world,trade,profs=data["world_map"],data["trade_market"],data["professions"]
    b=data["buildings"]["buildings"]
    goods={g["id"]:g for g in trade["trade_goods"]}
    p={r["id"]:r["value"] for r in trade["trade_params"]}
    params,graphs,paths=enumerate_graph(world,data["territory_hierarchy"],data["tech_tree"])
    heat,convoy,by_hop=logistics(world,params,graphs)
    local,best,thermal=local_production(b,profs,goods)
    three,crossing,access=three_way(by_hop,goods,best,p)
    deadlines,controlled=deadlines_and_slippage(world,params,graphs,local,goods,p)
    pressure,slips=market_checks(goods,p)
    inv,recipes,finite,prof_list=scan(b,profs,goods,p)
    original=[r for r in inv if r["original_eligible"]]
    assert len(original)>0 and max(r["original_ratio"] for r in original)<1
    max_orig=max(original,key=lambda r:r["original_ratio"])
    top=max((r for r in recipes if r["worst_world_aura_ratio"] is not None),key=lambda r:r["worst_world_aura_ratio"])
    material_top=max((r for r in recipes if r["mode"]=="default" and r["specialist"]=="none"
                      and r["cross_corridor_ratio"] is not None),key=lambda r:r["cross_corridor_ratio"])
    finite_top=max(finite,key=lambda r:r["ratio"])
    pure_top=max((r for r in finite if r["mode"]=="default" and r["raw_eff"]<=2),key=lambda r:r["ratio"])
    incr_top=max((r for r in finite if r["increment_ratio"] is not None),key=lambda r:r["increment_ratio"])
    guard=[]
    inc_buildings={r["building"] for r in recipes if r["mode"]=="switch_increment"}
    for r in recipes:
        if r["worst_world_aura_ratio"] is None or (r["mode"]=="switch" and r["building"] in inc_buildings):
            continue
        # 仅用默认加工/净增量，不对免费基产征税；等比例提高全部加工投入是反推尺，不是拍板编辑源表。
        for scenario,col in (("current_peak","worst_world_aura_ratio"),("extra_output_140pct","extra_140pct_ratio")):
            for target in (.95,.98,1.):
                factor=max(1.,r[col]/target)
                guard.append(dict(building=r["building"],mode=r["mode"],profession=r["specialist"],scenario=scenario,
                                  target_ratio=target,before_ratio=r[col],required_input_factor=factor,after_ratio=r[col]/factor))
    opts=make_options(world,graphs,params,p,goods,best,top["worst_world_aura_ratio"])
    for opt,target in zip(opts,(1.,.98,.95)):
        gs=[r for r in guard if r["target_ratio"]==target and r["scenario"]=="current_peak"]
        opt["params"]["alternative_material_ratio_target"]=target
        opt["key_outcomes"]["largest_recipe_input_factor_if_guard_applied"]=max(r["required_input_factor"] for r in gs)
        opt["key_outcomes"]["peak_ratio_if_guard_applied"]=max(r["after_ratio"] for r in gs)
    checks=convoy+pressure
    t02={test:max(x["error"] for x in checks if x["test"]==test) for test in sorted({x["test"] for x in checks})}
    assert max(t02.values())<1e-9 and len(inv)==125 and len(prof_list)==15 and sum(r["new_bl04"] for r in inv)==7
    def heatrow(profile,tier,war,axis,key):
        return next(r for r in heat if (r["profile"],r["tier"],r["war"],r["axis"],r["key"])==(profile,tier,war,axis,key))
    named=[r for r in crossing if r["tier"]==1 and r["profile"]=="T1_land" and r["good"]=="food"]
    cap_check=[]
    for stage in (0,4):
        for ta,tb in ((0,0),(0,4),(2,2),(4,4)):
            speed,logs=coefficients(params,world["logistics_tiers"][ta],world["logistics_tiers"][tb],stage,True)
            for r in (graphs[stage==4][0],max(graphs[stage==4],key=lambda x:sum(x["road_days"]))):
                rate=retention(r,speed,logs)
                for n in (0,1,1000,1000000):
                    delivered=math.floor(n*rate)
                    assert 0<=delivered<=n and (n!=1 or delivered==0)
                    cap_check.append(dict(era=stage,source_tier=ta,dest_tier=tb,route=r["a"]+"/"+r["b"],
                                          speed_factor=speed,land_daily_loss=-math.expm1(logs[0]),
                                          sea_daily_loss=-math.expm1(logs[-1]) if stage>=2 else None,
                                          sent=n,delivered=delivered,retention=delivered/n if n else None))
    ratio0=p["trade_sell_mult_ceil"]/p["trade_buy_mult_floor"]
    results=dict(original_recipe_count=len(original),original_max=max_orig,extreme_default_top=material_top,
                 extreme_default_violations=sum(r["mode"]=="default" and r["specialist"]=="none" and
                    (r["cross_corridor_ratio"] or 0)>1 for r in recipes),
                 seasonal_slot_aura_top=top,batch_top=finite_top,default_cash_witness=pure_top,switch_increment_top=incr_top,
                 positive_batch_cases=sum(r["net_gold"]>0 for r in finite),
                 positive_batch_buildings=sorted({r["building"] for r in finite if r["net_gold"]>0}),
                 direct_resale_max_no_loss=ratio0,checks_max_abs=t02,thermal_shadow_per_w_s=thermal,
                 geography_counts=Counter(r["geography"] for r in graphs[False]),
                 sea_shortcut_pairs=sum(sum(s["road_days"])<sum(l["road_days"])-1e-10
                                        for l,s in zip(graphs[False],graphs[True])),evidence=MODEL)
    flags=[dict(severity="P0",metric="peak_default_recipe_revenue_over_inputs",observed=material_top["cross_corridor_ratio"],
                target_range=[0,1],note=f"{material_top['building']}；无耗跨城极值为上界，不能由原检查推出全域无套利。",evidence=MODEL),
           dict(severity="P1",metric="default_fully_costed_batch_at_raw_le_2",observed=pure_top["ratio"],target_range=[0,1],
                note=f"{pure_top['building']}/{pure_top['mode']}；已建可用产能、工人/火电/整数与滑点，仍非无限期盈利证明。",evidence=MODEL),
           dict(severity="P1",metric="baseline_wartime_remote_more_expensive_fraction",
                observed=opts[1]["key_outcomes"]["local_market_cheaper_share"],target_range=[0,1],
                note="同跳路线有重叠；不可把中位交叉点作为逐条路线的硬切换。",evidence=MODEL),
           dict(severity="P2",metric="legacy_batch_split_error_gold",observed=float(re.search(
               r"差值 = ([0-9.eE+-]+)",next(r["output"] for r in baseline if r["check"]=="check_trade_system")).group(1)),
                target_range=[0,1e-9],note="原自检放行阈值为1e-8；不是压力/物流T02失败。见本包独立精确积分。",evidence=MEASURED)]
    assumptions=[
        "全130端点假定为同势力且沿途均可通行；初始130个独立势力并非开局可互传。海网需航海志且所有上船港有运行船，陆网表示无船/禁航。无冬寒、拦截、易主、战态切换与抵达前交易。各场景是可达性或价格反事实，不是玩家频率。",
        "地图双向对称，枚举8385个非自环无序对，起终对称同成本；精确按耗时加权而非按跳最短；同价以小ID端出发的整条路径字典序裁决。科技累进T0→商帮→航海志→运筹→调度；并保留T2~4的纯陆对照。",
        "运输两端最高运行商业档的降耗/速度取均值。主矩阵取同档，两端不等见edge_cases；商帮只减陆耗，海基础0.008/日，运筹提速0.10，陆海分别减耗封顶0.70；UNDER_ATTACK全程日损×2，与全图大战行情不同。",
        "跨圆不是配置字段：严格口径为东西朝山/潘洲或南北嘉应/雷阳对向两府且10–15跳；另列全部10–15跳。实际同县/同府异县/跨府互斥。邻接1跳按所选最快路径；所有跳含4、9、>15都保留。",
        "运输以发1000为标准，段间不取整，仅到站floor；continuous是大批极限。1游戏日=2真实秒=86400世界秒。",
        "三路同时间同需求/同起始全势力q、2座运行商贸建筑、无节庆/大战行情、无行商；本地立即买，源城需买ceil(需求/R)，可用商品等级受同档两端门控。商帮对T1/T2另-3%；队列与港口不占报价深度。资本充足、成本优先。三组原始效率/共享压力/货量是检验情景，并非从地图推断的城价。",
        "自产假定既有一座可运行生产设施，基准产率足编，自有料、人员维持按100%基准卖价计机会成本，电力按火电原料+居民分摊，所有副品不抵扣；主表按最低成本选产线。限时表同时限制5/20/60日、T1只用EARLY建筑/T4三阶段、补给品须在本地市场档内，以单厂足量为准。未加折旧/新建/培训，不代表空城即时有货。",
        "原检只看默认sec_in/out全可标价（gold面值1），不含工人、电与Buff；非市场产出不猜价格，无投入采集不是买料加工。开关同时列整厂与相对不开的增量。仅本地1人1岗；材料包络取一座一个生产岗的乐观解释，多人员建筑现金批次保守按一名专业者覆盖1/同类岗位数份基产（现代渔船分4名水手）；两者均不叠同岗高低职业。工业/能源按cat加工程师封顶20%。",
        "极限包拆分同城180%渐近且sell≤0.92buy、异城1.90买/1.82卖无途耗乐观包络、四季×大战×享乐同时行情、指定岗位/光环及额外产出+60%/+140%敏感性（不宣称互斥政策可同开/最高可达）。黄金本身不乘贸易倍率。",
        "现金批次以有设施人手、已有30日保护线缓冲为条件，另付本批全部编制维持和所用火电份额；每个SKU采购先向上取整数，结束卖出向下取整数（余料不兑现），同SKU用采购后衰减压力；买黄金向上/卖向下取分。无产线外加成、合成链优化、设施资本成本；冷市单批不是长期均衡或实机漏洞。",
        "卖滑点取trade_market.json和策划v1.1的0.55地板；技术旧例的0.50及验收例0.90不会覆盖现行JSON的0.55和0.92。所有路线/配方是确定性模型，无MC置信区间；实测仅指脚本运行与分段核对。"]
    outs={"paths":paths,"retention_heatmap":heat,"market_access":access,"three_way_by_hop":three,
          "war_break_even":crossing,"production_unit_cost":local,"slippage_sweep":slips,
          "building_audit_125":inv,"recipe_stress":recipes,"fully_costed_batches":finite,
          "professions_15":prof_list,"t02_checks":checks,"edge_cases":cap_check,"baseline_checks":baseline,
          "deadline_three_way":deadlines,"controlled_market_sensitivity":controlled,"guard_candidates":guard}
    with tempfile.TemporaryDirectory(dir=HERE,prefix=".task06-") as tmp:
        stage=Path(tmp)
        (stage/"tables").mkdir()
        manifest={k:table(stage,k,v,MEASURED if k in ("t02_checks","baseline_checks") else MODEL) for k,v in outs.items()}
        sweeps=[]
        for name,rows,dims in (("retention_heatmap",heat,["profile","tier","war","axis","key"]),
                              ("war_break_even",crossing,["profile","tier","good","scene"]),
                              ("three_way_by_hop",three,["profile","tier","good","scene","hops"]),
                              ("deadline_three_way",deadlines,["profile","good","deadline_game_days"]),
                              ("controlled_market_sensitivity",controlled,["profile","good","hubs","q","quantity"]),
                              ("slippage_sweep",slips,["good","side","q","quantity","trade_buildings"]),
                              ("fully_costed_batches",finite,["building","mode","specialist","seconds","raw_eff"]),
                              ("guard_candidates",guard,["building","scenario","target_ratio"]),
                              ("building_audit_125",inv,["building"]),("recipe_stress",recipes,["building","mode","specialist"]),
                              ("professions_15",prof_list,["profession"])):
            # 无损列式序列压缩字段名；每行 evidence 继承结果集标签。更大的逐路明细按路径+SHA索引CSV。
            cols=list(rows[0])
            sweeps.append(dict(param_name=name,values={d:sorted(set(r[d] for r in rows)) for d in dims},
                               columns=cols+["evidence"],results=[[r[c] for c in cols]+[MODEL] for r in rows],evidence=MODEL))
        metrics=dict(task_id="TASK-06",generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     seed=seed,sample_size=len(graphs[False]),source_snapshots=snap,assumptions=assumptions,
                     red_flags=flags,sweeps=sweeps,candidate_options=opts,results=results,tables=manifest,
                     unit="时间=游戏日，价格=黄金，留存/比值=0至1或注明的倍率；sample_size为每张拓扑无序点对数",
                     price_scenarios={k:dict(source_raw=s,destination_raw=d,shared_pressure=q,target_units=n)
                                      for k,(s,d,q,n) in SCENES.items()})
        write_metrics(stage/"metrics.json",metrics)
        report=summary(results,heatrow,opts,named,checks,finite_top,manifest,flags,three,deadlines,controlled)
        (stage/"summary.md").write_text(report,encoding="utf-8")
        verify(stage)
        (HERE/"tables").mkdir(exist_ok=True)
        for f in sorted((stage/"tables").iterdir()):
            f.replace(HERE/"tables"/f.name)
        for name in ("summary.md","metrics.json"):
            (stage/name).replace(HERE/name)
    print(report)


def summary(results,heatrow,opts,named,checks,finite_top,manifest,flags,three,deadlines,controlled):
    top=results["extreme_default_top"]
    orig=results["original_max"]
    lines=["# TASK-06｜跨城补给、市场滑点与反套利复验","",
        f"**结论 [模型推演]：同品同一行情下常规跨城倒卖上界 {results['direct_resale_max_no_loss']:.4f}，但不能签发全量加工零套利。** "
        f"旧检实际命中 {results['original_recipe_count']} 条默认配方，最高 {orig['building']}={orig['original_ratio']:.4f}；"
        f"仅换至跨城价格走廊无途耗上界，就有 {results['extreme_default_violations']} 条默认配方越过 1，最高 {top['building']}={top['cross_corridor_ratio']:.4f}。"
        "同品走廊不能证明跨品加工无利，且不覆盖跨季囤货。",
        "", "## 1. 路线与留存 [模型推演]",
        f"130 城、269 边；每图完整枚举 8,385 对。真实归属分解：同县 {results['geography_counts']['same_county']}、同府异县 {results['geography_counts']['same_pref_other_county']}、跨府 {results['geography_counts']['cross_pref']}。"
        f"开放全部合格港后 {results['sea_shortcut_pairs']} 对严格缩短。下表均为双端无商贸建筑、最快耗时路；留存是**实收整数/发运 1,000**。", "",
        "|范围（路线数）|无科技陆路 P50 日|平时留存 P10/P50/P90|受攻留存 P10/P50/P90|",
        "|---|---:|---|---|"]
    for tag in ("adjacent_1","same_county_2_3","cross_pref_5_8","opposite_pref_10_15"):
        a,z=[heatrow("T0_land",0,w,"requested",tag) for w in (0,1)]
        fmt=lambda row:" / ".join(f"{row['delivered_1000_'+x]:.1%}" for x in ("p10","p50","p90"))
        lines.append(f"|{tag}（{a['n']}）|{a['days_p50']:.2f}|{fmt(a)}|{fmt(z)}|")
    e=heatrow("T4_sea",4,1,"all","all")
    lines+=["",f"满物流、双端展览中心、海陆可选：战时全图留存 P50 **{e['delivered_1000_p50']:.1%}**，P10 {e['delivered_1000_p10']:.1%}。"
            "商帮只减陆耗，各路分别封顶；T2–T4无船退回陆图。四档请求区间不是全体分箱；逐跳、真实区划交叉和海/陆实走情况见 `retention_heatmap.csv`。", "",
            "## 2. 买料运入、当地市场、自产 [模型推演]",
            "T1商帮、两端小市集、目标受攻，食物示例。比较同一需求与全势力共享初始压力；远购补足整数量，市价含批量滑点与黄金进位。多数跳=该跳至少一半路径本地采购严格便宜，不是每条路线硬界。", "",
            "|情景（源/本地原始效率；q；到货）|当地购金|自产机会成本金|最早任一 / 多数 / 此后持续多数跳|",
            "|---|---:|---:|---|"]
    for x in named:
        h=lambda k:"无" if x[k] is None else str(x[k])
        lines.append(f"|{x['scene']}（{x['src_raw']}/{x['dst_raw']}；{x['q']}；{x['quantity']}）|{x['local_market_gold']:.2f}|{x['self_gold']:.2f}|"
                     f"{h('first_any')} / {h('first_majority')} / {h('sustained_majority')}|")
    example=next(r for r in three if r["profile"]=="T1_land" and r["tier"]==1 and r["good"]=="food" and r["scene"]=="standard" and r["hops"]==3)
    urgent=next(r for r in deadlines if r["profile"]=="T1_land" and r["good"]=="food" and r["deadline_game_days"]==20)
    uranium=[r for r in controlled if r["profile"]=="T4_sea" and r["good"]=="uranium" and r["q"]==0 and r["hubs"]==2]
    witness=results["default_cash_witness"]
    lines+=["",f"标准例，3跳下中位路线：源购发 **{example['src_sent_median']}** 到100，花 {example['remote_gold']:.2f} 金；本地买 {example['local_market_gold']:.2f} 金；既有 `{example['self_producer']}` 自产 {example['self_gold']:.2f} 金、需 {example['self_days']:.2f} 游戏日。"
            f"若限 **20日**，只许前期已有产线，小果园不合格，最低可行自产 `{urgent['self_building']}` 花 {urgent['self_gold']:.2f} 金；{urgent['on_time_remote_pairs']}/8385 条路线能准时到。"
            "生产成本含本地原料机会成本、人员与火电份额，不含新建设施。"
            "33种商品按商贸档门控，0档只能调库存，不能常规买；不同深度/压力/批量的双向滑点见 `slippage_sweep.csv`。",
            f"固定两城原始效率1.35/1.00、2个商贸建筑、共享q=0，铀单（T4双端展览）从25增到100/1000件，源购还能打平当地价所需留存率分别为 "
            + " / ".join(f"{r['retention_needed']:.1%}" for r in uranium)+"；已饱和后平均滑点的边际影响不再线性增加。",
            "", "## 3. 加工红灯与可校准选项",
            f"- [实测脚本] 4个权威自检通过。旧贸易检查打印的“32厂”是固定文案，实际枚举数见上；其拆1000单误差 {flags[-1]['observed']:.2e} 金，大于文档1e-9、低于旧脚本1e-8放行线。",
            f"- [模型推演] 125座全部分类、含7座新增；5个开关分别复核，产量增强开关另算相对默认增量。15职业全查：直产科学/信仰不可卖，岗位只作用于绑定建筑，工程师光环做限幅上界。新增7座本身均无可直接变现的加工产出。",
            f"- [模型推演] 整数批次（全部原料、人员维持和耗电另购，库存保护额已留足）有 **{results['positive_batch_cases']}** 组净金>0，涉及 {len(results['positive_batch_buildings'])} 座。最高样本 `{finite_top['building']}` / {finite_top['mode']} / {finite_top['specialist']}，"
            f"原始效率 {finite_top['raw_eff']}，{finite_top['seconds']} 真实秒，支出 {finite_top['spent_gold']:.2f}、收入 {finite_top['earned_gold']:.2f}、比值 **{finite_top['ratio']:.4f}**。"
            "经营有利润不等于裸市场无成本刷金；优先复核原料驱动的净增量，区分既有免费基产与开关新增收益。",
            f"- [模型推演] **不靠免费基产的默认配方反例**：`{witness['building']}`，单城原始效率 {witness['raw_eff']:.2f}、{witness['seconds']} 真实秒，"
            f"原料及维持实付 {witness['spent_gold']:.2f} 金、卖得 {witness['earned_gold']:.2f} 金，净 **+{witness['net_gold']:.2f}**（{witness['ratio']:.4f}×）。"
            "开关档同厂同职对照的增量收支另列 `fully_costed_batches.csv`。",
            "- [模型推演] 三案仅改变四种基础日耗，硬规则2×不动。在同一T1小市集食物标准情景下：",
            "", "|损耗方案|受攻P50实收率|当地买更便宜的点对占比|首个多数跳|","|---|---:|---:|---:|"]
    for opt in opts:
        o=opt["key_outcomes"]
        lines.append(f"|{opt['label']} ×{opt['params']['base_daily_loss_scale']}|{o['median_delivered_per_1000']:.1%}|{o['local_market_cheaper_share']:.1%}|{o['first_majority_hop']}|")
    errors=results["checks_max_abs"]
    lines+=["","调高途耗无法修复同城加工。`guard_candidates.csv` 逐配方反推将可卖**增量**对买料比限制至0.95/0.98/1.00所需投入倍率，区分现有价格/职业包络与额外+140%产率压力，不削减免费基产；均非改表建议终值。",
            "", "## 复现与边界",
            f"[实测脚本] T02整段 vs 100段：混合道路留存最大绝对差 {errors['convoy']:.2e}，全33商品压力 {errors['market_pressure']:.2e}；"
            f"独立拆单积分误差 {errors['batch_vs_1000']:.2e} 金（舍入前）。未接入游戏运行时。两端同势力、沿途通行、海港有船、无易主或冬季阻滞；抢运2×不默认触发全图大战行情。",
            "",f"任意目录 `bash /绝对路径/TASK-06/reproduce.sh`，仅依赖 Python 3.9+ 标准库。`metrics.json` 包含来源 SHA、证据、假设、扫描及 {len(manifest)} 张表的行数/摘要。"
            " `paths.csv` 保留每条边与县府归属；`war_break_even.csv` 空阈值=图上未发生；`three_way_by_hop.csv` 是三路同口径金价；`building_audit_125.csv`、`recipe_stress.csv`、`fully_costed_batches.csv` 由覆盖清单追到具体算例。",""]
    return "\n".join(lines)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,required=True)
    main(parser.parse_args().seed)
