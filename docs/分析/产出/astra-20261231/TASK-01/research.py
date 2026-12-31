"""势力科研财务模型：科学工时、每一项成本/前置和时代总账分别报告。"""
import statistics
from collections import Counter

from model import CITIES, TYPES, bottleneck, issues, rates

PATH_CITIES = (1, 1, 1, 3, 6, 15, 25)
STRICT_WINDOWS = {5:(80,140), 6:(180,300)}


def emit_research(f, layouts, option, bonus, add):
    groups = []
    cumulative = dict.fromkeys(CITIES,0.0)
    path_h = 0.0
    for era, e in enumerate(f.eras):
        items = [t for t in f.tech if t["era"]==e["id"]]
        costs = Counter()
        for t in items:
            costs.update(t["cost"])
        count, switch, jobs = layouts[era]
        for cities in CITIES:
            s = rates(f,count,switch,jobs,bonus,cities)
            rate = s["net"]["science"]*cities
            supply = dict(s["net"])
            supply["science"] = rate
            head = dict(option=option, bonus=bonus, cities=cities, era=e["id"], template=TYPES[era])
            hours = []
            unavailable = set()
            red = issues(s)
            for t in items:
                # 科学汇集为理论帝国产能；物资按单个支付城市净速率，不假设瞬传。
                h = t["cost"]["science"]/3600/rate
                hours.append(h)
                h_all, binding = bottleneck(t["cost"], supply)
                missing = sorted(b for b in t.get("prereq_buildings",[]) if not count[b])
                unavailable.update(missing)
                tags = "|".join(k for k,cond in (("断供",bool(red)),("无产线",h_all is None),
                                     ("缺建筑",bool(missing)),("需领地特色",bool(t.get("scope_trait_id")))) if cond)
                add("research_items", **head, tech=t["id"], name=t["name"], faction_science_s=rate,
                    cost=t["cost"], science_only_h=h, concurrent_material_h=h_all,
                    limiting_or_absent=binding, prereq_techs=t.get("prereq_techs",[]),
                    missing_buildings=missing, scope_trait=t.get("scope_trait_id",""), feasibility=tags or "以科技前置已达为条件")
            total = sum(hours)
            elapsed_all, r = bottleneck(costs,supply)
            cumulative[cities] += total
            if cities == PATH_CITIES[era]:
                path_h += total
            window = STRICT_WINDOWS.get(era)
            hits = sum(window[0]<=h<=window[1] for h in hours) if window else None
            row = dict(**head, tech_count=len(items), faction_science_s=rate, anchor_science_s=e["typical_science_per_sec"],
                       hours_anchor=e["hours_anchor"], assignment_single_h=window or [], single_min_h=min(hours),
                       single_p50_h=statistics.median(hours), single_max_h=max(hours), within_strict_n=hits,
                       era_science_only_h=total, all_through_era_science_only_h=cumulative[cities],
                       resource_costs=dict(costs), era_parallel_material_h=elapsed_all,
                       limiting_or_missing_resource=r, missing_buildings=sorted(unavailable), local_deficits=red,
                       zero_stock_full_unlock="不可达" if red or elapsed_all is None or unavailable else "仍须科技/地域前置")
            add("research_eras", **row)
            groups.append(row)
            if cities == PATH_CITIES[era]:
                # early hours_anchor 是世界开局历时，不是每项科研时长；不加人为等待来伪造命中。
                phase = [int(h) for h in e["hours_anchor"].rstrip("h").split("~")] if era<=4 else []
                add("research_path", **head, new_era_science_h=total, elapsed_science_only_h=path_h,
                    compare_type="达到本时代结束时历时（非单项）" if phase else "单项区间",
                    design_hours_anchor=e["hours_anchor"], cumulative_minus_anchor_hi_h=path_h-phase[1] if phase else None,
                    anchor_check=("区间内" if phase[0]<=path_h<=phase[1] else "偏早" if path_h<phase[0] else "偏晚")
                        if phase else f"{hits}/{len(items)}（交接严格单项）",
                    excluded_costs="建设、研究前置/重建、库存物流、声望、失业与断供时间未补入")
        # 时代全表成本在每个资源上单独求和，不跨单位。
    return groups


def constrained_path(f, layouts, option, bonus, add, case="原配建", prestige=0):
    """可证伪的零库存逐项路线：全表 AND 前置、缺建筑或产线时不解锁。
    每阶段先冻结预设；共享科学与单个支付城市的实物账各自结转，不从扩张造库存。
    工厂按成熟快照供给，这是对建设最宽松的情形，并非从一座小屋开始的引擎时间。
    """
    stock, owned = Counter(prestige=prestige), set()
    elapsed = 0.0
    phase_ends = {}
    old_supply = {}
    for i,cities in enumerate(PATH_CITIES):
        # 仅在补建反事实中执行100h正常保护、300h转后期的阶段起点，等待时旧城继续生产。
        gate = 0 if case=="原配建" else {3:100,4:300}.get(i,0)
        if gate>elapsed:
            for r,v in old_supply.items():
                if r not in {"power","scout_power"}:
                    stock[r] += (gate-elapsed)*3600*v
            elapsed = gate
        stocks = layouts[i][0]
        data = rates(f,*layouts[i],bonus,cities)
        supply = data["net"].copy()
        supply["science"] *= cities
        pending = {t["id"]:t for t in f.tech if t["era"]==f"T{i}"}
        while pending:
            choices = []
            blocked = {}
            for tid,t in pending.items():
                # 此支线按「全表合资格」给定遗迹领地，已足够有利；其他前置不能跳过。
                need_b = [bid for bid in t.get("prereq_buildings",[]) if not stocks[bid]]
                need_t = [key for key in t.get("prereq_techs",[]) if key not in owned]
                debt = {r:max(0,q-stock[r]) for r,q in t["cost"].items() if q-stock[r]>1e-8}
                wait,resource = bottleneck(debt,supply)
                if need_b or need_t or wait is None or issues(data):
                    blocked[tid] = dict(buildings=need_b, techs=need_t,
                                        absent_resource=resource if wait is None else "", deficits=issues(data))
                else:
                    choices.append((wait,tid,resource))
            if not choices:
                add("research_ledger", option=option, case=case, bonus=bonus, cities=cities, era=f"T{i}", event="阻断", tech="",
                    elapsed_h=elapsed, wait_h=None, binding="", owned=len(owned), remaining=len(pending),
                    notes=blocked)
                return dict(owned=len(owned), stop_era=f"T{i}", elapsed_h=elapsed, blocked_techs=sorted(blocked),
                            phase_ends_h=phase_ends, initial_external_prestige=prestige)
            wait,tid,resource = min(choices)
            for r in f.r:
                if r not in {"power","scout_power"}:
                    stock[r] += supply[r]*3600*wait
            stock.subtract(pending[tid]["cost"])
            assert min(stock.values()) >= -1e-5
            owned.add(tid)
            del pending[tid]
            elapsed += wait
            add("research_ledger", option=option, case=case, bonus=bonus, cities=cities, era=f"T{i}", event="已支付", tech=tid,
                elapsed_h=elapsed, wait_h=wait, binding=resource, owned=len(owned), remaining=len(pending), notes={})
        phase_ends[f"T{i}"]=elapsed
        old_supply=supply
    return dict(owned=len(owned), stop_era=None, elapsed_h=elapsed, blocked_techs=[],
                phase_ends_h=phase_ends, initial_external_prestige=prestige)
