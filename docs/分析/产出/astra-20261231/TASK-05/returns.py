"""职业替代机会、可售收益及不可交易收益分账。"""
import math
from collections import Counter

from economy import add, diff, row, vector


def value(m, v, method):
    """可售影子价不是实收黄金；采购情景按资源净头寸分边，金本身不吃价差。"""
    priced, missing = 0, {}
    for r,n in v.items():
        if abs(n) <= 1e-10:
            continue
        if r not in m.prices:
            missing[r] = n
            continue
        price = m.prices[r]
        if method=="purchase_deficit" and n<0 and r!="gold":
            price *= m.spread
        priced += price*n
    return priced, missing


def singleReturns(m):
    rows = []
    for i,p in m.p.items():
        prev = p["prereq_profession_id"] or "resident"
        mode = p["effect_mode"]
        premium = diff(m.up[i],m.up[prev])
        available = []
        if mode=="SLOT_REPLACE":
            for (who,bid),binding in m.bindings.items():
                if who!=i:
                    continue
                b = m.b[bid]
                for switch in [False, True] if "switch_mode" in b else [False]:
                    flow = (b["switch_mode"] if switch else b)["sec_out"]
                    oldMult = m.bindings.get((prev,bid),{}).get("efficiency_mult",1)
                    inc = add(Counter(),flow,(binding["efficiency_mult"]-oldMult)*m.day)
                    oldPremium = add(Counter(),flow,(oldMult-1)*m.day)
                    note="同一可提效岗位；比较前置仍在岗与升阶后的岗位倍率。"
                    if i=="fisherman":
                        note+="派到本船仍可满足1份水手编制；若改派无水手岗位的渔场，旧船缺1水手，须另招或接受缺编。"
                    available.append((bid+(":on" if switch else ":base"),inc,oldPremium,note))
        elif mode=="TERRITORY_AURA":
            for k,stage in enumerate(m.stages):
                _,_,industry,_,_ = m.pre(stage)
                prod=add(Counter(),industry,p["effect_value"]*m.day)
                # 电力是即时W，不按游戏日秒数积分成库存。
                prod["power"]=industry["power"]*p["effect_value"]
                available.append((f"stage{k+1}:first_engineer",prod,{},"本地第1..100人同边际；power单列为即时W，永不入库"))
            available.append(("above_cap",{},{},"满工程师后再入职，物理边际为零"))
        elif mode=="DIRECT_OUTPUT":
            gross = Counter({p["effect_resource_id"]:p["effect_value"]*m.day})
            pp = m.p[prev]
            old = {pp["effect_resource_id"]:pp["effect_value"]*m.day} if pp["effect_mode"]=="DIRECT_OUTPUT" else {}
            available.append(("active",diff(gross,old),old,"现役前置继续产出是比较基线；不可交易点不折金"))
        elif mode=="REQUIRED_SLOT":
            for binding in m.bind:
                if binding["profession_id"]==i and binding["binding_kind"]=="REQUIRED_SLOT":
                    bid=binding["building_id"]
                    seats=m.b[bid]["cost_professions"][i]
                    available.append((bid,{}, {},f"在其他编制充足、该岗为瓶颈时增加单栋1/{seats}到岗比例；前置若已占硬岗，必须另补1名{prev}或承受原岗缺编；无个人直产"))
                    if i=="sailor":
                        b=m.b[bid]
                        # 避免把整船收益无条件归给水手；仅在一个空缺正好限制单栋产出时归因。
                        for label,f in [("base",b)]+([("on",b["switch_mode"])] if "switch_mode" in b else []):
                            attributed=add(Counter(),f["sec_out"],m.day/seats)
                            if b["upkeep_kind"]=="PRODUCTION" or label=="on":
                                add(attributed,f["sec_in"],-m.day/seats)
                            available.append((bid+":vacancy:"+label,attributed,{},f"仅补关键空缺：原本缺编降效的该船恢复1/{seats}产出/生产料；其他编制与原料都足。满编另增一水手收益为0。"))
        else:
            assert mode=="BASE_GROUP"
            available.append(("resident",{},{},"人口基线，无投资回收定义"))
        for where, production, trainingLoss, note in available:
            change = diff(production,premium)
            for method in ["opportunity_sell","purchase_deficit"]:
                margin, unpriced = value(m,change,method)
                feeValue, nontradFee = value(m,add(Counter(),m.train[i],-1),method)
                investment = -feeValue
                payback = investment/margin if margin>0 and not unpriced and not nontradFee and (mode=="SLOT_REPLACE" or ":vacancy:" in where) else None
                conditional = investment/margin if margin>0 and investment>0 else None
                lossGold, lossUnpriced = value(m,trainingLoss,method)
                sciRate = change.get("science",0)
                sciDays = m.train[i].get("science",0)/sciRate if sciRate>0 else None
                rows.append(row(profession=i,name=p["name"],prerequisite=prev,mode=mode,scenario=where,valuation=method,
                                training_days=p["train_game_days"],training_cost=vector(m.train[i]),daily_cost=vector(m.up[i]),
                                delta_upkeep_vs_predecessor=vector(premium),delta_output_day=vector(production),delta_net_day=vector(change),
                                train_old_premium_loss_if_paused=vector(add(Counter(),trainingLoss,p["train_game_days"])),priced_training_gold=round(investment,8),
                                priced_net_gold_day=round(margin,8),nonmarket_training=vector(add(Counter(),nontradFee,-1)),nonmarket_net_day=vector(unpriced),
                                post_training_payback_days=payback,post_training_real_min=payback*m.day/60 if payback is not None else None,
                                from_enrollment_real_min=(payback+p["train_game_days"])*m.day/60 if payback is not None else None,
                                from_enrollment_if_old_premium_paused_days=p["train_game_days"]+(investment+lossGold*p["train_game_days"])/margin if payback is not None and not lossUnpriced else None,
                                priced_components_only_days=conditional,science_only_days=sciDays,science_only_real_min=sciDays*m.day/60 if sciDays is not None else None,
                                science_only_from_enrollment_if_old_paused_days=(p["train_game_days"]+(m.train[i]["science"]+trainingLoss.get("science",0)*p["train_game_days"])/sciRate) if sciDays is not None else None,
                                note=note,status=("可估同币值边际" if payback is not None else "净可售收益非正" if mode=="SLOT_REPLACE" and not unpriced and not nontradFee else "无统一货币回本定义")))
    return rows


def headroom(m,stageIdx,people,focus):
    # 固定其余常态职业，将焦点职业还原为其前置；科研/工程每增1人，
    # 对比前置职业净产耗。35%按普通建筑毛产，余量按净流；科学家同时受现役教师约束。
    stage = m.stages[stageIdx]
    prev = m.p[focus]["prereq_profession_id"]
    counts = people.copy()
    counts[prev] += counts[focus]
    counts[focus] = 0
    out,used,bonus,up,net,_,_ = m.flows(stage,counts)
    _,_,_,req,_ = m.pre(stage)
    pool = max(0,counts[prev]-req[prev])
    nextCounts = counts.copy()
    nextCounts[focus]+=1
    nextCounts[prev]-=1
    _,_,_,up1,net1,_,_ = m.flows(stage,nextCounts)
    delta = diff(net1,net)
    incDaily = diff(up1,up)
    bound, healthBound = {}, {}
    for r in m.res:
        if delta[r]<-1e-10:
            bound[r]=max(0,math.floor((net[r]+1e-10)/(-delta[r])))
        if incDaily[r]>1e-12 and r!="food":
            healthBound[r]=max(0,math.floor((.35*out[r]*m.day-up[r]+1e-10)/incDaily[r]))
    maxN = min([pool]+list(bound.values()))
    productiveCap = round(m.p[focus]["effect_cap"]/m.p[focus]["effect_value"]) if focus=="civ_engineer" else None
    if productiveCap is not None:
        maxN=min(maxN,productiveCap)
    return row(stage=stageIdx+1,profession=focus,prerequisite=prev,eligible_pool=pool,efficiency_cap=productiveCap,
               physical_delta_per_second=vector(delta),delta_upkeep_daily=vector(incDaily),resource_bounds=bound,headroom_nonfood_35_bounds=healthBound,
               conditional_net_supported_count=maxN,conditional_count_with_35_cap=min([maxN]+list(healthBound.values())),
               existing_negative_resources=vector({r:n for r,n in net.items() if n<0}),
               note="固定其他人，只检边际受耗资源；若基盘已亏则不是整城可持续最优；教师/科学家线性，工程师100后光环边际为0")
