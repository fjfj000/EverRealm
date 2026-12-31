"""同资源、参考产线秒与基准卖价三种视角；零/负边际和硬上限不可伪造交点。"""
import math
import statistics
from collections import Counter

from model import TIERS

HORIZONS = (20, 100, 300)
TARGETS = ((30, 80), (10, 25), (3, 10), (2, 8), (1, 5))


def build_cost(f, b, caps, n):
    return {r:v*f.growth(b, r, caps[b["tier"]])**(n-1) for r,v in b["first_cost"].items()}


def capital(f, count, caps):
    """从零到给定存量的资源成本；转换前置的重建成本未含，不能解释成可执行建造路径。"""
    total = Counter()
    for bid,n in sorted(count.items()):
        if not n:
            continue
        b = f.b[bid]
        for r,v in b["first_cost"].items():
            g = f.growth(b, r, caps[b["tier"]])
            total[r] += v*(n if g == 1 else math.expm1(n*math.log(g))/(g-1))
    return total


def contribution(f, b, bonus, switch=False):
    flow = b["switch_mode"] if switch else b
    vec = Counter({r:v*bonus for r,v in flow["sec_out"].items()})
    vec.subtract(flow["sec_in"])
    labor = Counter(b.get("cost_professions", {}))
    labor["resident"] += max(0, b["resident_cost"])
    for p,n in labor.items():
        for r,v in f.up[p].items():
            vec[r] -= n*v
    return vec


def roi_model(f, b, bonus, switch=False):
    # 升级直接消耗旧建筑；用「新设施 − 被替代旧设施」计算真实边际，而非把两套产出同时保留。
    net = contribution(f, b, bonus, switch)
    for pre,n in b.get("cost_buildings", {}).items():
        for r,v in contribution(f, f.b[pre], bonus).items():
            net[r] -= n*v
    net = {r:v for r,v in net.items() if abs(v)>1e-12}
    output = (b["switch_mode"] if switch else b)["sec_out"]
    def value(weights):
        if any(r not in weights for r in net.keys() | b["first_cost"].keys()):
            return None
        return sum(v*weights[r] for r,v in net.items())
    weights = {r:1/v for r,v in f.reference.items() if v}
    shadow = value(weights)
    market = value(f.sell)
    reason = ("无直接可积累产出；功能/电容/光环不估价" if not output else
              "缺基准产线" if shadow is None else "净边际不正" if shadow<=0 else "可估：参考产线秒")
    return dict(net=net, weights=weights, shadow=shadow if output else None,
                market=market if output else None, reason=reason)


def pay(cost, weight, delta):
    if delta is None or delta <= 1e-12:
        return None
    return sum(v*weight[r] for r,v in cost.items())/(3600*delta)


def bends(f, b, model, cap):
    """倍数不小于1，成本单调；指数探界+二分精确找到超过阈值的第一座。"""
    delta = model["shadow"]
    if delta is None or delta <= 1e-12:
        return [None]*len(HORIZONS)
    weights = model["weights"]
    g = {r:f.growth(b,r,cap) for r in b["first_cost"]}
    def above(n, horizon):
        return sum(v*weights[r]*g[r]**(n-1) for r,v in b["first_cost"].items()) > 3600*delta*horizon
    result = []
    for horizon in HORIZONS:
        hi = 1
        while hi < 512 and not above(hi, horizon):
            hi *= 2
        if not above(hi, horizon):
            result.append(None)
            continue
        lo = 1
        while lo < hi:
            mid = (lo+hi)//2
            if above(mid,horizon):
                hi = mid
            else:
                lo = mid+1
        result.append(lo)
    return result


def tier_fit(f, models, tier, cap):
    target = TARGETS[TIERS.index(tier)]
    last = []
    for b in f.b.values():
        if b["tier"] != tier:
            continue
        n = bends(f,b,models[b["id"],1.6,False],cap)[1]
        if n is not None:
            last.append(min(n-1,b["max_per_territory"] or n-1))
    # 无可估样本不给假拟合；用可观测的出资门槛另作交叉检查。
    return dict(quantifiable=len(last), median=statistics.median(last) if last else None,
                inside=sum(target[0]<=n<=target[1] for n in last), target=list(target))


def fundable(f, b, cap, net, horizon):
    """直接按每种材料供给反解座数；不等于回本。返回自然上限、施加硬限制后的上限。"""
    ns = []
    for r,v in b["first_cost"].items():
        q = net.get(r,0)*3600*horizon/v
        if q < 1:
            ns.append(0)
        else:
            g = f.growth(b,r,cap)
            if g > 1:
                ns.append(1+math.floor(math.log(q)/math.log(g)+1e-12))
    natural = min(ns) if ns else None
    limit = b["max_per_territory"]
    actual = min(natural,limit) if limit and natural is not None else (natural if natural is not None else limit or None)
    return natural, actual


def inverse_growth(f,models,net,add):
    """反推100h有效末座落在目标区间的档顶；按0.01扫描，空表示该网格无解。
    正净回本/单城筹资分别求，不给功能建筑杜撰经济回报。量纲参照不混用。
    """
    grid=[i/100 for i in range(101,601)]
    aggregate=Counter()
    for bid,b in f.b.items():
        tier=b["tier"]
        low,high=TARGETS[TIERS.index(tier)]
        m=models[bid,1.6,False]
        for kind in ("参考回本","单城筹资"):
            ok=[]
            for g in grid:
                # 只算上下界两个点，等价于在所有n上扫描；硬上限先截断。
                def allowed(n):
                    if b["max_per_territory"] and b["max_per_territory"]<n:
                        return False
                    cost=build_cost(f,b,{tier:g},n)
                    if kind=="单城筹资":
                        return all(net[r]*360000>=q for r,q in cost.items())
                    pb=pay(cost,m["weights"],m["shadow"])
                    return pb is not None and pb<=100
                if allowed(low) and not allowed(high+1):
                    ok.append(g)
                    aggregate[tier,kind,g]+=1
            add("inverse_by_building",building=bid,tier=tier,criterion=kind,valid_min=min(ok) if ok else None,
                valid_max=max(ok) if ok else None,coverage_grid_points=len(ok),target=[low,high],
                scope="均衡1.6×;default;单城T6;100h;网格[1.01,6.00]步长0.01;含硬上限")
    for tier in TIERS:
        for kind in ("参考回本","单城筹资"):
            best=max(aggregate[tier,kind,g] for g in grid)
            winners=[g for g in grid if best and aggregate[tier,kind,g]==best]
            # 可能有不连续并列区间，不把中间落选取值算进去。
            runs=[]
            for g in winners:
                if runs and abs(g-runs[-1][1]-.01)<1e-10:
                    runs[-1][1]=g
                else:
                    runs.append([g,g])
            add("inverse_tier_ranges",tier=tier,criterion=kind,max_buildings_in_target=best,best_tier_cap_intervals=runs,
                total_buildings=sum(b["tier"]==tier for b in f.b.values()),horizon_h=100)


def emit_roi(f, models, caps, opt, add):
    for bid,b in f.b.items():
        for bonus in (1.0,1.6,2.4):
            for switch in ([False,True] if b.get("switch_mode") else [False]):
                m = models[bid,bonus,switch]
                bend = bends(f,b,m,caps[b["tier"]])
                head = dict(option=opt, bonus=bonus, building=bid, mode="SWITCH" if switch else "DEFAULT")
                limit = b["max_per_territory"]
                def status(n):
                    if n is None:
                        return "NA" if m["reason"] != "可估：参考产线秒" else ">512"
                    return "硬上限先到" if limit and n>limit else "可达座数区间"
                add("payback_bends", **head, name=b["name"], tier=b["tier"], hard_cap=limit, reason=m["reason"],
                    converted_from=b.get("cost_buildings",{}), marginal_resource_per_s=m["net"],
                    net_reference_seconds_per_s=m["shadow"], net_market_gold_equiv_per_s=m["market"],
                    first_over_20h=bend[0], first_over_100h=bend[1], first_over_300h=bend[2],
                    status_100h=status(bend[1]),
                    same_resource_first_over_100h={r: max(1,2+math.floor(math.log(360000*m["net"][r]/v) /
                        math.log(f.growth(b,r,caps[b["tier"]]))+1e-12)) for r,v in b["first_cost"].items()
                        if m["net"].get(r,0)>0 and f.growth(b,r,caps[b["tier"]])>1},
                    last_within_100h_after_cap=(
                        min(bend[1]-1, limit or bend[1]-1) if bend[1] is not None else None))
                # 稀疏曲线含每个准确拐点两侧；绝不把硬上限以后的点当成合法座数。
                scan = {1,2,3,5,8,10,20,25,30,50,80} | {k for n in bend if n for k in (n-1,n)}
                for n in sorted(k for k in scan if k>0 and (not limit or k<=limit)):
                    cost = build_cost(f,b,caps,n)
                    same = {r:v/(3600*m["net"][r]) for r,v in cost.items() if m["net"].get(r,0)>0}
                    add("payback_curve", **head, nth=n, resource_costs=cost,
                        payback_reference_h=pay(cost,m["weights"],m["shadow"]),
                        payback_market_h=pay(cost,f.sell,m["market"]), same_resource_component_h=same,
                        self_repay_all_costs_h=max(same.values()) if cost and cost.keys()==same.keys() else None)
