"""信仰四线：本地实物账、势力点数和可比量纲。只依赖 Python 标准库。"""
import argparse
import csv
import hashlib
import json
import re
import os
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
DOC = "[文档记载]"
MODEL = "[模型推演]"
TEST = "[实测脚本]"
HOURS = [10, 50, 100, 200, 300]
CITIES = [1, 3, 6, 15, 25, 130]
PATHS = {
    "build": "docs/设定/建筑/输入/buildings.json",
    "prof": "docs/设定/职业/输入/professions.json",
    "res": "docs/设定/资源/输入/resources.json",
    "units": "docs/设定/兵种/输入/units.json",
    "tech": "docs/科技/输入/tech_tree.json",
    "action": "docs/一次性行动/输入/one_time_actions.json",
    "policy": "docs/政策/政策模块策划设计文档_v2.0.md",
    "todo": "docs/政策/云端知识库同步与跨模块联调待办清单.md",
}


def load():
    data, hashes = {}, {}
    for key, path in PATHS.items():
        raw = (ROOT / path).read_bytes()
        hashes[path] = hashlib.sha256(raw).hexdigest()
        print(hashes[path], path)
        data[key] = json.loads(raw) if path.endswith(".json") else raw.decode()
    return data, hashes


def parsePolicies(text):
    # 前置列内有 Markdown 转义的 OR 竖线；特色行还多一列府名，按费用列定位。
    result = {}
    for line in text.splitlines():
        fields = [x.strip().strip("`") for x in re.split(r"(?<!\\)\|", line)[1:-1]]
        for i, field in enumerate(fields):
            if re.fullmatch(r"[\d,]+/[\d,]+/[\d,]+", field):
                offset = 1 if fields[0].startswith("**") else 0
                pid = fields[offset]
                assert pid not in result and re.fullmatch("[A-Z_0-9]+", pid)
                result[pid] = (fields[offset+1], list(map(int, field.replace(",", "").split("/"))), line)
    assert len(result) == 109
    return result


def index(items):
    return {x["id"]: x for x in items}


def num(x):
    return Fraction(str(x))


def row(**kw):
    return {"evidence": MODEL, **kw}


def export(tables, metrics, summary):
    folder = HERE / "tables"
    folder.mkdir(exist_ok=True)
    for name, rows in tables.items():
        with (folder / (name + ".csv")).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
            w.writeheader()
            for r in rows:
                w.writerow({k: json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else v for k, v in r.items()})
    (HERE / "metrics.json").write_text(json.dumps({**metrics, "tables": tables}, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    (HERE / "summary.md").write_text(summary)


def main(seed):
    d, hashes = load()
    b, p = index(d["build"]["buildings"]), index(d["prof"]["professions"])
    policies = parsePolicies(d["policy"])
    techs, actions = index(d["tech"]["techs"]), index(d["action"]["actions"])
    day = d["build"]["time_benchmark"]["real_seconds_per_game_day"]
    assert day == d["prof"]["time_benchmark"]["game_day_real_seconds"] == 2
    assert not any("僧侣兵" == x["name"] for x in d["units"]["units"])
    soldierLine = re.search(r"维持消耗（云端原值）：每日 `([\d.]+) 食物, ([\d.]+) 黄金, ([\d.]+) 信仰`", d["todo"])
    soldierFood, soldierGold, original = map(float, soldierLine.groups())
    upkeep = {i: {u["resource_id"]: u["daily_amount"] for u in d["prof"]["upkeeps"] if u["profession_id"] == i} for i in p}
    training = {i: {u["resource_id"]: u["total_amount"] for u in d["prof"]["training_costs"] if u["profession_id"] == i} for i in p}
    rates = {i: b[i]["sec_out"]["faith"] if i in b else p[i]["effect_value"] for i in ("temple", "monk", "marx_scholar", "dbc_media")}
    routeB = {i: i if i in b else p[i]["train_building_id"] for i in rates}
    spends = {}
    for pid, (name, (culture, faith, knowledge), _) in policies.items():
        if faith:
            spends[pid] = ("policy", name, faith, {"culture": culture, "combat_knowledge": knowledge}, "单项一次，含互斥分支，禁止累加成单局必需")
    for key, data, kind in [("tech", techs, "tech"), ("action", actions, "action")]:
        for i, x in data.items():
            cost = x.get("cost", {})
            if cost.get("faith", 0):
                note = "逐项科技门槛，其他前置另验" if key == "tech" else f'{x["cost_scaling"]} 初次毛支出，CD={x["cooldown_days"]}日，增长率={x.get("growth_rate")}; {x.get("max_uses")}次上限(0=不限)'
                spends[i] = (kind, x["name"], cost["faith"], {r: v for r, v in cost.items() if r != "faith"}, note)
    techCost = sum(x[2] for x in spends.values() if x[0] == "tech")
    assert sum(x[0] == "tech" for x in spends.values()) == 5
    assert {i for i in spends if spends[i][0] == "action"} == {"ACT_DIP_COLOR_REV", "ACT_REL_BOXING_WAVE", "ACT_REL_GREAT_COUNCIL"}
    # 事件防守基数 TD-09 未定：列符号项，与下面的无量纲占位扫描隔离。
    spends["DEF_COLOR_REV"] = ("event", "颜色革命信仰抵消", None, {}, "狂教徒/信仰者等量 D；TD-09 未定，不等于攻击方固定1点。其他政体可改耗文化/声望/黄金或减灾。")
    spends["SOC_HARDSHIP_EVENT"] = ("event", "苦难训练示威抵消", 1, {}, "每1点抵消1%触发概率；是否实际扣库未定，按消费解释列上界，不设固定频次")
    spends["MONK_SOLDIER"] = ("upkeep", "僧侣兵/人/游戏日", original, {"food": soldierFood, "gold": soldierGold}, "云端原值；兵种 JSON 尚无实装行")

    tables = {}
    curves, setups, sinks, scaleRows, matrix, events, budgets, stress = ([] for _ in range(8))
    for i, rate in rates.items():
        building = b[routeB[i]]
        lost = Counter()
        for prev, count in building.get("cost_buildings", {}).items():
            for r, v in b[prev]["sec_out"].items():
                lost[r] += count * v
        setups.append(row(route=i, facility=building["id"], infrastructure_first_cost=building["first_cost"],
                          converted_buildings=building.get("cost_buildings", {}), foregone_output_per_s=dict(lost),
                          building_residents=building["resident_cost"], power_W=building["power"],
                          training_days=p[i]["train_game_days"] if i in p else 0, training_cost=training.get(i, {})))
        # 标准化：每城一个生产单位，第0小时已建/已毕业。训练院的站岗人员按全设施列出，
        # 不按每毕业1人重复摊销；与继续保留旧楼、原居民分别比，可辨别毛成本和增量成本。
        prevLabor = sum(b[k]["resident_cost"] * n for k, n in building.get("cost_buildings", {}).items())
        residentFood = upkeep["resident"]["food"]
        for cities in CITIES:
            for h in HOURS:
                sec, days = h*3600*cities, h*3600*cities/day
                flow = building["sec_in"]
                pers = upkeep.get(i, {})
                inputCost = {r: round(pers.get(r, 0)*days + flow.get(r, 0)*sec, 8) for r in ("food", "gold", "culture")}
                curves.append(row(route=i, cities=cities, hours=h, faith_net_before_discretionary=round(rate*sec, 9),
                                  recurring_gold=inputCost["gold"], recurring_culture=inputCost["culture"],
                                  culture_coproduct=building["sec_out"].get("culture", 0)*sec,
                                  profession_food=inputCost["food"], profession_food_above_resident=inputCost["food"]-(residentFood*days if i in p else 0),
                                  facility_resident_food=building["resident_cost"]*residentFood*days,
                                  incremental_facility_food_vs_old=(building["resident_cost"]-prevLabor)*residentFood*days,
                                  foregone_science=lost["science"]*sec, foregone_culture=lost["culture"]*sec,
                                  reserved_W=building["power"]*cities))
    for i, (kind, name, amount, other, note) in spends.items():
        sinks.append(row(evidence=DOC, sink=i, kind=kind, name=name, faith=amount, other=other, detail=note))
        for s in (1, 10, 100):
            scaleRows.append(row(scale=s, side="sink", item=i, quantity=amount*s if amount is not None else None, unit="点/人/日" if kind=="upkeep" else "点/项", formula="s·D" if amount is None else "", nonfaith_unchanged=other))
        for route, rate in rates.items():
            budgets.append(row(sink=i, route=route, faith=amount, hours_one_city=amount/(3600*rate) if amount is not None else None,
                               hours_six_cities=amount/(6*3600*rate) if amount is not None else None,
                               caveat="仅储备当项点数；不等于已满足政体/科技/非信仰费用；日耗条目为单日账"))
    for s in (1, 10, 100):
        for i, rate in rates.items():
            scaleRows.append(row(scale=s, side="source", item=i, quantity=rate*s*3600, unit="点/单位/真实小时", formula="", nonfaith_unchanged={}))
        # 所有明示的行动固定奖励也要随量纲走；相对加成则不缩放。
        for i, x in actions.items():
            for e in x.get("guaranteed", []) + x.get("branches", []):
                for v in re.findall(r"信仰\+(\d+)(?![\d%])", e["desc"]):
                    scaleRows.append(row(scale=s, side="action_reward", item=i, quantity=int(v)*s, unit="点/次", formula="", nonfaith_unchanged={k:n for k,n in x["cost"].items() if k!="faith"}))
        for D in (1, 10, 100):
            events.append(row(scale=s, hypothetical_defense_base=D, cost_display=s*D, temple_hours=D/(rates["temple"]*3600),
                              formula="假设强度D，不是TD-09定值；按基础等量抵消，不叠加减耗"))
    costs = [original, .002, .005, .01, .02, .05]
    theocracy = float(re.search(r"僧侣信仰产出\+(\d+)%", policies["GOV_THEOCRACY"][2])[1])/100
    imperial = float(re.search(r"日常维持消耗-(\d+)%", policies["GOV_DIVINE_EMPEROR"][2])[1])/100
    for rateCase, monkAdd, soldierDiscount in [("base", 0, 0), ("theocracy_divine_hypothesis", theocracy, imperial)]:
        for i, counts in [("monk", [10, 50, 200]), ("dbc_media", [1, 3])]:
            if i == "dbc_media" and rateCase != "base":
                continue
            supply = num(rates[i])*day*(1+num(monkAdd))
            for count in counts:
                for c in costs:
                    cEff = num(c)*(1-num(soldierDiscount))
                    cap = int(supply*count//cEff)
                    # 已有n名供养僧侣 vs 总共n名僧侣可转兵：后者每转一人还会失去其日产。
                    converted = int(supply*count//(supply+cEff)) if i == "monk" else None
                    for s in (1, 10, 100):
                        assert cap == int((supply*count*s)//(cEff*s))
                        matrix.append(row(case=rateCase, route=i, units=count, scale=s, base_daily=c,
                                          daily_display=float(cEff*s), daily_supply_display=float(supply*count*s),
                                          supported_separate_recruits=cap, supported_from_same_monk_pool=converted,
                                          idle_faith_daily_display=float((supply*count-cap*cEff)*s),
                                          eligibility="本路线有皇权后可转兵" if i=="monk" else "等价供给；门阀与皇权互斥，非本政体可招兵"))
    # 一个可复核的实际扣费账：路线从零储备首购T2后，再存T3。不混入互斥政策。
    techItems = [i for i in techs if i in spends and spends[i][0] == "tech"]
    cohorts = []
    for x in curves:
        balance = x["faith_net_before_discretionary"]
        bought = []
        for i in techItems:
            if spends[i][2] > balance:
                break
            balance -= spends[i][2]
            bought.append(i)
        cohorts.append(row(route=x["route"], cities=x["cities"], hours=x["hours"], earned=x["faith_net_before_discretionary"], spent=x["faith_net_before_discretionary"]-balance, balance=balance, affordable_ordered_tech=bought))
    stress += [row(case="zero_gold_dbc", active=0, faith_h=0, note="本地零金、无补给，生产维持停播，不因耗金坍塌"),
               row(case="zero_gold_profession", active=0, faith_h=0, note="僧侣、学者均需黄金；下次日结零金即死亡，不回退居民"),
               row(case="zero_power_dbc", active=0, faith_h=0, note="电力为运作轨道，欠电不产信仰；不等同于生产缺金"),
               row(case="130_city_dbc", active=130, faith_h=130*rates["dbc_media"]*3600, note="每城1座、已解锁，原料各城自付，不以邻城库存抵缺")]
    # 另一种起点：每城一座通用寺庙；生产专业线需先用信仰解锁政体，再训练。
    # 非信仰费用、时间/建筑/科技门槛在此反事实中已备齐；政策一次势力付费，绝不逐城扣。
    gates={"temple":[], "monk":["GOV_MONARCHY","GOV_THEOCRACY"],
           "marx_scholar":["GOV_CIVIC","GOV_SOCIALISM","GOV_COMMUNIST_MANIFESTO"],
           "dbc_media":["GOV_OLIGARCHY","GOV_NOBLE"]}
    profiles=[]
    for i,rate in rates.items():
        fee=sum(policies[k][1][1] for k in gates[i])
        building=b[routeB[i]]
        for cities in CITIES:
            templeRate=rates["temple"]*cities
            unlockSec=fee/templeRate
            trainSec=p[i]["train_game_days"]*day if i in p else 0
            for h in HOURS:
                sec=h*3600
                productiveSec=max(0,sec-unlockSec-trainSec) if i!="temple" else 0
                baseFaith=sec*templeRate
                extraFaith=productiveSec*cities*rate*(1+theocracy if i=="monk" else 1)
                paid=fee if sec>=unlockSec else 0
                progress=min(1,max(0,sec-unlockSec)/trainSec) if trainSec else 0
                # 培训费均匀按完成进度支出，仅职业毕业后开始扣本职业日耗；原居民基础粮单列。
                profiles.append(row(route=i,cities=cities,hours=h,shared_policy_gate=gates[i],unlock_h=unlockSec/3600,
                                    first_specialist_or_building_h=(unlockSec+trainSec)/3600 if i!="temple" else None,
                                    temple_faith=round(baseFaith,8),specialized_faith=round(extraFaith,8),shared_faith_gate_paid=paid,
                                    net_faith=round(baseFaith+extraFaith-paid,8),
                                    specialist_training_paid={r:round(n*cities*progress,7) for r,n in training.get(i,{}).items()},
                                    specialized_running_gold=round(productiveSec*cities*(building["sec_in"].get("gold",0)+upkeep.get(i,{}).get("gold",0)/day),7),
                                    note="寺庙持续在岗；各城再添一专线。门阀取士阀无额外增益；僧侣含神权+20%。不计研究与建造等待；培训期居民仍消耗基础食物。"))
    tables.update(route_curves=curves, setup_cost=setups, sink_catalog=sinks, sink_hours=budgets, scale_ledger=scaleRows, defense_sweep=events, soldier_grid=matrix, tech_reserve_net=cohorts, route_policy_budget=profiles, stress=stress)
    options = []
    for s in (1, 10, 100):
        opts = [r for r in matrix if r["case"]=="base" and r["scale"]==s and r["route"]=="monk" and r["units"]==50]
        options.append(row(option_id=f"UNIT_X{s}", label=f"{s}倍量纲", params={"scale":s}, key_outcomes={"unchanged_balance_caps_50_monks":{str(x["base_daily"]):x["supported_separate_recruits"] for x in opts}, "five_techs_display":techCost*s,"original_upkeep_display":original*s,"normalized_0.01_display":.01*s}))
    assert len(curves) == 4*len(CITIES)*len(HOURS) and all(0 <= r["balance"] <= r["earned"] for r in cohorts)
    assert all(0 <= r["idle_faith_daily_display"] < r["daily_display"]+1e-12 for r in matrix)
    split = max(abs(num(rate)*(3600*300)-sum([num(rate)*(3600*300//100)]*100)) for rate in rates.values())
    assert split == 0
    ratio = float(num(original)/(num(rates["monk"])*day))
    cap50 = {str(c): next(r["supported_separate_recruits"] for r in matrix if r["case"]=="base" and r["scale"]==1 and r["route"]=="monk" and r["units"]==50 and r["base_daily"]==c) for c in costs}
    flags = [row(severity="P0", metric="monks_per_soldier_current", observed=ratio, target_range=None, note="原量纲高于所有候选日耗；全端同比放大不能修复。"),
             row(severity="P1", metric="color_revolution_defense_basis", observed=None, target_range=None, note="TD-09缺事件防守基准；禁止把攻击方1点抄作防御费。"),
             row(severity="P1", metric="dbc_process_gold_per_h", observed=b["dbc_media"]["sec_in"]["gold"]*3600,target_range=None,note="外加50居民与2W；政体与天赋皇权互斥。")]
    assumptions = ["建筑真实秒、职业effect_value真实秒；1游戏日=2秒。点数为势力战略域，库存耗费逐城独立。满产假定本地供货、居民与电力充分；不开事件和科技被动。", "常态四曲线每城1单位；上岗时钟从已解锁、建成/毕业起算；不模拟扩张爬坡。培训费、转化建筑损失、专职相对原居民口粮、设施全员食物分账；原设施本已存在时其岗位口粮不是新增。其他替代用途无统一价格。", "基础扫描不叠政策；另列神权+皇权（若20%全军减耗适用于信仰）单路线敏感性。等效供养不代表政体允许招募；不含非信仰供兵瓶颈、交通或其他同步支出。","五科技按输入顺序只验信仰筹资；不在跨路线总账扣互斥政策。TD-09防守D为未知；事件不是定期支出。行动用首次毛扣费；例如大公会议的信仰回赠另列，不能先用于准入。","三套单位定义只改显示；库存、奖励、门槛、初值、量化步长、扣费后取整规则须同缩放，不能先缩放再按新整数重取整。百分比与其他币种不缩放。随机行动和以战铸魂不是常驻第五产线。"]
    snapshots = {"sha256":hashes,"buildings_count":len(b),"professions_count":len(p),"resources_count":len(d["res"]["resources"]),"techs_count":len(techs),"units_count":len(d["units"]["units"]),"actions_count":len(actions),"policies_count":len(policies)}
    assumptions.append("route_policy_budget为额外时序账：每城已有一个持续生产的通用寺庙，势力第0小时信仰为零；基础/前置政策文化等其他资源与时代可用。神权先用寺庙微产付一次15信仰，再在各城培训1僧；社会主义/士阀无信仰门槛；建筑/前置设施另已备齐。此表不与孤立四线重复相加。")
    generated=datetime.fromtimestamp(int(os.environ["SOURCE_DATE_EPOCH"]),timezone.utc) if "SOURCE_DATE_EPOCH" in os.environ else datetime.now(timezone.utc)
    metrics=dict(task_id="TASK-02", generated_at=generated.isoformat(), seed=seed, sample_size=0, method="确定性全枚举；0次随机抽样", source_snapshots=snapshots, assumptions=assumptions, red_flags=flags, sweeps=[dict(param_name="soldier_daily_x_unit_scale", values={"daily":costs,"scale":[1,10,100]},results=matrix),dict(param_name="horizon_x_cities",values={"hours":HOURS,"cities":CITIES},results=curves)], candidate_options=options, self_checks=row(evidence=TEST, t02_max_absolute=float(split), exact_floor_scale_invariance=True, source_counts=True))
    nPol = sum(v[0]=="policy" for v in spends.values())
    summary = f"""# TASK-02｜信仰的显示单位不是供养能力

{MODEL} 基础云端日耗需 **{ratio:g} 名在岗僧侣**才养一兵；一座 DBC 只产 {rates['dbc_media']*day:g} 点/日。若已另备兵源，50 名僧侣在日耗 `1 / .002 / .005 / .01 / .02 / .05` 下依次可养 **{' / '.join(str(v) for v in cap50.values())}** 兵。三个中间候选 `.005 / .01 / .02` 对应 50 僧养 12/6/3 兵；若直接由同一批 50 僧转兵，则是 10/5/2 兵。此处未计其他库存瓶颈或政策折扣。

| 每城一单位、已投产 | 50h点 | 100h点 | 300h点 | 每真实小时的本地成本与替代收益 |
|---|---:|---:|---:|---|
"""
    notes = ["5居民；联产288文化，替换祠堂少72文化/h","360金、54文化、3,600食（比保留居民多1,800食）；不含神庙编制","1,440金、144文化、7,200食（比居民多5,400食）；不含研究院校编制","3,600金、50居民、2W；替换研究院少7,200科学/h"]
    for (i, rate), note in zip(rates.items(), notes):
        summary += f"| {MODEL} {i} | {rate*3600*50:g} | {rate*3600*100:g} | {rate*3600*300:g} | {note} |\n"
    summary += f"""
{MODEL} 同构多城为单城的城数倍；如 6 城各一 DBC，100h 毛得 {rates['dbc_media']*3600*100*6:,.0f} 点，但每座必须本地供金供电。`route_curves` 含 10/50/100/200/300h、1/3/6/15/25/130 城与毕业后日常成本；`setup_cost` 分列一次投入和建筑替代损失。神权政策单独使僧侣 +20%；基础线保持同口径。生产缺金停播；僧侣/马克思学者断金则日结死亡。DBC 与僧侣兵资格属互斥政体，只可作供给量级比较。

{MODEL} `route_policy_budget` 另从零信仰、每城已有一寺起算。1 城自筹神权门票需 {policies['GOV_THEOCRACY'][1][1]/(3600*rates['temple']):.2f}h；6 城仅 {policies['GOV_THEOCRACY'][1][1]/(6*3600*rates['temple']):.2f}h，势力只扣一次；之后另等160游戏日首僧毕业。表内已扣门票并分列寺庙与专线收入。科技、文化、建筑达标时间未包含。

{DOC} 从109条政策抽得 {nPol} 条正信仰扣费；5项科技依次需 {', '.join(str(spends[i][2]) for i in techItems)} 点，共 **{techCost:,}**。颜色革命进攻首用1信仰、6,000金、3声望，CD 300日、费用按次数递增；防守等量基数 D 未定。拳击思潮40、大公会议500（回赠35）亦是出口，不能漏记。`sink_catalog/sink_hours` 给逐项毛费及四路储备耗时；`tech_reserve_net` 给依次拨付科技后的实际余额，其他前置与预算另验。

| 单位方案 | 寺庙点/h | 5科技合计 | 原日耗/人 | 若另选基础日耗 .01 |
|---|---:|---:|---:|---:|
"""
    for s in (1,10,100):
        summary += f"| {MODEL} ×{s} | {rates['temple']*3600*s:g} | {techCost*s:,} | {original*s:g} | {.01*s:g} |\n"
    summary += f"\n{TEST} 已核对量纲前后整数兵力守恒、整段与100段精确积分差0。`scale_ledger` 给出每项收支同缩放；保留原先量化粒度，否则微产会被舍入吞掉。`metrics.json` 内有 SHA、假设、扫描行与红灯。复现：任意目录 `bash /绝对路径/TASK-02/reproduce.sh`，仅 Python 3 标准库，种子为审计字段，无随机抽样。\n"
    export(tables, metrics, summary)
    print("TASK-02 PASS", {k:len(v) for k,v in tables.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, required=True)
    main(parser.parse_args().seed)
