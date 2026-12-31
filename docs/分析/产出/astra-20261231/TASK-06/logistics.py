"""BL-02B：最短耗时与实际物流损耗分开计算；路线保留全部边，可独立回放。"""
import heapq
import math
import statistics
from collections import defaultdict
from decimal import Decimal

ROADS = ("MAIN_ROAD", "RIVER_FERRY", "HILL_PASS", "COASTAL_SEA")
TECH_IDS = ("TECH_GOV_GUILD", "TECH_CUL_MARITIME_EXPLORE", "TECH_MATH_OPERATIONS", "TECH_GOV_INTELL_DISPATCH")
PROFILES = [(f"T{era}_{net}", era, net == "sea") for era in range(5)
            for net in (("land",) if era < 2 else ("land", "sea"))]
OPPOSITE = {frozenset(("P_CS", "P_PZ")), frozenset(("P_JY", "P_LY"))}


def routes(world, hierarchy, params, sea):
    nodes = {n["id"]: n for n in hierarchy["territories"]}
    adj = defaultdict(list)
    segments = {}
    for e in world["edges"]:
        assert e["is_bidirectional"]
        if e["edge_kind"] == "SEA_LANE" and not sea:
            continue
        road = e["road_type"]
        # 用整数化的距离×道路耗时倍率避免浮点虚假破同价；字典序路径确定唯一代表。
        w = Decimal(str(e["distance"])) * Decimal(str(params["road_cost_mult_" + road.lower()])) * 1000000
        assert w == int(w)
        a, b = e["from_territory_id"], e["to_territory_id"]
        for u, v in ((a, b), (b, a)):
            adj[u].append((v, int(w)))
            segments[u, v] = (ROADS.index(road), float(w) / 1e6 / params["convoy_base_speed_per_day"], e["id"])
    result = []
    for a in sorted(nodes):
        pq = [(0, (a,))]
        solved = {}
        while pq:
            dist, path = heapq.heappop(pq)
            u = path[-1]
            if u in solved:
                continue
            solved[u] = (dist, path)
            for v, w in adj[u]:
                if v not in solved:
                    heapq.heappush(pq, (dist + w, path + (v,)))
        assert len(solved) == len(nodes)
        for b in sorted(k for k in nodes if k > a):
            seq = [segments[u, v] for u, v in zip(solved[b][1], solved[b][1][1:])]
            hours = tuple(math.fsum(t for r, t, _ in seq if r == i) for i in range(len(ROADS)))
            same_county = nodes[a]["county_id"] == nodes[b]["county_id"]
            pa, pb = nodes[a]["prefecture_id"], nodes[b]["prefecture_id"]
            geo = "same_county" if same_county else ("same_pref_other_county" if pa == pb else "cross_pref")
            result.append(dict(a=a, b=b, county_a=nodes[a]["county_id"], county_b=nodes[b]["county_id"],
                               pref_a=pa, pref_b=pb, geography=geo, opposite=frozenset((pa, pb)) in OPPOSITE,
                               road_days=hours, seq=seq, hops=len(seq)))
    return result


def qtile(sorted_values, p):
    """路线均等权，P10/P50/P90 为线性插值(type 7)。"""
    x = p * (len(sorted_values) - 1)
    i = int(x)
    return sorted_values[i] + (x-i) * (sorted_values[min(i+1, len(sorted_values)-1)]-sorted_values[i])


def summarize(series, prefix):
    s = sorted(series)
    return {f"{prefix}_{name}": round(v, 10) for name, v in (
        ("min", s[0]), ("p10", qtile(s, .1)), ("p50", qtile(s, .5)),
        ("p90", qtile(s, .9)), ("max", s[-1]), ("mean", statistics.mean(s)))}


def coefficients(params, tier_a, tier_b, era, war, scale=1):
    base = (tier_a["loss_reduce_ratio"] + tier_b["loss_reduce_ratio"]) / 2
    speed = 1 + (tier_a["speed_bonus_ratio"] + tier_b["speed_bonus_ratio"]) / 2
    if era >= 3:
        # world_map.json 此提速仅出现在参数描述；与策划 §2.2 双源核过。
        speed += .10
    boost = (params["convoy_tech_ops_loss_reduce"] if era >= 3 else 0) + (
        params["convoy_tech_dispatch_loss_reduce"] if era >= 4 else 0)
    loss_logs = []
    for r in ROADS:
        guild = params["convoy_tech_guild_loss_reduce"] if era >= 1 and r != "COASTAL_SEA" else 0
        relief = min(params["convoy_loss_reduction_cap"], base + boost + guild)
        rate = params["convoy_daily_loss_" + r.lower()] * (1-relief) * scale
        rate *= params["convoy_under_attack_loss_mult"] if war else 1
        loss_logs.append(math.log1p(-min(.45, rate)))
    return speed, loss_logs


def retention(route, speed, logs):
    return math.exp(sum(t*c for t, c in zip(route["road_days"], logs))/speed)


def whole_vs_100(route, speed, logs):
    """按整条路线时间轴切 100 段。跨边界需按真正重叠时长换损率，不能把总指数除100自证。"""
    ends, total = [], 0
    for r, d, _ in route["seq"]:
        total += d/speed
        ends.append((total, r))
    partial, edge, start = 1.0, 0, 0.
    for k in range(1, 101):
        target = total*k/100 if k != 100 else total
        while start < target and edge < len(ends):
            stop, road = ends[edge]
            until = min(stop, target)
            partial *= math.exp(logs[road]*(until-start))
            start = until
            if until >= stop:
                edge += 1
    direct = retention(route, speed, logs)
    assert edge == len(ends) and abs(partial-direct) < 1e-9
    assert math.floor(1000*partial) == math.floor(1000*direct)
    return direct, partial


def tags(route):
    h, g = route["hops"], route["geography"]
    yield "all", "all"
    yield "hop", str(h)
    yield "geography", g
    yield "road_use", "uses_sea" if route["road_days"][-1] > 0 else "land_only"
    yield "hop_geography", f"{h}/{g}"
    if h == 1:
        yield "requested", "adjacent_1"
    if g == "same_county" and 2 <= h <= 3:
        yield "requested", "same_county_2_3"
    if g == "cross_pref" and 5 <= h <= 8:
        yield "requested", "cross_pref_5_8"
    if 10 <= h <= 15:
        yield "hop_band", "10_15"
        if route["opposite"]:
            yield "requested", "opposite_pref_10_15"


def enumerate_graph(world, hierarchy, techs):
    params = {p["id"]: p["value"] for p in world["world_map_params"]}
    assert "运速+10%" in next(p["desc"] for p in world["world_map_params"] if p["id"] == "convoy_tech_ops_loss_reduce")
    assert set(TECH_IDS) <= {t["id"] for t in techs["techs"]}
    graphs = {sea: routes(world, hierarchy, params, sea) for sea in (False, True)}
    for land, sea in zip(graphs[False], graphs[True]):
        assert (land["a"], land["b"]) == (sea["a"], sea["b"])
        assert sum(sea["road_days"]) <= sum(land["road_days"]) + 1e-10
    paths = [dict(network="sea_enabled" if sea else "land", **{k: v for k, v in r.items() if k not in ("seq", "road_days")},
                  **{rname.lower()+"_base_days": v for rname, v in zip(ROADS, r["road_days"])},
                  edge_ids="|".join(s[2] for s in r["seq"])) for sea, rs in graphs.items() for r in rs]
    return params, graphs, paths


def logistics(world, params, graphs):
    heat, checks, by_hop = [], [], {}
    tiers = world["logistics_tiers"]
    for profile, era, sea in PROFILES:
        rs = graphs[sea]
        bins = defaultdict(list)
        for i, r in enumerate(rs):
            for tag in tags(r):
                bins[tag].append(i)
        for tier in tiers:
            for war in (False, True):
                speed, logs = coefficients(params, tier, tier, era, war)
                days = [sum(r["road_days"])/speed for r in rs]
                rates = [retention(r, speed, logs) for r in rs]
                assert 0 < min(rates) <= max(rates) < 1
                label = dict(profile=profile, tier=tier["tier_order"], war=int(war))
                for (axis, key), idx in bins.items():
                    vals = [rates[i] for i in idx]
                    heat.append(dict(**label, axis=axis, key=key, n=len(idx),
                                     **summarize([days[i] for i in idx], "days"),
                                     **summarize(vals, "continuous"),
                                     **summarize([math.floor(v*1000)/1000 for v in vals], "delivered_1000")))
                    if axis == "hop" and war:
                        by_hop[profile, tier["tier_order"], int(key)] = sorted(vals)
                # 每配置覆盖所有实际出现的道路组合（包括混合海陆），每组取最长路径。
                reps = {}
                for i, r in enumerate(rs):
                    mask = tuple(i for i, d in enumerate(r["road_days"]) if d)
                    if mask not in reps or days[i] > days[reps[mask]]:
                        reps[mask] = i
                for i in reps.values():
                    r = rs[i]
                    one, split = whole_vs_100(r, speed, logs)
                    checks.append(dict(test="convoy", **label, subject=r["a"]+"/"+r["b"],
                                       days=days[i], whole=one, split100=split, error=abs(one-split)))
    return heat, checks, by_hop
