"""反套利是待检命题，不是成功条件。记录原检查、开关增量、价格走廊与可执行整数批次。"""
import math
from collections import defaultdict

from market import depth, modes, multipliers, quote, staff_flow

NEW = {"talent_apartment","dbc_media","nanhua_normal_inst","marx_inst","shrine","prison","imperial_temple"}


def ratio(inputs, outputs, prices, buy, sell):
    if not inputs or any(k not in prices for k in inputs):
        return None
    spent=sum(v * prices[k] * (1 if k=="gold" else buy) for k,v in inputs.items())
    earn=sum(v * prices[k] * (1 if k=="gold" else sell) for k,v in outputs.items() if k in prices)
    return earn/spent if spent else None


def conditions(goods,p):
    for season in ("summer","autumn","winter","spring"):
        for world_war in (False,True):
            for hedonism in (False,True):
                prices={"gold":1}
                for k,g in goods.items():
                    tag=g["season_volatility_tag"]
                    mult=1.
                    if tag=="WINTER_WARM" and season=="winter":
                        mult=p["trade_season_winter_warm_mult"]
                    if tag=="FOOD_CYCLE":
                        mult=p["trade_season_autumn_food_mult"] if season=="autumn" else (1.10 if season in ("spring","winter") else 1)
                    if tag=="WAR_SUPPLY" and world_war:
                        mult=p["trade_wartime_military_mult"]
                    if g["hedonism_affected"] and hedonism:
                        mult*=p["trade_hedonism_base_mult"]
                    prices[k]=g["base_price"]*mult
                yield f"{season}/global_war={int(world_war)}/hedonism={int(hedonism)}",prices


def species(b, profs):
    return [(None, 1.)] + [(x["profession_id"],x["efficiency_mult"]) for x in profs["slot_bindings"]
                           if x["binding_kind"]=="SLOT_REPLACE" and x["building_id"]==b["id"]]


def money_batch(b, inputs, outputs, profs, goods, p, fuel, seconds, raw, specialist, mult, allow_primary=False):
    """单城完整整数批次：先备料（含工人日耗及火电份额），全部买后再卖；不靠未定价的免费输入。"""
    if (not inputs and not allow_primary) or not any(k=="gold" or k in goods for k in outputs):
        return None
    use=defaultdict(float,inputs)
    for flow, factor in ((staff_flow(b,profs,specialist),1), (fuel,max(b["power"],0))):
        for k,v in flow.items():
            use[k]+=factor*v
    if any(k not in goods and k!="gold" for k in use):
        return None
    buy,sell=multipliers(raw,p)
    costs, revenues, qstate=0.,0.,{}
    for k,v in use.items():
        if k=="gold":
            costs+=v*seconds
        else:
            n=math.ceil(round(v*seconds,10))
            d=depth(goods[k],2,p)
            costs+=quote(n,side="buy",price=goods[k]["base_price"]*buy,depth=d,q=0,p=p)
            qstate[k]=min(1., n/d)
    for k,v in outputs.items():
        if k=="gold":
            revenues+=v*seconds*mult
        elif k in goods:
            g=goods[k]
            q=qstate.get(k,0.)*2**(-seconds/2/g["pressure_half_life_days"])
            revenues+=quote(math.floor(round(v*seconds*mult,10)),side="sell",price=g["base_price"]*sell,
                            depth=depth(g,2,p),q=q,p=p)
    return costs,revenues


def scan(buildings, profs, goods,p):
    assert NEW <= {b["id"] for b in buildings}
    base={"gold":1} | {k:g["base_price"] for k,g in goods.items()}
    worlds=list(conditions(goods,p))
    k=p["trade_base_buy_to_sell_ratio"]
    floor,ceil=p["trade_buy_mult_floor"],p["trade_sell_mult_ceil"]
    eng=next(x for x in profs["professions"] if x["id"]=="civ_engineer")
    thermal=next(b for b in buildings if b["id"]=="coal_power")
    fuel=defaultdict(float)
    for d in (thermal["sec_in"],staff_flow(thermal,profs)):
        for r,v in d.items():
            fuel[r]+=v/-thermal["power"]
    inventory,detail,finite=[],[],[]
    for b in buildings:
        bid=b["id"]
        rows=[]
        for mode,inputs,outputs in modes(b):
            # 开关是另一配方。纯增产开关另算增量，避免把无料默认产出误报为加工所得。
            variants=[(mode, inputs, outputs)]
            if mode=="switch" and not b["sec_in"] and set(b["sec_out"])==set(outputs):
                variants.append(("switch_increment",inputs,{r:v-b["sec_out"][r] for r,v in outputs.items()}))
            for tag,ins,outs in variants:
                status=("no_sellable_output" if not any(r in base for r in outs) else
                        "primary_no_recipe" if not ins else "nonmarket_input" if any(r not in base for r in ins)
                        else "valued_recipe")
                for spec,m in species(b,profs):
                    gross={r:v*m for r,v in outs.items()}
                    same_buy,same_sell=multipliers(100,p)
                    old=ratio(ins,gross,base,k,1) if status=="valued_recipe" else None
                    # 极限来源不同：E渐近同城自身比仍有0.92门控；跨城极值为零途耗上界，不断言可同时兑现。
                    extreme=ratio(ins,gross,base,floor,ceil) if old is not None else None
                    case,worst=None,None
                    aura=eng["effect_cap"] if b["cat"] in ("工业","能源") else 0
                    if old is not None:
                        # 数个极端政策/科技并不总能共存；+0/60/140%作为产率敏感性而非可达的组合上限。
                        bonus={r:v*(m+aura) for r,v in outs.items()}
                        worst,case=max((ratio(ins,bonus,prices,floor,ceil),name) for name,prices in worlds)
                    row=dict(building=bid,new_bl04=bid in NEW,mode=tag,specialist=spec or "none",status=status,
                             inputs=ins,outputs=outs,slot_mult=m,eligible_engineer_cap=aura,
                             standard_ratio=old,
                             same_cap_ratio=ratio(ins,gross,base,same_buy,same_sell) if old is not None else None,
                             cross_corridor_ratio=extreme,worst_world_aura_ratio=worst,worst_world=case,
                             extra_60pct_ratio=(worst*(m+aura+.60)/(m+aura) if worst is not None else None),
                             extra_140pct_ratio=(worst*(m+aura+1.40)/(m+aura) if worst is not None else None))
                    rows.append(row)
                    detail.append(row)
                    if status=="valued_recipe" and tag!="switch_increment":
                        for raw in (1.,1.5,2.,5.):
                            for seconds in (20,100,500):
                                # 配置给出岗位倍率，未给多人员建筑每岗基产。现金反例取保守解释：
                                # 一人只覆盖同类在岗人力的一份；纯材料极端表另保留整座一个生产岗的乐观包络。
                                seats=(b.get("cost_professions",{}).get("sailor") if spec=="fisherman" else None)
                                seats=max(1,seats or b["resident_cost"])
                                unit_mult=1+(m-1)/seats if spec else 1.
                                pair=money_batch(b,ins,outs,profs,goods,p,fuel,seconds,raw,spec,unit_mult)
                                if pair is not None:
                                    cost,rev=pair
                                    extra_cost,extra_revenue=None,None
                                    if tag=="switch" and not b["sec_in"]:
                                        control=money_batch(b,b["sec_in"],b["sec_out"],profs,goods,p,fuel,
                                                            seconds,raw,spec,unit_mult,allow_primary=True)
                                        # 同一设施、同一人力、同样压力的独立开关反事实，只认净增量。
                                        if control:
                                            extra_cost,extra_revenue=cost-control[0],rev-control[1]
                                    finite.append(dict(building=bid,mode=tag,specialist=spec or "none",actual_output_mult=unit_mult,
                                                       raw_eff=raw,seconds=seconds,spent_gold=cost,earned_gold=rev,
                                                       net_gold=rev-cost,ratio=rev/cost,increment_cost=extra_cost,
                                                       increment_revenue=extra_revenue,
                                                       increment_ratio=extra_revenue/extra_cost if extra_cost else None))
        default=next(r for r in rows if r["mode"]=="default" and r["specialist"]=="none")
        # 旧脚本只取默认模式且全部输入、输出可标价；混合不可卖副产品不能从覆盖分母悄悄消失。
        comparable=bool(b["sec_in"] and b["sec_out"] and (b["sec_in"].keys()|b["sec_out"].keys())<=base.keys())
        vals=[r["worst_world_aura_ratio"] for r in rows if r["worst_world_aura_ratio"] is not None]
        inventory.append(dict(building=bid,name=b["name"],category=b["cat"],new_bl04=bid in NEW,
                              default_status=default["status"],original_eligible=comparable,
                              original_ratio=default["standard_ratio"] if comparable else None,
                              has_switch="switch_mode" in b,valued_variants=len(vals),
                              worst_world_aura_ratio=max(vals,default=None),
                              peak_eligible_breach=any(v>1 for v in vals)))
    professions=[]
    for pr in profs["professions"]:
        pid=pr["id"]
        binds=[x for x in profs["slot_bindings"] if x["profession_id"]==pid]
        tested=[x for x in detail if x["specialist"]==pid or (
            pid=="civ_engineer" and x["specialist"]=="none" and x["eligible_engineer_cap"]>0)]
        direct=pr["effect_resource_id"] if pr["effect_mode"]=="DIRECT_OUTPUT" else ""
        professions.append(dict(profession=pid,name=pr["name"],mode=pr["effect_mode"],direct_resource=direct,
                                direct_rate=pr["effect_value"] if direct else 0,direct_sellable=direct in goods,
                                bindings="|".join(x["building_id"] for x in binds),variants=len(tested),
                                max_material_ratio=max((x["worst_world_aura_ratio"] for x in tested
                                    if x["worst_world_aura_ratio"] is not None),default=None),
                                upkeep_per_day={u["resource_id"]:u["daily_amount"] for u in profs["upkeeps"]
                                                if u["profession_id"]==pid}))
    return inventory,detail,finite,professions
