"""累计文化可见性与实际库存：分段解析积分，不抽样。Python 3.9+。"""
import argparse
import csv
import hashlib
import json
import math
import re
import statistics
from pathlib import Path


OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[4]
MODEL, DOC, TEST = "[模型推演]", "[文档记载]", "[实测脚本]"
PATHS = {
    "build": "docs/设定/建筑/输入/buildings.json",
    "profession": "docs/设定/职业/输入/professions.json",
    "faction": "docs/设定/势力/输入/faction_status.json",
    "action": "docs/一次性行动/输入/one_time_actions.json",
    "map": "docs/设定/领地/输入/territory_hierarchy.json",
    "policy": "docs/政策/政策模块策划设计文档_v2.0.md",
    "handoff": "docs/分析/数据统计与数值模拟任务交接文档_v1.0.md",
}
SCENES = {"单城": "神权", "稳健五城": "社会主义", "统一一府": "神权", "提前破盾": "社会主义"}
OPT = {"现行": (1, 1, 1), "保守调幅": (0.9, 1.1, 1.2),
       "均衡": (0.36, 1.35, 1.5), "偏硬核": (1, 1.7, 2.0)}


def sources():
    raw, sha = {}, {}
    for key, path in PATHS.items():
        data = (ROOT / path).read_bytes()
        sha[path] = hashlib.sha256(data).hexdigest()
        print(sha[path], path)
        raw[key] = json.loads(data) if path.endswith(".json") else data.decode()
    return raw, sha


def table(name, rows):
    with (OUT / "tables" / (name + ".csv")).open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def area(age, duration, retain):
    """单城完好产能随重建线性恢复：积分返回等效满产城时。"""
    age = max(age, 0)
    ramp = min(age, duration)
    return retain * ramp + (1 - retain) * ramp * ramp / (2 * duration) + age - ramp


def gross(cities, start, end, rate, mult):
    """单个阶段、固定倍率区间的毛产出；新攻克城从实际到达时刻才开始贡献。"""
    cityHours = sum(area(end-h, d, r) - area(start-h, d, r) for _, h, _, r, d in cities)
    return rate * 3600 * mult * cityHours


def occupations(scene, ids, param):
    schedules = {"单城": [], "稳健五城": [(105, True), (130, False), (160, True), (190, True)],
                 "统一一府": [(108 + i * 4, i % 5 == 4) for i in range(24)],
                 "提前破盾": [(40 + i * 4, False) for i in range(24)]}
    holdings = [(ids[0], 0, "建城", 0.2, 50)]
    for city, (hour, peace) in zip(ids[1:], schedules[scene]):
        key = "conquest_" + ("persuasion_" if peace else "") + "building_intact_ratio"
        holdings.append((city, hour, "劝降" if peace else "武力", param[key], 6 if peace else 24))
    return holdings


def sim(scene, cities, rates, daily, daysPerHour, gates, policy, actions):
    # 一次性事件只纳入可从配置读取的必发文化（分支均不动文化）。
    actionAt = {120: "ACT_EXP_CIRCUMNAV", 170: "ACT_ECO_GOLD_STANDARD", 220: "ACT_REL_GREAT_COUNCIL"}
    branch = ["GOV_MONARCHY", "GOV_THEOCRACY"] if SCENES[scene] == "神权" else ["GOV_CIVIC", "GOV_SOCIALISM"]
    policyAt = dict(zip([5, 15, 80], ["GOV_ELDER", *branch]))
    if SCENES[scene] == "社会主义":
        policyAt[90] = "GOV_COMMUNIST_MANIFESTO"
    staff = {"teacher": 2, "monk": 3 if SCENES[scene] == "神权" else 0,
             "marx_scholar": 1 if SCENES[scene] == "社会主义" else 0}
    earned = wallet = production = eventGain = policyCost = actionCost = 0.0
    costs = dict.fromkeys(daily, 0.0)
    mult = 1.0
    crossed, rows, activity = {}, [], []

    def amount(start, end):
        stage = 0 if start < 100 else 1 if start < 300 else 2
        return gross(cities, start, end, rates[stage], mult)

    def record(hour):
        rows.append(dict(scene=scene, hour=hour, cities=sum(h <= hour for _, h, *_ in cities),
                         building_earned=round(production, 6), event_earned=eventGain,
                         total_earned=round(earned, 6), wallet=round(wallet, 6),
                         **{k+"_spent": round(v, 6) for k, v in costs.items()},
                         action_spent=actionCost, policy_spent=policyCost, evidence=MODEL))

    def newGates(before, after, hit):
        for gate in sorted({v for levels in gates.values() for v in levels}):
            if before < gate <= after and gate not in crossed:
                crossed[gate] = hit(gate)

    record(0)
    for end in range(1, 301):
        start = end - 1
        inc = amount(start, end)

        def exactHit(gate):
            lo, hi = start, end
            for _ in range(45):
                mid = (lo + hi) / 2
                if earned + amount(start, mid) < gate:
                    lo = mid
                else:
                    hi = mid
            return hi

        newGates(earned, earned + inc, exactHit)
        production += inc
        earned += inc
        wallet += inc
        # 仅成熟且重建完毕的城市在100h以后配齐固定整数职业；不把消费倒扣历史获得。
        active = sum(start >= max(100, h+d) for _, h, _, _, d in cities)
        for job, perDay in daily.items():
            expense = active * staff[job] * perDay * daysPerHour
            costs[job] += expense
            wallet -= expense
        assert wallet >= 0  # 主轨迹供得起；未允许欠费或用小数人口隐性救场
        if end in policyAt:
            pid = policyAt[end]
            level, fee, effect = policy[pid]
            assert earned >= gates["现行"][level-1] and wallet >= fee
            wallet -= fee
            policyCost += fee
            if pid == "GOV_ELDER":
                mult += float(re.search(r"文化产出\+([\d.]+)%", effect)[1]) / 100
            activity.append(dict(scene=scene, hour=end, id=pid, cost=fee, gain=0, evidence=MODEL))
        if end in actionAt:
            a = actions[actionAt[end]]
            assert a["cost_scaling"] == "FIXED" and a["max_uses"] == 1
            fee = a["cost"].get("culture", 0)
            gain = sum(int(n.replace(",", "")) for item in a["guaranteed"]
                       for n in re.findall(r"文化\+([\d,]+)", item["desc"]))
            assert wallet >= fee
            wallet += gain - fee
            actionCost += fee
            newGates(earned, earned + gain, lambda _: end)
            earned += gain
            eventGain += gain
            activity.append(dict(scene=scene, hour=end, id=a["id"], cost=fee, gain=gain, evidence=MODEL))
        assert abs(earned - (wallet + sum(costs.values()) + policyCost + actionCost)) < 1e-6
        record(end)
    # 300h之后不假设更多扩张/事件：末态满产线性外推，明确与观察窗内解分列。
    assert all(300 >= h+d for _, h, _, _, d in cities)
    tail = len(cities) * mult * rates[2] * 3600
    visibility = []
    for opt, levels in gates.items():
        times = []
        for level, gate in enumerate(levels, 1):
            hour = crossed.get(gate, 300 + (gate-earned)/tail)
            times.append(hour)
            visibility.append(dict(scene=scene, option=opt, level=level, gate=gate, hour=round(hour, 5),
                                   within_300h=hour <= 300, basis="窗内积分" if hour <= 300 else "末态外推", evidence=MODEL))
        assert times == sorted(times)
    return rows, visibility, activity


def main(seed):
    raw, sha = sources()
    b, p, f, a = (raw[k] for k in ("build", "profession", "faction", "action"))
    txt = raw["policy"]
    gateText = txt.split("### 2.1")[1].split("### 2.2")[0]
    base = [int(g.replace(",", "")) for g in re.findall(r"^\| [1-6] \| `([\d,]+)`", gateText, re.M)]
    assert len(base) == 6 and "totalCultureEarned" in txt and "消费不回退" in txt
    policy = {}
    for pid, level, cost, effect in re.findall(r"^\| `(GOV_[A-Z_]+)` \| [^|\n]+ \| ([1-6]) \| .*? \| .*? \| ([\d,]+)/[\d,]+/[\d,]+ \| ([^|\n]+)", txt, re.M):
        policy[pid] = int(level), int(cost.replace(",", "")), effect
    policyCount = len(re.findall(r"^\| (?:\*\*[^|\n]+\*\* \| )?`[A-Z_0-9]+` \| [^|\n]+ \| [1-6] \|", txt, re.M))
    assert policyCount == 109
    gates = {k: base[:3] + [round(v*m) for v, m in zip(base[3:], multipliers)] for k, multipliers in OPT.items()}
    buildings = {item["id"]: item for item in b["buildings"]}
    rates = [sum(buildings[bid]["sec_out"].get("culture", 0) * n for bid, n in s["buildings"].items()) for s in b["stage_presets"]]
    daily = {x["profession_id"]: x["daily_amount"] for x in p["upkeeps"] if x["resource_id"] == "culture"}
    daysPerHour = 3600/b["time_benchmark"]["real_seconds_per_game_day"]
    params = {x["id"]: x["value"] for x in f["faction_params"]}
    actions = {x["id"]: x for x in a["actions"]}
    territories = raw["map"]["territories"]
    pref = next(pid["id"] for pid in raw["map"]["prefectures"] if sum(t["prefecture_id"] == pid["id"] for t in territories) == 25)
    ids = sorted(t["id"] for t in territories if t["prefecture_id"] == pref)
    series, visibility, ledger, annex = [], [], [], []
    for scene in SCENES:
        cities = occupations(scene, ids, params)
        s, v, log = sim(scene, cities, rates, daily, daysPerHour, gates, policy, actions)
        series += s
        visibility += v
        ledger += log
        annex += [dict(scene=scene, city=city, hour=h, mode=mode, start_capacity=r, recovery_hours=d, evidence=MODEL)
                  for city, h, mode, r, d in cities]
    checks = []
    for retain, dur in [(0, 24), (0.6, 24), (0.95, 6), (1, 24)]:
        whole = area(40, dur, retain)
        parts = math.fsum(area((i+1)*0.4, dur, retain)-area(i*0.4, dur, retain) for i in range(100))
        exact = 40 - dur * (1-retain) / 2
        diff = max(abs(parts-whole), abs(whole-exact))
        assert diff < 1e-9
        checks.append(dict(check=f"T02_retain_{retain}", value=diff, unit="满产城时误差", evidence=TEST))
    stressCities = [(t["id"], 0, "满产", 1.0, 1) for t in territories]
    high = gross(stressCities, 300, 301, rates[-1], 1)
    zero = gross([], 0, 1, rates[0], 1)
    assert high == len(territories)*rates[-1]*3600 and zero == 0
    checks.extend([dict(check="130城末期无加成满产", value=high, unit="文化/h", evidence=MODEL),
                   dict(check="零城零产出", value=zero, unit="文化/h", evidence=TEST),
                   dict(check="零库存且零产出时一名教师每日缺口", value=daily["teacher"], unit="文化/日，无法维持", evidence=MODEL)])
    assert all(v["hour"] > 0 for v in visibility) and len(visibility) == 96
    spread = []
    for opt in gates:
        for lv in range(1,7):
            hours = [row["hour"] for row in visibility if row["option"]==opt and row["level"]==lv]
            spread.append(dict(option=opt, level=lv, minimum=min(hours), median=statistics.median(hours),
                               maximum=max(hours), within_300h=sum(h<=300 for h in hours), tracks=len(hours), evidence=MODEL))
    # 同一扩张日历替换为全武力或全劝降，隔离保留率与重建时间影响。
    counter = []
    for mode, r, dur in [("全武力", params["conquest_building_intact_ratio"], 24),
                         ("全劝降", params["conquest_persuasion_building_intact_ratio"], 6)]:
        cc = occupations("统一一府", ids, params)
        cc = [cc[0]] + [(cid, h, mode, r, dur) for cid, h, *_ in cc[1:]]
        s, _, _ = sim("统一一府", cc, rates, daily, daysPerHour, gates, policy, actions)
        counter.extend(dict(mode=mode, **s[h]) for h in (125, 150, 200, 300))
    (OUT / "tables").mkdir(exist_ok=True)
    for name, result in [("hourly", series), ("visibility", visibility), ("transactions", ledger),
                         ("annexations", annex), ("checks", checks), ("matched_annexation", counter), ("track_spread", spread)]:
        table(name, result)
    snap = [r for r in series if r["hour"] in [50, 100, 150, 200, 300]]
    get = lambda scene, opt, lv: next(v["hour"] for v in visibility if (v["scene"],v["option"],v["level"]) == (scene,opt,lv))
    assumptions = [
        "确定性情景；建筑/sec按3600秒每小时、职业/day按1800游戏日每小时；全势力汇总文化，不移植前主的历史文化或钱包。",
        "开局只具前期文化产能的20%，50h线性满产；100h切换中期预设，300h起切换后期。占领当日新增现阶段预设的60%/95%有效产能，24h/6h线性重建；是产能期望而非小城单栋可分割。资源保留35%/85%不乘在文化产出上。",
        "分城开工/扩张时间见annexations；提前破盾在40h，条件1兵营及>=50战斗兵假定满足。统一一府使用真实25城府ID："+pref+"。劝降成本能否凑齐不由本任务证明。",
        "100h起每座完成重建的城2教师+神权3僧侣或社会主义1马克思学者；不并用互斥路线。对应训练建筑已配齐，居民与非文化资源充足。职业日耗作等额连续积分，未逐日模拟高阶断供死亡。",
        "5/15/80h购买长老制/柱政策/子政策；社会主义90h补共产宣言。计入长老制未来文化+5%；假设所需信仰与其他前置可用。门槛候选仅变Lv4~6，不影响模拟购买的Lv1~3。",
        "每轨120/170/220h满足首航/金本位/宗教会议条件，执行一次，计文化扣费与必发包；不合并全部100项行动，不预测玩家实际触发率。无其它事件、科技/特色加成、城际输血、供电/粮食崩溃；300h后可见时间仅作末态恒速外推。",
    ]
    options = [dict(option_id=f"OPT_{i}", label=name, params={"gates": gates[name]},
                    key_outcomes={scene: {f"Lv{lv}_h": get(scene,name,lv) for lv in (4,5,6)} for scene in SCENES},
                    evidence=MODEL) for i, name in enumerate(list(OPT)[1:], 1)]
    flags = [dict(severity="P1", metric="single_lv4_hour", observed=get("单城","现行",4),
                  target_range=[100,100], note="100h为策划约数参考，而非精确验收线。", evidence=MODEL),
             dict(severity="P1", metric="early_conquest_vs_single_lv6_hours", observed=[get(s,"现行",6) for s in ("提前破盾","单城")],
                  target_range=None, note="同一后期门槛对不同城数的到达时长悬殊；无统一Lv6目标。", evidence=MODEL)]
    data = dict(task_id="TASK-03",generated_at="2026-12-31T16:51:00+08:00",timestamp_basis="批次逻辑时间",
                seed=seed,sample_size=4,method="确定性四轨迹，无随机抽样", source_snapshots=dict(sha256=sha,buildings_count=len(buildings),
                professions_count=len(p["professions"]),actions_count=len(actions),policy_count=policyCount,territories_count=len(territories),
                stage_culture_per_real_second=rates,job_culture_per_day=daily,evidence=DOC),assumptions=assumptions,
                red_flags=flags,sweeps=[dict(param_name="Lv4~6可见门槛",values=gates,results=visibility),
                dict(param_name="同轨吞并方式", values=["全武力","全劝降"], results=counter)], candidate_options=options,
                checkpoints=snap, checks=checks, visibility_distribution=spread,
                detail_files=["tables/hourly.csv","tables/annexations.csv","tables/transactions.csv"])
    (OUT/"metrics.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n", encoding="utf-8")
    lines = ["# TASK-03｜多领地累计文化与政策可见时间", "", "政策看历史毛获得，不能用余额推迟已经可见的等级。下列“可见”不代表已买到该政策。", "",
             f"{DOC} 预设单城文化 {rates} /真实秒；{daysPerHour:g} 游戏日/真实小时。职业支出分别为 "+
             "、".join(f"{k} {v*daysPerHour:g}/人/h" for k,v in daily.items())+"。",
             f"{MODEL} 100h 单城累计 {next(r['total_earned'] for r in snap if r['scene']=='单城' and r['hour']==100):,.0f}；现行 Lv4 到 {get('单城','现行',4):.2f}h 才可见。不能把文档的约100h当作实际观测值。", "",
             "| 轨迹 | 300h 毛获得 / 钱包 | 现行 Lv4 / Lv5 / Lv6 可见小时 |", "|---|---:|---:|"]
    for scene in SCENES:
        r = next(r for r in snap if r["hour"]==300 and r["scene"]==scene)
        lines += [f"| {MODEL} {scene} | {r['total_earned']:,.0f} / {r['wallet']:,.0f} | "+
                  " / ".join(f"{get(scene,'现行',i):.2f}" for i in (4,5,6))+" |"]
    lines += ["",f"{MODEL} 固定统一一府日程，300h全武力/全劝降毛获得分别为 {counter[3]['total_earned']:,.0f} / {counter[7]['total_earned']:,.0f}；比较只隔离产能损失，不代表劝降预算可行。", "",
              "| 候选（Lv1~3不变） | Lv4 / Lv5 / Lv6 门槛 | 单城 Lv4 h | 统一一府 Lv5 / Lv6 h |", "|---|---:|---:|---:|"]
    for name in list(OPT)[1:]:
        lines += [f"| {MODEL} {name} | "+"/".join(f"{n:,}" for n in gates[name][3:])+f" | {get('单城',name,4):.2f} | {get('统一一府',name,5):.2f} / {get('统一一府',name,6):.2f} |"]
    lines += ["", f"{MODEL} 均衡方案将单城100h毛获得就近取整到36,000作为Lv4门槛，{get('单城','均衡',4):.2f}h可见；另两档保留较高的早期门槛，供对照。",
              "红灯：调高统一后门槛也会延长单城尾部。超过300h的数字全部是恒末速外推，不是已达标记录。无多城后期目标时不据此拍板。", "",
              "模型口径与未覆盖：", *["- "+s for s in assumptions],
              "", f"{TEST} 4轨×4方案×6级=96行；逐小时守恒与非负、门槛单调、1段/100段重建误差<1e-9。见 tables/checks.csv；源文件摘要及全部达标时间在 metrics.json。"]
    (OUT/"summary.md").write_text("\n".join(lines)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, required=True, help="统一归档参数；确定性模型不使用随机数")
    main(parser.parse_args().seed)
