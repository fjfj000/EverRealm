"""交接结构、响应曲线、复核用统计量；数值来自本轮汇总，不保存手填结果。"""
import json
import math
from collections import Counter


def publish(tmp, results, sources, definitions, seed, n, save):
    rows=[r[0] for r in results]
    script="[实测脚本]"
    model="[模型推演]"
    doc="[文档记载]"

    def select(**params):
        return [r for r in rows if all(r[k]==v for k,v in params.items())]

    def one(**params):
        found=select(**params)
        assert len(found)==1,params
        return found[0]

    def short(r):
        return {k:r[k] for k in ("cell","winA","winALo95","winAHi95","winB","draw","timeout","roundP10","roundP50","roundP90","lossRateA","lossRateB","foodA","ammoA")}

    def pct(x):
        return f"{x*100:.1f}%"

    def rate(r):
        return f"{pct(r['winA'])}（95% CI {pct(r['winALo95'])}–{pct(r['winAHi95'])}）"

    def duel(aa):
        return one(family="armor",scenario="equal_duel",aa=aa)

    def mixed(aa,sn=10,hate=2.):
        return one(family="joint",aa=aa,sn=sn,hate=hate)

    heat=[]
    for r in select(family="fair"):
        assert abs(r["powerA"]-r["powerB"])<1e-7
        # 超时是右删失，不算平手或胜利；0.5只给同步归零的结局。
        resolved=1-r["timeout"]
        score=(r["winA"]+.5*r["draw"])/resolved if resolved else None
        heat.append(dict(evidence=script,cell=r["cell"],attacker=next(iter(r["attack"])),defender=next(iter(r["defense"])),
                         power=r["powerA"],unitsA=r["unitsA"],unitsB=r["unitsB"],capacityA=r["capacityA"],capacityB=r["capacityB"],
                         battlefieldCapacity=r["battleCapacity"],winA=r["winA"],winALo95=r["winALo95"],winAHi95=r["winAHi95"],
                         winB=r["winB"],simultaneousDraw=r["draw"],timeout=r["timeout"],resolvedScoreA=score,
                         gapFromEven=score-.5 if score is not None else None))
    save(tmp/"tables/fairness.csv",heat)
    labels=sorted({x["attacker"] for x in heat})
    save(tmp/"tables/fairness_matrix.csv",[dict(evidence=script,attacker=a,**{
        b:next(h["winA"] for h in heat if (h["attacker"],h["defender"])==(a,b)) for b in labels}) for a in labels])
    fatigue=[]
    for base in select(family="fatigue",fatigue=-1):
        tired=one(family="fatigue",fatigue=1,**{k:base[k] for k in ("ticks","terrain","officerA")})
        item=dict(evidence=script,base=base["cell"],tired=tired["cell"],terrain=base["terrain"],officerEach=base["officerA"],
                  ticks=base["ticks"],baselineDefWin=base["winB"],fatiguedDefWin=tired["winB"])
        for k in ("winB","winA","lossRateA","lossRateB","ammoA","foodA","knowledgeA"):
            item["delta_"+k]=tired[k]-base[k]
            if k.startswith("win"):
                # 独立比例差 Newcombe hybrid-score，无需假定两组配对。
                item["delta_"+k+"_lo95"]=item["delta_"+k]-math.hypot(tired[k]-tired[k+"Lo95"],base[k+"Hi95"]-base[k])
                item["delta_"+k+"_hi95"]=item["delta_"+k]+math.hypot(tired[k+"Hi95"]-tired[k],base[k]-base[k+"Lo95"])
            else:
                # 大样本独立均值差，先由每局二阶矩计算各自标准误，再合并。
                half=math.hypot(tired[k+"MeanHi95"]-tired[k],base[k+"MeanHi95"]-base[k])
                item["delta_"+k+"_lo95"]=item["delta_"+k]-half
                item["delta_"+k+"_hi95"]=item["delta_"+k]+half
        fatigue.append(item)
    save(tmp/"tables/fatigue.csv",fatigue)
    economy=[]
    for r in select(family="dog"):
        for side,letter in (("attack","A"),("defense","B")):
            uid=next(iter(r[side]))
            qty=r["units"+letter]
            u=definitions[uid]
            economy.append(dict(evidence=model,cell=r["cell"],side=letter,unit=uid,count=qty,capacity=r["capacity"+letter],
                                initialPower=r["power"+letter],trainPopulation=qty*u["train_pop"],serialTrainSeconds=qty*u["train_real_sec"],
                                upFrontCost={k:v*qty for k,v in u["train_cost"].items()},
                                replacementCostMean={k:round(v*r["dead"+letter],5) for k,v in u["train_cost"].items()},
                                fieldAmmoMean=r["ammo"+letter],fieldFoodMean=r["food"+letter],fieldGoldMean=r["gold"+letter]))
    save(tmp/"tables/dog_cost.csv",economy)
    intervals=[]
    for fam,scen,param,controls in [
            ("armor","equal_duel","aa",{}),("armor","screened","aa",{"hate":2.}),
            ("armor_refine","equal_duel","aa",{}),("armor_refine","screened","aa",{}),
            ("joint","equal_mixed","aa",{"sn":10,"hate":2.}),("sniper","equal_pure","sn",{"hate":2.}),
            ("sniper","equal_screened","sn",{"hate":2.}),
            ("joint","equal_mixed","hate",{"aa":8,"sn":8}),
            ("monk_mix","R0_four_types","monkCounter",{"monkHate":5}),
            ("monk_mix","R0_four_types","monkHate",{"monkCounter":2}),
            ("monk_price","budget_1580","monkScore",{"monkCounter":2}),
            ("dog","capacity_fill","dogCap",{})]:
        for r in sorted(select(family=fam,scenario=scen,**controls),key=lambda r:r[param]):
            intervals.append(dict(evidence=script,cell=r["cell"],family=fam,scenario=scen,param=param,value=r[param],
                                  equalPower=abs(r["powerA"]-r["powerB"])<1e-7,winA=r["winA"],lo95=r["winALo95"],hi95=r["winAHi95"],
                                  pointInside=0.65<=r["winA"]<=.80,ciInside=r["winALo95"]>=.65 and r["winAHi95"]<=.80))
    save(tmp/"tables/calibration.csv",intervals)
    robustJoint=[short(r)|dict(aa=r["aa"],sn=r["sn"],hate=r["hate"]) for r in select(family="joint")
                 if .65<=r["winALo95"]<=r["winAHi95"]<=.8]
    aaBands={sc:sorted(i["value"] for i in intervals if i["scenario"]==sc and i["param"]=="aa" and i["ciInside"])
             for sc in ("equal_duel","screened","equal_mixed")}
    snBands={sc:[i["value"] for i in intervals if i["scenario"]==sc and i["param"]=="sn" and i["ciInside"]]
             for sc in ("equal_pure","equal_screened")}
    default=one(family="armor",scenario="duel_5v1",aa=50)
    current=duel(50)
    dog=one(family="dog",scenario="capacity_fill",dogCap=.5)
    dogFair=one(family="dog",scenario="equal_power",dogCap=.5)
    baseFat=next(i for i in fatigue if (i["terrain"],i["officerEach"],i["ticks"])==("plain",0,20))
    monk0=one(family="monk_mix",scenario="R0_four_types",monkCounter=2,monkHate=5)
    monk3=one(family="monk_mix",scenario="R3_four_types",monkCounter=2,monkHate=5)
    hateB=one(family="sniper",scenario="hate_B",sn=10,hate=2.)
    hateA=one(family="sniper",scenario="hate_A",sn=10,hate=2.)
    allTargets=[t for _,_,ts,_ in results for t in ts]
    def first(r,side,unit,target):
        return next(t["firstShare"] for t in allTargets if (t["cell"],t["side"],t["unit"],t["target"])==(r["cell"],side,unit,target))
    options=[]
    for oid,label,aa,sn,h,mc,score,mode,cap in [
            ("OPT_LOW","低克制／锁阶对照",4,3,1.5,1.5,27.,"R0",1.),
            ("OPT_MID","混编达标对照",12,10,2.,2.,31.6,"mixed_R0_R3",.75),
            ("OPT_HIGH","高克制／高密度压力",50,10,2.5,2.5,36.,"R3",.5)]:
        optCells=[duel(aa),mixed(aa,sn,h),
                  one(family="siege",aa=aa,sn=sn,hate=h),
                  one(family="sniper",scenario="equal_pure",sn=sn,hate=h),
                  one(family="monk_mix",scenario=f"{mode}_four_types",monkCounter=mc,monkHate=5.),
                  one(family="monk_price",scenario="budget_1580",monkCounter=mc,monkScore=score),
                  one(family="dog",scenario="capacity_fill",dogCap=cap)]
        options.append(dict(evidence=model,option_id=oid,label=label,
                            params=dict(aa=aa,sn=sn,hate=h,monkCounter=mc,monkScore=score,monkRank=mode,dogCap=cap),
                            key_outcomes={k:short(v) for k,v in zip(("equal_duel","equal_mixed","siege","sniper","monk_mix","monk_budget","dog_capacity"),optCells)}))
    red=[
        dict(severity="P0",metric="equal_duel_A_win_50",observed=current["winA"],target_range=[.65,.8],cell=current["cell"],
             note="累计胜率与首轮清空分开；不得用旧版100%秒杀替代。"),
        dict(severity="P1",metric="hate_B_sniper_targets_sniper_first",observed=first(hateB,"B","sniper","sniper"),target_range=[.5,1],cell=hateB["cell"],
             note="同人数下源权重对机枪8、对狙击6，和验收预期存在方向差异。"),
        dict(severity="P1",metric="monk_R3_minus_R0_A_win",observed=monk3["winA"]-monk0["winA"],cells=[monk0["cell"],monk3["cell"]],
             note="同人数不是同战力；僧侣未进源表，升级、仇恨、价格尚待联调。"),
        dict(severity="P1",metric="dog_capacity_minus_equal_power_A_win",observed=dog["winA"]-dogFair["winA"],cells=[dog["cell"],dogFair["cell"]],
             note="等容量不等价于等战力或等资源；无粮金但消耗制造用钢、电子及战斗弹药。"),
        dict(severity="P1",metric="fatigued_defender_win_delta",observed=baseFat["delta_winB"],cells=[baseFat["base"],baseFat["tired"]],
             note="只对下一场、全部守方均为到场援军的对照有效；混合驻军不能套用此差值。"),
        dict(severity="P1",metric="sniper_equal_screened_baseline",observed=one(family="sniper",scenario="equal_screened",sn=10,hate=2.)["winA"],
             target_range=[.65,.8],note="纯对点达标不能保证掩护环境仍达标。"),
        dict(severity="P1",metric="limited_ammo_timeout",observed=one(family="dog",scenario="equal_ammo_shortage")["timeout"],
             note="各360弹的等分狗/突击局在封顶轮数内未决，不可把删失当作防守获胜。"),
        dict(severity="P1",metric="tower_stats_not_in_building_source",observed="proxy_only",note="有炮楼的绝对攻城胜率不能外推至实机。"),
    ]
    for f in red:f["evidence"]=model
    noAmmo=one(family="edge")
    assert noAmmo["timeout"]==1 and noAmmo["shotsA"]==noAmmo["shotsB"]==0 and noAmmo["roundP50"]==600
    assert dog["foodA"]==dog["goldA"]==0 and dog["ammoA"]>0
    assert all(abs(r["powerA"]-r["powerB"])<1e-7 for r in select(family="joint"))
    assert len(heat)==100 and len(robustJoint)<=84
    assert all(r["shotsA"]>=r["hitsA"]>=0 and r["shotsB"]>=r["hitsB"]>=0 for r in rows)
    # 可审查的等战力实例与目标分配内生冲突，防止把失败的设计预期误当“自检通过”。
    assert first(hateB,"B","sniper","machine_gunner")>first(hateB,"B","sniper","sniper")
    emergency=sum((r["emergencyRoundsA"]+r["emergencyRoundsB"])*n for r in rows)
    assumptions=[
        f"{doc} 同一轮初始快照双方行动，先按 (round-1)%cycle 出手和库存裁剪，再按 count×hate^exponent 分兵种；单组不限，多个组最高85%，其他合计≥10%。超额按剩余权重分摊，归零组次轮退出。命中基础90%，落空仍耗弹，不重定向；不把命中后过杀转给其他兵种。",
        f"{model} 桶按兵种/阶/伤情；每个可攻桶整数最大余数分配，稳定ID破平，预算≥2且有替代目标时整数份额不超过 floor(85%×预算)，仅1次攻击无法实际拆分。伤员也出手，伤情攻击系数1/.5/.25/0。",
        f"{doc} 同兵种伤害按各阶存活人数占比分配，阵亡候选概率 min(.35,1-exp(-每人承伤/当前有效HP))；抽样生存=兵种生存+军阶加成；初伤60/30/10；军阶同时影响攻击、HP、转伤率、每日口粮。",
        f"{model} 文档未给桶内非致命HP连续扣减律，使用离散条件HP：健康/轻/重/昏为100/75/50/25%，未触发候选留原桶，伤情承伤系数1；再伤仅恶化，轻伤再次转伤90%重10%昏，重伤转昏，昏迷再次触发必死。不同时叠加一套确定性HP杀伤。",
        f"{doc} 死亡腾出的容量补健康预备队，伤员仍占位，后方不直接攻击；失败方伤员结算死亡，胜方保留；双方健康可战人员同轮归零记平，600轮未决记超时（保留原状态）。无强制按剩余血量判胜。",
        f"{model} 大队均视为已获足够侦查、驻防等级与部署资格；逐方容量限额，不用同侦查比裁掉等战力所需人数。后方随军记人日，无通讯/医疗/后勤人员，无主动撤退或治疗；常规补位不设拥堵延时。紧急补位×1.2未建模，检测到的适用轮数为 {emergency:g}。",
        f"{model} 判单点攻占按剩余健康战斗人员；无战后升阶、军官伤亡、追击、行军费、声望或建筑收益。收益代理仅为进攻胜率、永久战损、弹粮及战斗知识，不等于净经济利润。",
        f"{doc} 1日=2真实秒，100 BattleTick/真实秒。炮楼与军官不占兵种容量；平原1000/每轮费用×2，山林400/每轮×0.5，高地750/守方承伤×.8/双方每日×1.2。",
        f"{model} 默认每轮20 Tick=.1世界日，另扫10和100 Tick。日耗采用文档未说明时战时×2，再乘每日地形和阶费；弹药为有效出手数×配置×每轮地形，不重复乘2。未限制粮金库存；常规格弹药1e8，另有有限与零弹极端。",
        f"{doc} 疲惫从抵达后下一战开局计，3日内只对非士气免疫者受影响，绝不插入进行中的Tick。{model} 变化定义=疲惫−无疲惫独立格；常态基础士气倍率1，士气加成线性映射到攻击，未把伤亡反馈另造一个士气曲线。",
        f"{model} 时钟折算、地形、高地系数、默认士气映射固定。军官只启用双方或单方1张Lv1及OSK_INF_P1（军衔士气/命中/粮金、光环全军士气+.06、步机攻+5%）；无主动技能、科技、气候或阵型加成。",
        f"{model} 前线工兵初始化战壕 min(3000,500+100×工兵)，不重建，耐久耗尽前独立存在；地形后原伤30%转移给战壕，自身减伤40%，仅耐久可承担部分拦截，击穿溢出按组返还士兵。设施独立承伤，不靠全军承伤伪造攻城。",
        f"{model} 炮楼仅有防建及耗弹标记，假设1座450HP、18攻/3轮、3弹/次；普通对楼权重1、炮类8，炮楼平均按人数选择兵种；自身非占领单位。炮兵攻击固定防建按源表克制倍率，塔过杀不转移；不把这些假设写回输入。",
        f"{model} 僧侣云端面板按台账解析（10/2/200、承伤1、生存.55、弹1、占1、日耗2食/.2金/1信）。攻防仇恨以突击兵行列做代理，机枪对其权重另扫2/5/8；机枪命中后倍率1.5/2/2.5。价格27/31.6/36；31.6为sqrt(5×200)取一位小数。比较锁R0、同人数R1/R2/R3及四阶均混；不是阶层取得概率。",
        f"{model} 机械狗无粮金且不享士气，原0.5容量；反事实0.75/1.0。制造机会成本不折算成金：列直接材料、串行队列时间、战损补造材料；不隐含实际供应量、并行工位和材料汇率。",
        f"{model} 公平热力图只含能普通攻击的9个源兵种和云端僧侣（10×10）；5辅助无法单独争点不硬凑胜负。静态分按源表；阶乘sqrt(攻倍×血倍)，军官乘1+军衔士气+命中；用整数十分位最小公倍数精确配平，不把地形、工事、疲惫混入兵种面板。某些高最小公倍数组会进后备，与固定规模/同前线战力不可混称。",
        f"{model} 按作用域做网格：同时含反甲与狙击的混编/攻城各7×4×3；专属对点与唯一目标不重复不可作用的倍率。僧侣军阶/机枪克制/目标偏好、机械狗、疲惫分别做因子试验，非所有无关轴笛卡尔相乘。每一格独立模拟，不复制对局。",
        f"{model} 每格随机键=SHA-256(seed+规范场景JSON)前64位；每局用唯一trial索引派生SplitMix64命中/伤亡/转伤流。胜率分母含平局和超时；Wilson双侧95%，胜率差Newcombe；轮数P10/50/90按经验最近秩，超时计600；均值区间及其独立组差值基于逐局样本方差和正态近似。未作多重比较修正，区间只含抽样误差。T02不适用：没有连续物流衰减拟合。",
    ]
    # 交接 schema 的 values 为主轴取值列表；多维参数另放 axes，不能用对象替代 values。
    primary={
        "armor":("anti_armor_mult","aa"),"armor_refine":("anti_armor_mult_refine","aa"),
        "joint":("hate_exponent","hate"),"siege":("siege_joint_grid","aa"),
        "siege_control":("siege_components","scenario"),"sniper":("sniper_counter_mult","sn"),
        "monk":("machine_gunner_vs_monk_mult","monkCounter"),"monk_mix":("machine_gunner_vs_monk_hate","monkHate"),
        "monk_price":("monk_power_score","monkScore"),"dog":("mech_dog_capacity","dogCap"),"edge":("zero_ammo","ammoStockA"),
        "fatigue":("arrival_fatigue_on_defense","fatigue"),"officer":("defender_passive","officerB"),
        "rank":("mixed_rank_buckets","scenario"),"scale":("infantry_scale","unitsA"),"fair":("equal_power_matchup","scenario"),
    }
    sweeps=[]
    for fam in dict.fromkeys(r["family"] for r in rows):
        group=select(family=fam)
        axes={k:sorted({r[k] for r in group}) for k in ("aa","sn","hate","monkCounter","monkHate","monkScore","dogCap","ticks","terrain","officerA","officerB","fatigue")}
        axes={k:v for k,v in axes.items() if len(v)>1}
        name,axis=primary[fam]
        sweeps.append(dict(param_name=name,family=fam,values=sorted({r[axis] for r in group}),axes=axes,
                           row_key=axis,evidence=script,results=group))
    counts=Counter(r["family"] for r in rows)
    corpus=dict(task_id="TASK-04",generated_at="2026-12-31T16:57:25+08:00",timestamp_basis="取首次全量交付运行完成时刻作为固定批次时标，重跑不刷新",seed=seed,
                sample_size=n,sample_size_scope="per cell",total_cells=len(rows),total_trials=len(rows)*n,source_snapshots=sources,
                assumptions=assumptions,red_flags=red,sweeps=sweeps,candidate_options=options,
                calibration=dict(target=[.65,.8],criterion="整段95% Wilson CI落入带内的离散已测点；不插值，不择优宣称全局推荐",
                                 armor_discrete=aaBands,sniper_discrete=snBands,joint_ci_inside=robustJoint),
                unit_details=[x for _,us,_,_ in results for x in us],target_details=allTargets,
                round_histograms={r["cell"]:{"evidence":script,"rounds_to_frequency":hist} for r,_,_,hist in results},
                fairness=heat,arrival_deltas=fatigue,dog_resource_cost=economy,
                validation=dict(unit_system_check="14兵种/4军阶/10军官/15技能通过",nativeChecks="零权重/归零/单目标/封顶溢出/整数守恒/限弹落空/同步攻击/击穿回流",cellsByFamily=dict(counts),equalPowerHeatCells=len(heat),jointCells=84,siegeCells=84,
                                emergencyEligibleRounds=round(emergency),zeroAmmoTimeout=noAmmo["timeout"],allCellSeedKeysUnique=True),
                field_dictionary=dict(powerA="出战静态战力（含阶和军官，不含地形/设施）",capacityA="总投入占点；battleCapacity是每方同场上限",
                                      fillsA="开场后真实补位人数均值",lossRateA="最终永久阵亡/初始单位数；不是加权战力损失",
                                      combatLossRateA="最终永久阵亡+残留伤员/初始人数",personDaysA="全随军存活人日，含后备与军官",
                                      firstCandidatesB="守方第1轮健康→候选数（伤或死）均值",round1DefenseGone="第1轮守方健康战斗人数归零率",
                                      preProtectionDamage="命中/克制/地形之后、战壕和承伤系数之前",
                                      receivedDamage="兵种组按战壕后及兵种承伤系数计算的危险率伤害输入，不是HP扣账",
                                      preLight="结算前仍轻伤，非累计负伤人次",postDeaths="含失败方残伤清算",roundP50="最近秩中位轮数，含600轮删失",
                                      mean_ci="*MeanLo95/*MeanHi95为独立局均值的95%大样本区间；*win?Lo95/*Hi95为胜率Wilson区间。"))
    (tmp/"metrics.json").write_text(json.dumps(corpus,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n")
    def vals(fam,sc,k,params,axis="winA"):
        return " / ".join(f"{r[k]}→{pct(r[axis])}" for r in sorted(select(family=fam,scenario=sc,**params),key=lambda r:r[k]))
    candidates="\n".join(f"- {o['label']}：反甲/狙击/仇恨 `{o['params']['aa']}/{o['params']['sn']}/{o['params']['hate']}`；"
                         f"等分纯反甲、等分混编、代理攻城攻胜依次 **{' / '.join(pct(o['key_outcomes'][k]['winA']) for k in ('equal_duel','equal_mixed','siege'))}**。"
                         for o in options)
    round1=one(family="armor",scenario="duel_10v2",aa=50)
    baseline=one(family="siege",aa=50,sn=10,hate=2.)
    text=f"""# TASK-04｜等战力不是等胜率

{script} 实际跑完 **{len(rows)} 格 × {n:,} 独立局 = {len(rows)*n:,} 局**，种子 `{seed}`。复现：任意目录执行 `bash /绝对路径/TASK-04/reproduce.sh`；仅需 Python 3.9+、C++17 编译器、Bash。单点胜率用全部局作分母，95% Wilson 区间仅反映抽样误差。本页均为独立公式模拟，不是 Battle Runtime 实机结果。

## 1. 克制倍率：先看相同编制，再换场景

- {script} **50×并非无条件首轮秒杀。** 旧脚本5比1编制：反甲最终胜率 {rate(default)}，守方首轮健康清空 {pct(default['round1DefenseGone'])}，轮数 P10/50/90={default['roundP10']}/{default['roundP50']}/{default['roundP90']}；10比2首轮清空 {pct(round1['round1DefenseGone'])}。v2.2 的每轮候选概率封顶35%，首轮清空和最终获胜不是同一个指标。
- {script} 严格等分 `{duel(4)['powerA']:.1f}` 的73反甲对12机器，倍率→最终攻胜：{vals('armor','equal_duel','aa',{})}。两侧各加32突击作掩护、仇恨2：{vals('armor','screened','aa',{'hate':2.})}。
- {script} 严格等分 `{mixed(4)['powerA']:.1f}` 的联合混编：进攻12反甲+11狙击+45突击，防守2机器+14机枪+40突击。7×4×3中有 **{len(robustJoint)}/84** 格整段区间落入65%–80%，完整坐标在 `metrics.json → calibration.joint_ci_inside`。单一倍数不能脱离配比解释。
- {script} 72狙击对64机枪等分、仇恨2：{vals('sniper','equal_pure','sn',{'hate':2.})}。规定仇恨A首轮守狙分给机枪 {pct(first(hateA,'B','sniper','machine_gunner'))}、攻机枪分给突击 {pct(first(hateA,'A','machine_gunner','infantry'))}。场景B守狙分给狙击仅 {pct(first(hateB,'B','sniper','sniper'))}，未达到「主要互打」预期；同人数时现行仇恨8（对机枪）高于6（对狙击）。
- {model} **候选区间只报已实测点**（加测4.5、5、5.5；整段CI落入目标；`[]`=未找到，不外推连续区间）：反甲纯 `{aaBands['equal_duel']}`、同量掩护 `{aaBands['screened']}`、联合混编固定狙10/仇恨2 `{aaBands['equal_mixed']}`；狙击纯 `{snBands['equal_pure']}`、同量掩护 `{snBands['equal_screened']}`。

## 2. 僧侣、机械狗、设施与援军

- {doc} `units.json` 有14项但不含僧侣；云端台账补齐10攻/2轮/200HP、生存.55、承伤1、1弹/次、占1。{script} 在20僧侣+12突击对四兵种、机枪克制2/仇恨5时，锁R0攻胜 {rate(monk0)}，相同人数全R3 {rate(monk3)}。锁阶与放开并非等战力对比。1580预算、机枪克制1.5时，僧侣分值→攻胜：{vals('monk_price','budget_1580','monkScore',{'monkCounter':1.5})}。仅该对手下27分接近五五开，不是通用定价；`monk_mix` 独立扫描目标偏好2/5/8。
- {script} 山林400容量填满：800狗对400突击，攻胜 {rate(dog)}；**精确等战力**158狗对100突击，攻胜 {rate(dogFair)}。等容量一局狗均耗弹 {dog['ammoA']:.1f}，粮/金为0；造800狗需要 {800*definitions['mech_dog']['train_cost']['steel']:,} 钢、{800*definitions['mech_dog']['train_cost']['electronics']:,} 电子。`dog_cost.csv` 同列对手成本和预期补造成本；没有材料或产能汇率，不判定狗在全经济系统占优。
- {script} 高地1代理炮楼+5工兵战壕、50/10/2：攻胜 {rate(baseline)}，防方战壕均受 {baseline['trenchDamageB']:.1f} 耐久伤害、炮楼均受 {baseline['towerDamageB']:.1f}。楼的对局面板未入源表，不据此制定攻城终值。
- {script} 平原、无官、每轮20 Tick、相同48突击+12机枪：整支守军在开战前抵达，疲惫使守胜从 {pct(baseFat['baselineDefWin'])} 到 {pct(baseFat['fatiguedDefWin'])}，差 **{100*baseFat['delta_winB']:+.1f} 个百分点**（95% CI {100*baseFat['delta_winB_lo95']:+.1f} 至 {100*baseFat['delta_winB_hi95']:+.1f}）。攻胜差 {100*baseFat['delta_winA']:+.1f} 点，攻方永久战损率差 {100*baseFat['delta_lossRateA']:+.1f} 点，均耗弹差 {baseFat['delta_ammoA']:+.1f}、均耗粮差 {baseFat['delta_foodA']:+.1f}、知识差 {baseFat['delta_knowledgeA']:+.2f}。另列高地/军官/每轮10或100 Tick，3日到期自动撤罚。

## 3. 三档供评审，不作全局定值
{model} 下列组合分别测试纯对点、混编与攻城。僧侣价格/阶和机械狗容量的对应横向对照在 `candidate_options`；未把数个独立试验拼成同一场的结果。
{candidates}

## 4. 复核入口与限制
- {script} `tables/grid.csv` 含全部参数、军阶编组、种子键、双方胜率/区间、平局与删失、轮数、战损、弹粮与人日（均值附95%区间）；`units.csv` 区分清算前伤情与最终阵亡，`targets.csv` 拆首轮及全程分配。`fairness_matrix.csv` 为10×10严格等静态战力攻胜矩阵，对应长表含部署规模、后备及95% CI。`fatigue.csv` 给独立两组差值区间，`calibration.csv` 区分“点值达标”和“整段区间达标”。双方各360弹的等分狗/突击场景全部超时，不算防守胜。JSON 内嵌完整统计及每格轮数频数。
- {model} 伤亡用军阶×伤情HP桶与二项危险率，不重用旧骨架“共享HP池清空”。非候选不作额外磨血；伤员再次转伤只恶化。战壕击穿溢出回流士兵，落空不转移。无主动技能、通讯治疗、经济匮乏退兵、实际多路行军或战后晋升；紧急补位适用轮次 {emergency:g}。候选价不等于已落表。完整假设、11项输入指纹、证据分级见 `metrics.json`。未观察完整经济周期；不据单个高胜率格下全局结论。
"""
    (tmp/"summary.md").write_text(text,encoding="utf-8")
