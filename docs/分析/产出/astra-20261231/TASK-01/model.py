"""TASK-01：现行建筑、职业、单城资源与实验预设。只依赖 Python 标准库。"""
import ast
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
DOC = ROOT / "docs"
MODEL = "[模型推演]"
TEST = "[实测脚本]"
DOC_E = "[文档记载]"
BONUSES = (1.0, 1.6, 2.4)
CITIES = (1, 3, 6, 15, 25)
TYPES = ("T0开荒", "T1-T2保护期末", "T1-T2保护期末", "T3工业城",
         "T4-T5高精科研城", "T4-T5高精科研城", "T6奇观城")
TIERS = ("STACKABLE", "MID_INDUSTRIAL", "STRATEGIC", "SOFT_CAP_STRATEGIC", "WONDER_SOFT_CAP")
SOURCES = {
    "build": "设定/建筑/输入/buildings.json", "resource": "设定/资源/输入/resources.json",
    "profession": "设定/职业/输入/professions.json", "tech": "科技/输入/tech_tree.json",
    "world": "设定/世界/输入/world_map.json", "trade": "设定/贸易/输入/trade_market.json",
    "land": "设定/领地/输入/territory_hierarchy.json", "unit": "设定/兵种/输入/units.json",
    "action": "一次性行动/输入/one_time_actions.json", "policy": "政策/政策模块策划设计文档_v2.0.md",
    "economy_check": "设定/建筑/工具/check_economy_balance.py", "tech_check": "科技/工具/check_tech_tree.py",
    "profession_check": "设定/职业/工具/check_profession_system.py",
    "handoff": "分析/数据统计与数值模拟任务交接文档_v1.0.md",
    "build_design": "设定/建筑/建筑体系设计文档_v1.0.md", "research_design": "科技/科技模块策划设计文档_v1.0.md",
    "job_design": "设定/职业/人口与职业体系策划设计文档_v1.0.md", "res_design": "设定/资源/资源体系设计文档_v1.0.md",
}


def keymap(rows):
    return {x["id"]: x for x in rows}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


class Facts:
    def __init__(self):
        self.snaps = {}
        raw = {}
        for key, rel in SOURCES.items():
            path = DOC / rel
            text = path.read_text(encoding="utf-8")
            raw[key] = json.loads(text) if rel.endswith(".json") else text
            self.snaps[str(path.relative_to(ROOT))] = sha(path)
        self.b = keymap(raw["build"]["buildings"])
        self.r = keymap(raw["resource"]["resources"])
        self.p = keymap(raw["profession"]["professions"])
        self.tech = raw["tech"]["techs"]
        self.eras = raw["tech"]["eras"]
        self.caps = raw["build"]["growth_tier_caps"]
        self.presets = raw["build"]["stage_presets"]
        self.day = raw["build"]["time_benchmark"]["real_seconds_per_game_day"]
        self.up = {p: Counter() for p in self.p}
        for row in raw["profession"]["upkeeps"]:
            self.up[row["profession_id"]][row["resource_id"]] = row["daily_amount"] / self.day
        self.sell = {x["id"]: x["base_price"] for x in raw["trade"]["trade_goods"]} | {"gold": 1.0}
        self.radar = keymap(raw["world"]["world_map_params"])["intel_radar_scout_power"]["value"]
        self.unlocked = {bid: int(t["era"][1:]) for t in self.tech for bid in t.get("unlock_buildings", [])}
        self.aura = [float(re.search(pattern, self.b[b]["special"])[1]) / 100 for b, pattern in (
            ("supercomputer_center", r"本领地科研效率\+([\d.]+)%"), ("particle_collider", r"全势力\+([\d.]+)%"))]
        # 读取校验器的声明数据，不运行导表、不复制/手抄 19 条链的配方或阈值。
        tree = ast.parse(raw["economy_check"])
        self.chains = next(ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n, ast.Assign)
                           and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "chains")
        # 全局政策及府政策的 ID 列位置不同；只统计详细表，不计算互斥政策的总加成。
        policies = set(re.findall(r"^\| (?:\*\*[^|]+\*\* \| )?`([A-Z][A-Z0-9_]+)` \| [^|\n]+ \| [1-6] \|",
                                  raw["policy"], re.M))
        self.counts = dict(buildings_count=len(self.b), resources_count=len(self.r), professions_count=len(self.p),
                           techs_count=len(self.tech), chains_count=len(self.chains), territories_count=len(raw["land"]["territories"]),
                           units_count=len(raw["unit"]["units"]), actions_count=len(raw["action"]["actions"]),
                           policies_count=len(policies), trade_goods_count=len(self.sell)-1)
        assert list(self.counts.values()) == [125, 44, 15, 121, 19, 130, 14, 100, 109, 33], self.counts
        assert self.day == raw["profession"]["time_benchmark"]["game_day_real_seconds"] == 2
        assert set(self.caps) == set(TIERS)
        # 影子单位为「参考产线秒」：每资源各找一座最快单厂的默认毛产能。
        # 非市场同价化，不是物理兑换率；附市场估值/同种物资对照。
        self.reference = {r: max(b["sec_out"].get(r, 0) for b in self.b.values()) for r in self.r}

    def growth(self, b, r, cap):
        return 1 + (b["growth"].get(r, 1) - 1) * (cap - 1) / (self.caps[b["tier"]] - 1)


def rates(f, count, switch, extras, bonus, cities=1):
    """单城快照。只有明确是全势力光环的对撞机数量乘城数；硬编制不占用两次。"""
    out, inputs, upkeep, direct, jobs = (Counter() for _ in range(5))
    pop = required = 0
    for bid, n in sorted(count.items()):
        b = f.b[bid]
        flow = b["switch_mode"] if bid in switch else b
        pop += max(-b["pop"], 0) * n
        required += max(0, b["resident_cost"]) * n
        for p, q in b.get("cost_professions", {}).items():
            jobs[p] += n*q
        for r, v in flow["sec_out"].items():
            out[r] += n*v
        for r, v in flow["sec_in"].items():
            inputs[r] += n*v
        out["power"] += max(0, -b["power"])*n
        inputs["power"] += max(0, b["power"])*n
    jobs.update(extras)
    jobs["resident"] = pop - sum(jobs.values())
    for p, n in jobs.items():
        for r, v in f.up[p].items():
            upkeep[r] += n*v
        if f.p[p]["effect_mode"] == "DIRECT_OUTPUT":
            direct[f.p[p]["effect_resource_id"]] += n*f.p[p]["effect_value"]
    sci_aura = f.aura[0]*count["supercomputer_center"] + f.aura[1]*count["particle_collider"]*cities
    out["scout_power"] = count["radar"]*f.radar
    gross = Counter({r: (out[r]+direct[r]) * (1 if r == "scout_power" else bonus + (sci_aura if r == "science" else 0))
                     for r in f.r})
    net = Counter({r: gross[r]-inputs[r]-upkeep[r] for r in f.r})
    return dict(out=out, direct=direct, gross=gross, inputs=inputs, upkeep=upkeep, net=net,
                jobs=jobs, population=pop, idle=jobs["resident"]-required, sci_aura=sci_aura)


# 不造新资源；财政仅靠当前表里的茶园，供给不足时补本地生产者，电力按常态。
SUPPORT = {"food":"fishery", "wood":"sawmill", "gold":"tea_garden", "stone":"quarry",
           "coal":"coal_pit", "ore":"shaft_mine", "hemp":"hemp_field", "herb":"herb_garden",
           "cotton":"cotton_field", "iron":"basic_smelter", "ceramic":"kiln", "jade":"jade_shop",
           "spice":"spice_hall", "medicine":"apothecary", "salt":"salt_pan", "cement":"cement_plant",
           "copper":"copper_plant", "glass":"glass_kiln", "luxury":"assembly_factory", "oil":"oil_well",
           "steel":"large_steel_plant", "plastic":"plastic_plant", "rubber":"rubber_plant",
           "fertilizer":"fertilizer_plant", "antibiotic":"pharma_plant", "precision_inst":"precision_plant",
           "chemical":"chemical_plant", "electronics":"electronics_plant", "uranium":"uranium_enrichment",
           "power":"solar_power", "culture":"library", "gunpowder":"gunpowder_mill"}


def layout(f, era, style, research_ready=False, compact=False):
    # T1/T2、T4/T5 为同类模板不同时点；剔除科技锁晚于快照的设施。
    if era == 0:
        count = Counter(dict(wooden_house=9, pond=12, library=1, primary_school=1, lumber_camp=1,
                             quarry=1, ancestral_hall=1, hut=3))
        switch = set()
    else:
        source = f.presets[0 if era <= 2 else 1 if era == 3 else 2]
        count = Counter({b:n for b,n in source["buildings"].items() if f.unlocked.get(b, 0) <= era})
        switch = set(source["switches"]) & count.keys()
    extras = Counter()
    if era >= 1:
        count["temple"] = 1 if era < 3 else 3
    if era == 2:
        count["university"] = (1, 2, 3)[style]
    if era == 3:
        count["research_inst"] = (1, 2, 3)[style]
        count["temple"] = 3
    if era >= 3:
        count["nanhua_normal_inst"] = 1
        extras.update(teacher=2, scientist=2+2*style)
    if era >= 4:
        # T4/T5 超算与 T6 奇观的不同配建强度是独立的候选变量，不从科技锚点反填产速。
        count["supercomputer_center"] = ((1, 1, 2) if era == 4 else (3, 4, 5) if era == 5 else (0, 1, 2))[style]
        count["particle_collider"] = int(era == 6)
        if era == 4:
            count["research_inst"] += 1
        if era == 6 and style == 1:
            count["research_inst"] = 1
    count = Counter({b:n for b,n in count.items() if n})
    if compact:
        # 单独试验旧油井/核电/住宅存量是否为扩产障碍。不改任何配方。
        # 下调的是库存目标值，不是新硬上限；随后仍按本地资源补建实际缺口。
        assert era==5
        switch.discard("modern_boat")
        for b,n in {"residential_zone":28,"oil_well":18,"plastic_plant":18,"rubber_plant":10,
                    "chemical_plant":10,"nuclear_power":10,"assembly_factory":15}.items():
            count[b]=min(n,count[b])
        population=sum(max(0,-f.b[b]["pop"])*n for b,n in count.items())
        count["high_rise"]+=max(0,math.ceil((10000-population)/-f.b["high_rise"]["pop"]))
    # 在统一的中性场景补齐收支；换到 1.0× 后允许显式断供。不同量纲的缺口独立补建。
    support = dict(SUPPORT)
    if era <= 1:
        support.update(food="pond", wood="lumber_camp", ore="open_mine", power="hydro_power")
    elif era == 2:
        support["power"] = "hydro_power"
    targets = {"gold": 2.8, "stone": 1.4, "cement": 0.6, "steel": 3.2} if era >= 4 else {}
    if research_ready:
        # 反事实配套：本时代缺的前置建筑各保留一座，可自产专项样本留下微量正结余。
        # 不由地方产线捏造声望，也不假设一次开通所有政策。准备成本另列，不能算作免付。
        support.update(alloy="alloy_plant", titanium="ti_slag_plant", missile="missile_workshop",
                       combat_knowledge="barracks", faith="temple", cotton_cloth="weaving_mill")
        for t in (t for t in f.tech if t["era"]==f"T{era}"):
            for b in t.get("prereq_buildings",[]):
                assert f.unlocked.get(b,0)<=era
                count[b]=max(1,count[b])
            for r in t["cost"]:
                if r in support:
                    targets[r]=max(targets.get(r,0),0.0001)
    housing = "wooden_house" if era <= 1 else "high_rise"
    for _ in range(120):
        data = rates(f, count, switch, extras, 1.6)
        deficits = False
        if data["idle"] < 0:
            count[housing] += math.ceil(-data["idle"]/-f.b[housing]["pop"])
            deficits = True
        for r, bid in sorted(support.items()):
            gap = targets.get(r, 0) - data["net"][r]
            if gap <= 1e-8:
                continue
            assert f.unlocked.get(bid, 0) <= era, (era,bid,r)
            unit = -f.b[bid]["power"] if r == "power" else f.b[bid]["sec_out"][r]
            count[bid] += math.ceil(gap/(unit*1.6))
            deficits = True
        if not deficits:
            break
    else:
        raise ValueError(f"T{era}: 配套不收敛")
    assert data["idle"] >= 0 and min(data["net"].values()) >= -1e-8, (era, data["idle"], min(data["net"].items(),key=lambda x:x[1]))
    assert all(not f.b[b]["max_per_territory"] or n <= f.b[b]["max_per_territory"] for b,n in count.items())
    return count, switch, extras


def bottleneck(cost, net):
    """零存量，独立资源并行积累；非正净产表示不可达，不能被其他物资抵消。"""
    missing = sorted(r for r,v in cost.items() if v > 0 and net.get(r,0) <= 1e-10)
    if missing:
        return None, "|".join(missing)
    times = {r:v/net[r]/3600 for r,v in cost.items() if v > 0}
    if not times:
        return 0.0, ""
    r = max(times, key=times.get)
    return times[r], r


def issues(data):
    return [r for r,v in sorted(data["net"].items()) if v < -1e-8] + (["STAFF"] if data["idle"] < 0 else [])
