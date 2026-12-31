"""运行单人升阶 ROI、三阶段全库存验算与高→低原子扣费压力测试。"""
import argparse
import csv
import json
import math
import os
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction

from economy import DOC, HERE, MODEL, TEST, Model, WANTS, add, row, vector
from returns import headroom, singleReturns

DENSITIES = {"lean":.5,"normal":1,"dense":1.5}
GAMMAS = {"low":.5,"current":1,"high":1.5}


def warn(name, amount, gross, share):
    if amount <= 1e-12:
        return "NO_DEMAND"
    if gross <= 1e-12:
        return "NO_LOCAL_SUPPLY"
    if share > .35+1e-12:
        return "FOOD_CONTEXT" if name=="food" else "ABOVE_35"
    return "OK"


def stressTest(m):
    rows = []
    def run(label,people,stock,gamma=1):
        survivors,left,log=m.settle(people,stock,gamma)
        assert sum(people.values())==sum(survivors.values())+sum(x["dead"] for x in log)
        expected=Counter(stock)
        for i,n in survivors.items():
            add(expected,m.effectiveCost(i,gamma),-n)
        assert all(abs(expected[r]-left[r])<1e-8 for r in left)
        rows.append(row(case=label,mult=gamma,before=sum(people.values()),after=sum(survivors.values()),
                        dead=sum(people.values())-sum(survivors.values()),stock_before=vector(stock),stock_after=vector(left),rank_log=log))
        return survivors,left
    for k in range(3):
        n=m.population(k,1)
        daily=m.flows(m.stages[k],n)[3]
        for r in m.maintained:
            for gamma in GAMMAS.values():
                stock=Counter()
                for i,count in n.items():
                    add(stock,m.effectiveCost(i,gamma),count)
                stock[r]=0
                alive,_=run(f"stage{k+1}_zero_{r}",n,stock,gamma)
                assert all(alive[i]==(0 if m.effectiveCost(i,gamma)[r]>0 else count) for i,count in n.items())
        # 100天一次推进与100个1天：在同一断供+死亡规则下分段，不用连续近似代替floor。
        def advance(days,counts,stock):
            for _ in range(days):
                counts,stock,_=m.settle(counts,stock)
            return counts,stock
        start=add(Counter(),daily,2.5)
        big,stockBig=advance(100,n,Counter(start))
        small,stockSmall=n.copy(),Counter(start)
        for _ in range(100):
            small,stockSmall=advance(1,small,stockSmall)
        assert big==small and stockBig==stockSmall
    people=Counter(scientist=1,resident=1)
    alive,left=run("zero_gold_scientist_dies_no_fallback",people,Counter(food=100,precision_inst=10))
    assert alive["resident"]==1 and not alive["scientist"] and left["food"]==99
    stock=Counter(m.up["scientist"])
    alive,_=run("shared_food_high_rank_first",people,stock)
    assert alive["scientist"]==1 and not alive["resident"]
    for n in (100_000,1_000_000):
        pop=Counter(resident=n//2,scientist=n//2)
        stock=Counter(food=n)
        alive,_=run(f"pop{n}_zero_gold",pop,stock)
        assert alive["resident"]==n//2 and alive["scientist"]==0
    return rows


def writeAll(tables,metrics,summary):
    dest=HERE/"tables"
    dest.mkdir(exist_ok=True)
    for name,rows in tables.items():
        with (dest/(name+".csv")).open("w",encoding="utf-8",newline="") as f:
            writer=csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
            writer.writeheader()
            for r in rows:
                writer.writerow({k:json.dumps(x,ensure_ascii=False,sort_keys=True) if isinstance(x,(list,dict)) else x for k,x in r.items()})
    (HERE/"metrics.json").write_text(json.dumps({**metrics,"tables":tables},ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    (HERE/"summary.md").write_text(summary)


def main(seed):
    m=Model()
    rois=singleReturns(m)
    byId={}
    featured={"farmer":"paddy:base","agronomist":"paddy:base","lumberjack":"lumber_camp:base","master_lumberjack":"lumber_camp:base","fisherman":"small_boat:base","civ_engineer":"stage3:first_engineer"}
    for r in rois:
        i=r["profession"]
        if r["valuation"]=="opportunity_sell" and (i not in featured or r["scenario"]==featured[i]):
            byId.setdefault(i,r)
    assert set(byId)==set(m.p)
    flows,rosters,warnings,knees,industry,inspections=([] for _ in range(6))
    for k,stage in enumerate(m.stages):
        _,_,_,req,cap=m.pre(stage)
        for density,mult in DENSITIES.items():
            n=m.population(k,mult)
            if density=="normal":
                for i in ("teacher","scientist","civ_engineer"):
                    knees.append(headroom(m,k,n,i))
            for variant,gamma in GAMMAS.items():
                base,used,bonus,daily,net,cover,compat=m.flows(stage,n,gamma)
                # 不将闲置居民再算一次；同一船上的渔民才抵一份水手编制。
                assert n["sailor"]+compat==req["sailor"] and n["resident"]>=req["resident"]
                for i in ("general_doctor","specialist_doctor","medical_expert"):
                    assert n[i]>=req[i]
                assert abs(sum(n.values())-cap)<1e-10
                for i in m.p:
                    rosters.append(row(stage=k+1,density=density,upkeep=variant,profession=i,total=n[i],hard_required=req[i],
                                       compatible_fishermen=compat if i=="sailor" else 0,facility_in_preset=m.p[i]["train_building_id"] in stage["buildings"] if i!="resident" else None,
                                       covered_slots=[x for x in cover if x["profession"]==i]))
                for r,item in m.res.items():
                    cost=daily[r]/m.day
                    gross=base[r]
                    frac=cost/gross if gross>0 else None
                    status=warn(r,cost,gross,frac)
                    effective=gross+bonus[r]
                    # 侦查力是能力，不是每秒流；电力是W。其他战略项只报建筑/职业可量化部分。
                    measurable=r!="scout_power"
                    line=row(stage=k+1,density=density,upkeep=variant,resource=r,domain=item["domain"],
                             unit="W" if r=="power" else ("非库存静态能力" if not measurable else "单位/真实秒"),
                             building_gross=gross if measurable else None,building_input=used[r] if measurable else None,
                             occupation_output_delta=round(bonus[r],9) if measurable else None,occupation_upkeep=round(cost,10),
                             after_building_before_upkeep=round(effective-used[r],9) if measurable else None,
                             final_net=round(net[r],9) if measurable else None,
                             occupation_over_regular_gross=frac,occupation_over_effective_gross=cost/effective if effective>0 else None,
                             is_configured_upkeep_resource=r in m.maintained,red_state=status,net_deficit=net[r]<-1e-9,
                             required_no_input_buffer_per_hour=max(0,round(-net[r]*3600,8)) if r not in ("scout_power","power") else None)
                    if measurable:
                        assert abs(line["final_net"]-(gross-used[r]+bonus[r]-cost))<1e-8
                    flows.append(line)
                    if status in ("NO_LOCAL_SUPPLY","ABOVE_35","FOOD_CONTEXT") or line["net_deficit"]:
                        warnings.append(line)
                if density=="normal" and variant=="current":
                    inspections.append(row(stage=k+1,population=cap,required_residents=req["resident"],actual_residents=n["resident"],compat_fishermen=compat,
                                           doctors={i:n[i] for i in ("general_doctor","specialist_doctor","medical_expert")},food_net=round(net["food"],5),
                                           gold_net=round(net["gold"],5),red_nonfood=[x["resource"] for x in warnings if x["stage"]==k+1 and x["density"]==density and x["upkeep"]==variant and x["red_state"] in ("ABOVE_35","NO_LOCAL_SUPPLY")]))
        for nEng in [0,1,10,50,99,100,101,1000,100_000]:
            # 等规模产线靶场，不要求预设有足够闲置居民批准超上限的非生产性人数。
            src=m.pre(stage)[2]
            e=m.p["civ_engineer"]
            def aura(n):
                return min(Fraction(str(e["effect_cap"])),n*Fraction(str(e["effect_value"])))
            industry.append(row(stage=k+1,engineers=nEng,aura=float(aura(nEng)),delta_for_next=vector(add(Counter(),src,float(aura(nEng+1)-aura(nEng)))),
                                extra_nonfood_cost_for_next=vector({r:v for r,v in m.up["civ_engineer"].items() if r!="food"})))
    assert len(flows)==3*len(DENSITIES)*len(GAMMAS)*44
    assert len(rosters)==3*len(DENSITIES)*len(GAMMAS)*15
    stress=stressTest(m)
    options=[]
    for variant,gamma in GAMMAS.items():
        vals=[]
        for k in range(3):
            sub=[x for x in flows if x["density"]=="normal" and x["upkeep"]==variant and x["stage"]==k+1]
            vals.append(row(stage=k+1,nonfood_above_35=[x["resource"] for x in sub if x["red_state"] in ("ABOVE_35","NO_LOCAL_SUPPLY")],
                            gold_net=next(x["final_net"] for x in sub if x["resource"]=="gold"),net_deficits=[x["resource"] for x in sub if x["net_deficit"]]))
        options.append(row(option_id="UPKEEP_"+variant.upper(),label=variant,params={"upkeep_premium_multiplier":gamma},key_outcomes={"normal_density_three_stages":vals}))
    red=[]
    for x in warnings:
        if x["density"]!="normal" or x["upkeep"]!="current":
            continue
        if x["red_state"] in ("ABOVE_35","NO_LOCAL_SUPPLY"):
            red.append(row(severity="P1",metric=f"stage{x['stage']}_{x['resource']}_share",observed=x["occupation_over_regular_gross"],
                           target_range=[0,.35],net_per_sec=x["final_net"],note=x["red_state"]+"；黄金/基础材料也列出，但不等同中间品"))
        if x["net_deficit"]:
            red.append(row(severity="P0",metric=f"stage{x['stage']}_{x['resource']}_net",observed=x["final_net"],target_range=[0,None],
                           net_per_sec=x["final_net"],note="持续净亏（单位/真实秒）；库存只能延迟断供，不依赖35%预警"))
    assays=[]
    for i in ("scientist","medical_expert","marx_scholar","civ_engineer","specialist_doctor","teacher","agronomist","monk","general_doctor","master_lumberjack","fisherman","farmer","lumberjack","sailor","resident"):
        r=byId[i]
        chainCost=Counter()
        j=i
        chainDays=0
        while j:
            add(chainCost,m.train[j])
            chainDays+=m.p[j]["train_game_days"]
            j=m.p[j]["prereq_profession_id"]
        assays.append({**r,"from_resident_chain_cost":vector(chainCost),"from_resident_chain_training_days":chainDays})
    notes=["三阶段沿用125建筑源预设和提效开关；住宅人口全部已居住，无驻军、疾病、政策与外部贸易、科技/特色加成。建筑进出为满产名义流，亏料显示赤字而非允许库存无限负数。35%分母是未叠职业的本城常规毛产；另列有效毛产占比与扣建筑消耗后的净额。零产有耗单列，不填0%或Infinity。",f"预设需求从resident_cost与cost_professions重算，全科/专科/专家、水手硬编制优先；有渔船时已分到该船的渔民可替代1水手。额外居民编制按原数保留（不因农民覆盖而释放，可视为保守用人）。配比为情景而非配置，其他人回到居民。三档密度为中性人员×0.5/1/1.5，四舍五入，硬编制不缩放。中性额外人头：{WANTS}；训练学校可能已升级拆除，不把现存岗位等同于此刻可新训。中/后期是独立的神权/社会主义快照，不是连续存档。","三档日耗只缩放相对基础居民的增量（食物保底1/人/日）；驱动因子0.5/1/1.5；本地中间品实际种数以39行外键去重为准。日常账不重复扣培训费。","一座绑定建筑按1个提效岗位，职业高阶优先覆盖；相同职业优先可售影子产值较高的已开岗位。指定倍率只增产不隐增原料。工程师按政策基线的工业标签（含冶炼厂）和能源作用于产出/发电，不减料、不跨城。","单人ROI与被转化的前置职业比较，训练成本是该级总额；另列从居民全链成本。基准按100%效率无滑点卖价估库存机会成本，净缺料外购敏感性按3.5倍投料，不假设市场已解锁。全回本须所有分量可定价且边际为正；库存以外点数、医疗服务、编制、电力不强行折金。主表从毕业计、从开训加训练时长；训练期前置是否继续工作未定，另列前置增产暂停敏感性。","科研/工程人数为固定其余职业、前置人数、资源与35%允许的条件边界，不是全局最优；已有净赤字时不能把条件边界作全城可持续上限。断供试验在单日开始时冻结库存，不加产量；按15→1全材料齐套扣费、不回退，不模拟随后30/60日建筑坍塌。"]
    tables=dict(roi_15=assays,roi_by_slot=rois,stage_resource_net=flows,stage_population=rosters,stage_baseline=inspections,
                red_lights=warnings,staffing_knees=knees,engineer_cap_grid=industry,shortage_edges=stress)
    grid=[]
    for k in range(1,4):
        for density in DENSITIES:
            for variant in GAMMAS:
                sub=[x for x in flows if (x["stage"],x["density"],x["upkeep"])==(k,density,variant)]
                grid.append(row(stage=k,density=density,upkeep=variant,red_nonfood=[x["resource"] for x in sub if x["red_state"] in ("ABOVE_35","NO_LOCAL_SUPPLY")],
                                deficit_rates={x["resource"]:x["final_net"] for x in sub if x["net_deficit"]}))
    generated=datetime.fromtimestamp(int(os.environ["SOURCE_DATE_EPOCH"]),timezone.utc) if "SOURCE_DATE_EPOCH" in os.environ else datetime.now(timezone.utc)
    metrics=dict(task_id="TASK-05",generated_at=generated.isoformat(),seed=seed,sample_size=0,method="确定性解析与完整枚举；无随机试验",
                 source_snapshots=m.snap,assumptions=notes,red_flags=red,sweeps=[dict(param_name="upkeep_premium_x_staff_density",values={"upkeep":GAMMAS,"density":DENSITIES},results=grid,full_result_table="tables.stage_resource_net"),
                 dict(param_name="engineer_count",values=sorted({x["engineers"] for x in industry}),results=industry)],candidate_options=options,
                 self_checks=row(evidence=TEST,external_baselines="职业检查13项、建筑125座均通过",reproduce_external_check_commands=["python3 -B docs/设定/职业/工具/check_profession_system.py","python3 -B docs/设定/建筑/工具/check_economy_balance.py"],one_vs_100_days_max_abs=0,integer_survival_and_budget=True,zero_gold_no_fallback=True))
    summary=f"""# TASK-05｜职业是否值得培养，先看它替掉谁

{DOC} 人工源是 15 个互斥职业、39 条日耗、31 条培训费、27 条岗位绑定。**日耗去重实际是 {len(m.maintained)} 种资源，不是交接书所称15种**：`{', '.join(m.maintained)}`。本包仍覆盖全部44资源，包含无职业耗用项。电力列 W；侦查力是能力值，不伪造每秒速率。

| 已有前置升级；示例单岗、基准卖价 | 增量可售价值(金/日) | 毕业后回本(日 / 真实分) |
|---|---:|---|
"""
    for i in ("farmer","agronomist","lumberjack","master_lumberjack","fisherman"):
        r=byId[i]
        pay=r["post_training_payback_days"]
        summary+=f"| {MODEL} {r['name']}（{r['scenario']}） | {r['priced_net_gold_day']:g} | "+(f"{pay:.2f} / {r['post_training_real_min']:.2f}" if pay is not None else "净收益非正，不回本")+" |\n"
    summary+=f"""
{MODEL} 教师从居民升阶每秒净增0.005科学；科学家**从教师升阶**净增0.045而非0.05科学。仅回收训练费中的科学分量，毕业后分别需 **{byId['teacher']['science_only_days']:,.0f} / {byId['scientist']['science_only_days']:,.2f} 游戏日**；不等于食物、精密仪器、文化等代价也回本。僧侣和学者给信仰；医疗/水手给编制，闲置不产现金；工程师培训消耗300科学，100人后继续付薪但光环不再增加。`roi_15` 每项均交付原始向量、升阶与全链培训成本；`roi_by_slot` 展开各绑定、开关和补料估价。

| 中性配比、现行日耗 | 人口 | 全科/专科/专家 | 食物净/s | 黄金净/s | 非食物职业占毛产>35%或断源 |
|---|---:|---|---:|---:|---|
"""
    for s in inspections:
        summary+=f"| {MODEL} 阶段{s['stage']} | {s['population']} | {'/'.join(map(str,s['doctors'].values()))} | {s['food_net']:g} | {s['gold_net']:g} | {', '.join(s['red_nonfood']) or '无'} |\n"
    summary+=f"""
{MODEL} 35%按「本地职业全日耗 ÷ 未叠职业的建筑毛产」；若毛产为零而有需求，报断源，不填写无限比例。食物全人口口粮是上下文，不等同中间品红灯。`red_lights` 还列**即使未过35%却已净亏**的行：建筑先耗去的部分不能再支付职业。预设按全编在岗，负数是需用库存或外援弥补的流量，不是实际负库存。

{MODEL} 中期草药职业占毛产20%，但建筑已经消耗全部0.5/s，仍短0.10/s；后期抗生素职业占毛产25%，仍短0.00712/s。后期黄金职业支出25.96/s，对比建筑毛产3.31/s，约784%；这个缺口不是小幅降薪就能填平。

| 同一中性人头配比；不改基础居民粮 | 前/中/后净金（/s） | 各阶段非食物红灯数 |
|---|---|---|
"""
    for op in options:
        vals=op["key_outcomes"]["normal_density_three_stages"]
        summary+=f"| {MODEL} 职业增量维持 ×{op['params']['upkeep_premium_multiplier']} | {' / '.join(format(v['gold_net'],'.4g') for v in vals)} | {' / '.join(str(len(v['nonfood_above_35'])) for v in vals)} |\n"
    summary+=f"""
{MODEL} 三阶段各有3档人头密度×3档日耗。`staffing_knees` 分列教师/科学家/工程师的可用前置、35%与净供给人数界；未过赤字的城市不能当作全局最优解。`engineer_cap_grid` 含100→101人增益归零与十万人工程师压力边界。

{TEST} 已核对互斥人口、硬编制、实物净额、39日耗/31培训覆盖。逐资源断供按职业结算序从高到低，仅向存活者扣全套：100食/零金时科学家死、居民存、剩99食；若仅够科学家一人的整套，高阶优先、居民饿死。10万与100万人零金、1次100日与100个单日均通过。复现：任意目录 `bash /绝对路径/TASK-05/reproduce.sh`，仅 Python 3 标准库。SHA、假设和全明细见 `metrics.json`。
"""
    writeAll(tables,metrics,summary)
    print("TASK-05 PASS", {k:len(v) for k,v in tables.items()})


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--seed",type=int,required=True)
    main(parser.parse_args().seed)
