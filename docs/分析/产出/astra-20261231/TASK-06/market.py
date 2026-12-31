"""同一势力的独立报价反事实；区分挂牌倍率、批量黄金、入库量和本地产线机会成本。"""
import bisect
import math
from collections import defaultdict
from functools import partial

from logistics import coefficients, retention

SCENES = {"small": (1.10, 1.00, -.5, 25), "standard": (1.35, 1.00, 0., 100),
          "large_hot": (1.70, .90, .75, 1000)}


def effective(raw, p):
    a, b = p["trade_eff_exp_pivot"], p["trade_eff_exp_headroom"]
    e = max(p["trade_net_eff_min"], raw)
    return e if e <= a else a - b*math.expm1(-(e-a)/b)


def multipliers(raw, p):
    e = effective(raw, p)
    buy = min(p["trade_buy_mult_ceil"], max(p["trade_buy_mult_floor"], p["trade_base_buy_to_sell_ratio"]/e))
    sell = min(p["trade_sell_mult_ceil"], max(p["trade_sell_mult_floor"], e), p["trade_same_city_sell_to_buy_cap"]*buy)
    return buy, sell


def integral(lo, hi, base):
    """∫ base^clamp(x,0,1) dx；用 expm1 避免微单在 2^b-2^a 中损失精度。"""
    l, h = max(lo, 0.), min(hi, 1.)
    core = base**l*math.expm1(math.log(base)*(h-l))/math.log(base) if h > l else 0
    return max(0., min(hi, 0.)-lo) + core + base*max(0., hi-max(lo, 1.))


def quote(qty, *, side, price, depth, q, p, round_gold=True):
    if qty == 0:
        return 0.
    # 卖单用 x=-q 变元，将 0.55^(-clamp(q,-1,0)) 约化到同一积分实现。
    start = q if side == "buy" else -q
    base = p["trade_pressure_buy_max_mult"] if side == "buy" else p["trade_pressure_sell_min_mult"]
    raw = price * depth * integral(start, start + qty/depth, base)
    # 清除恰在分位边界的浮点尾数，然后单据买向上/卖向下取整。
    cents = round(raw*100, 8)
    return ((math.ceil(cents) if side == "buy" else math.floor(cents))/100) if round_gold else raw


def depth(good, buildings, p):
    return good["market_depth"]*(1 + p["trade_depth_building_log_coeff"]*math.log1p(buildings))


def modes(b):
    yield "default", b["sec_in"], b["sec_out"]
    if "switch_mode" in b:
        sw = b["switch_mode"]
        yield "switch", sw["sec_in"], sw["sec_out"]


def staff_flow(b, profs, replace=None):
    """单城真实日耗折每真实秒；专人只替换一个编制，不重复计算居民与水手。"""
    heads = {**b.get("cost_professions", {}), "resident": max(0, b["resident_cost"])}
    if replace:
        source = "sailor" if replace == "fisherman" and heads.get("sailor") else "resident"
        assert heads[source] >= 1
        heads[source] -= 1
        heads[replace] = heads.get(replace, 0) + 1
    ledger = defaultdict(float)
    for row in profs["upkeeps"]:
        ledger[row["resource_id"]] += heads.get(row["profession_id"], 0) * row["daily_amount"] / profs["time_benchmark"]["game_day_real_seconds"]
    return {k: v for k, v in ledger.items() if v}


def local_production(buildings, profs, goods):
    """已建产线消耗自有原料的机会成本，全部副产品零抵扣；电力保留火电的原料和人力成本。"""
    prices = {k: g["base_price"] for k, g in goods.items()} | {"gold": 1.}
    plant = next(b for b in buildings if b["id"] == "coal_power")
    thermal = sum(prices[k]*v for flow in (plant["sec_in"], staff_flow(plant, profs)) for k, v in flow.items()) / -plant["power"]
    rows, best = [], {}
    for b in buildings:
        for mode, inputs, outputs in modes(b):
            upkeep = staff_flow(b, profs)
            for k, out in outputs.items():
                if k not in goods or any(r not in prices for r in inputs.keys() | upkeep.keys()):
                    continue
                cash = sum(v*prices[r] for d in (inputs, upkeep) for r, v in d.items())
                power = max(0, b["power"])*thermal
                unit = (cash + power) / out
                required = (inputs.keys() | upkeep.keys() | ({"wood","coal","food"} if power else set())) - {"gold"}
                row = dict(good=k, building=b["id"], mode=mode, stage=b["stage"], raw_and_staff_gold_s=cash,
                           inputs_within_tier=max((goods[r]["trade_tier"] for r in required),default=0),
                           power_shadow_gold_s=power, output_per_real_s=out, unit_gold=unit)
                rows.append(row)
                if k not in best or unit < best[k]["unit_gold"]:
                    best[k] = row
    assert set(best) == set(goods)
    return rows, best, thermal


def affordable(budget, order_cost):
    """源城最多能买多少整数单位而不超过指定预算；正确处理取分和批量非线性。"""
    lo, hi = 0, 1
    while order_cost(hi) <= budget:
        lo, hi = hi, hi*2
    while hi-lo > 1:
        m = (hi+lo)//2
        if order_cost(m) <= budget:
            lo = m
        else:
            hi = m
    return lo


def three_way(by_hop, goods, best, p):
    sweep, crossing, access = [], [], []
    profiles = sorted(set((prof, tier) for prof, tier, _ in by_hop))
    for prof, tier in profiles:
        hops = [(h, by_hop[prof,tier,h]) for h in sorted(h for pr,t,h in by_hop if (pr,t)==(prof,tier))]
        for k, g in goods.items():
            flow = best[k]
            access.append(dict(profile=prof, tier=tier, good=k, required_tier=g["trade_tier"],
                               market_access=tier >= g["trade_tier"], production_building=flow["building"]))
            if tier < g["trade_tier"]:
                continue
            for scene, (src, dst, q, n) in SCENES.items():
                args = dict(side="buy", depth=depth(g, 2, p), q=q, p=p)
                # 同时、同势力、同 q、同深度，仅择一路，不把一条分支成交后的压力带入另一分支。
                guild_factor = .97 if not prof.startswith("T0") and g["trade_tier"] <= 2 else 1
                buy = lambda e: max(p["trade_buy_mult_floor"], min(p["trade_buy_mult_ceil"],
                                    p["trade_base_buy_to_sell_ratio"]/effective(e,p)*guild_factor)) * g["base_price"]
                remote = partial(quote, price=buy(src), **args)
                local = quote(n, price=buy(dst), **args)
                own = n*flow["unit_gold"]
                cap, cap_both = affordable(local, remote), affordable(min(own,local), remote)
                req = n/cap if cap else math.inf
                req_both = n/cap_both if cap_both else math.inf
                base = dict(profile=prof, tier=tier, good=k, scene=scene, quantity=n, q=q,
                            src_raw=src, dst_raw=dst, depth_eff=args["depth"])
                fractions = []
                for h, s in hops:
                    off = bisect.bisect_left(s, req)
                    off_both = bisect.bisect_left(s, req_both)
                    cnt = len(s)
                    # 样本下中位对应一条实际路径；每批发 ceil(N/R) 个单位以保证终点整批入库。
                    rate = s[(cnt-1)//2]
                    sent = math.ceil(n/rate)
                    assert math.floor(sent*rate) >= n
                    landed = remote(sent)
                    sweep.append(dict(**base, hops=h, pairs=cnt, src_sent_median=sent, remote_gold=landed,
                                      local_market_gold=local, self_gold=own, self_producer=flow["building"],
                                      self_days=n/flow["output_per_real_s"]/2,
                                      median_cheapest=min((landed,"remote"),(local,"market"),(own,"self"))[1],
                                      remote_costlier_than_market_pairs=off, remote_not_cheapest_pairs=off_both))
                    fractions.append((h, off/cnt))
                crossing.append(dict(**base, local_market_gold=local, self_gold=own,
                                     max_affordable_sent_market=cap, retention_needed_market=None if not cap else req,
                                     first_any=next((h for h,f in fractions if f>0),None),
                                     first_majority=next((h for h,f in fractions if f>=.5),None),
                                     first_all=next((h for h,f in fractions if f==1),None),
                                     sustained_majority=next((h for h,_ in fractions if all(f>=.5 for x,f in fractions if x>=h)),None),
                                     max_observed_hops=fractions[-1][0]))
    return sweep, crossing, access


def deadlines_and_slippage(world, params, graphs, local, goods, p):
    """控制变量扫描：仓促期限过滤真实路线/本地产速；深度/压力/批量不再与效率变化混淆。"""
    deadlines, response = [], []
    for profile, era, sea, tier, prod_stages in (
            ("T1_land",1,False,1,("EARLY",)), ("T4_sea",4,True,4,("EARLY","MID","LATE"))):
        lt=world["logistics_tiers"][tier]
        speed,logs=coefficients(params,lt,lt,era,True)
        paths=[(r["hops"],sum(r["road_days"])/speed,retention(r,speed,logs)) for r in graphs[sea]]
        for g in goods.values():
            if g["trade_tier"]>tier:
                continue
            k=g["id"]
            guild=.97 if g["trade_tier"]<=2 else 1.
            remote_price=g["base_price"]*max(p["trade_buy_mult_floor"],guild*p["trade_base_buy_to_sell_ratio"]/effective(1.35,p))
            local_price=g["base_price"]*max(p["trade_buy_mult_floor"],guild*p["trade_base_buy_to_sell_ratio"])
            bins=defaultdict(list)
            for h,_,r in paths:
                bins[h].append(r)
            bins={h:sorted(v) for h,v in bins.items()}
            for hubs in (2,25,130):
                for q in (-.75,0.,.75):
                    for n in (25,100,1000):
                        kwargs=dict(side="buy",depth=depth(g,hubs,p),q=q,p=p)
                        market=quote(n,price=local_price,**kwargs)
                        cap=affordable(market,partial(quote,price=remote_price,**kwargs))
                        counts={h:bisect.bisect_left(vals,n/cap) for h,vals in bins.items()}
                        response.append(dict(profile=profile,tier=tier,good=k,hubs=hubs,q=q,quantity=n,
                                             source_raw=1.35,local_raw=1.,local_gold=market,cap_sent=cap,
                                             retention_needed=n/cap,local_cheaper_pairs=sum(counts.values()),
                                             first_majority=next((h for h in sorted(bins) if counts[h]*2>=len(bins[h])),None)))
            for deadline in (5,20,60):
                n=100
                valid=sorted((r["unit_gold"],r["building"],r["mode"],n/r["output_per_real_s"]/2) for r in local
                             if r["good"]==k and r["stage"] in prod_stages and r["output_per_real_s"]*2*deadline>=n
                             and r["inputs_within_tier"]<=tier)
                self_cost=valid[0][0]*n if valid else math.inf
                kwargs=dict(side="buy",depth=depth(g,2,p),q=0,p=p)
                market=quote(n,price=local_price,**kwargs)
                cap=affordable(min(market,self_cost),partial(quote,price=remote_price,**kwargs))
                req=n/cap if cap else math.inf
                # 平价时优先现货本地，其次自产，最后远途；另列远途不贵于两者(含平价)。
                on_time=sum(d<=deadline for _,d,_ in paths)
                remote_at_most=sum(d<=deadline and r>=req for _,d,r in paths)
                cheapest="self" if self_cost<market else "market"
                deadlines.append(dict(profile=profile,tier=tier,good=k,quantity=n,q=0,deadline_game_days=deadline,
                                      local_market_gold=market,self_gold=self_cost if valid else None,
                                      self_building=valid[0][1] if valid else None,self_mode=valid[0][2] if valid else None,
                                      self_days=valid[0][3] if valid else None,local_alternative=cheapest,
                                      on_time_remote_pairs=on_time,remote_on_time_and_not_costlier=remote_at_most,
                                      total_pairs=len(paths)))
    return deadlines,response


def market_checks(goods, p):
    tests, quotes = [], []
    for k,g in goods.items():
        for q in (-1., -.5, 0., .5, 1.):
            for days in (0., 15., 100., 400.):
                decay = -math.log(2)/g["pressure_half_life_days"]
                direct, piece = q*math.exp(decay*days), q
                for _ in range(100):
                    piece *= math.exp(decay*days/100)
                tests.append(dict(test="market_pressure",profile="",tier="",war="",subject=f"{k}/q={q}",
                                  days=days,whole=direct,split100=piece,error=abs(direct-piece)))
            for side in ("buy","sell"):
                for n in (1,100,1000):
                    for hubs in (2,25,130):
                        d = depth(g,hubs,p)
                        base = g["base_price"]*(p["trade_base_buy_to_sell_ratio"] if side=="buy" else 1)
                        kwargs = dict(side=side,price=base,depth=d,q=q,p=p)
                        raw = quote(n,round_gold=False,**kwargs)
                        quotes.append(dict(good=k,side=side,q=q,quantity=n,trade_buildings=hubs,
                                           depth=d,avg_slip=raw/n/base,total_gold=quote(n,**kwargs)))
    # 防拆单检验不与进位/舍分混用。分单的 q 用累计单位数算，不漂移；用 fsum 累加金额。
    g=goods["steel"]
    for side in ("buy","sell"):
        price=g["base_price"]*(p["trade_base_buy_to_sell_ratio"] if side=="buy" else 1.)
        d=g["market_depth"]
        kwargs=dict(side=side,price=price,depth=d,p=p,round_gold=False)
        total=quote(1000,q=0,**kwargs)
        # 逐单在归一化坐标下积分；dq 使用共同边界，避免累加 u 的舍入。
        b=p["trade_pressure_buy_max_mult" if side=="buy" else "trade_pressure_sell_min_mult"]
        pieces=math.fsum(price*d*integral(i/d,(i+1)/d,b) for i in range(1000))
        tests.append(dict(test="batch_vs_1000",profile="",tier="",war="",subject=side,days=0,
                          whole=total,split100=pieces,error=abs(total-pieces)))
    assert max(r["error"] for r in tests)<1e-9
    return tests, quotes
