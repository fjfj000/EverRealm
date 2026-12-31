"""单领地满编快照、流量和职业维持；所有可调配比都属于情景假设。"""
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
MODEL, DOC, TEST = "[模型推演]", "[文档记载]", "[实测脚本]"
PATHS = {
    "build": "docs/设定/建筑/输入/buildings.json",
    "prof": "docs/设定/职业/输入/professions.json",
    "res": "docs/设定/资源/输入/resources.json",
    "trade": "docs/设定/贸易/输入/trade_market.json",
    "policy": "docs/政策/政策模块策划设计文档_v2.0.md",
    "rules": "docs/设定/职业/人口与职业体系技术设计文档_v1.0.md",
}
# 前期偏生产，中期试配科研，后期工业科研。历史存量人员允许其母校已转化；
# 常态不叠加互斥政体的僧侣/马克思学者，另扫各自的独立分支。
WANTS = [
    dict(farmer=20, lumberjack=2, fisherman=5),
    dict(farmer=24, lumberjack=3, fisherman=6, teacher=2, monk=2),
    dict(agronomist=6, master_lumberjack=3, fisherman=14, teacher=6, scientist=4, civ_engineer=12, marx_scholar=3),
]


def row(**kw):
    return {"evidence":MODEL, **kw}


def vector(v):
    return {k:round(n, 10) for k,n in sorted(v.items()) if abs(n)>1e-10}


def add(dst, src, mult=1):
    for k,n in src.items():
        dst[k] += n*mult
    return dst


def diff(a,b):
    return add(Counter(a),b,-1)


class Model:
    def __init__(self):
        data, self.hashes = {}, {}
        for key,path in PATHS.items():
            raw = (ROOT/path).read_bytes()
            self.hashes[path] = hashlib.sha256(raw).hexdigest()
            print(self.hashes[path], path)
            data[key] = json.loads(raw) if path.endswith(".json") else raw.decode()
        self.b = {x["id"]:x for x in data["build"]["buildings"]}
        self.p = {x["id"]:x for x in data["prof"]["professions"]}
        self.res = {x["id"]:x for x in data["res"]["resources"]}
        self.stages = data["build"]["stage_presets"]
        self.day = data["build"]["time_benchmark"]["real_seconds_per_game_day"]
        assert self.day == data["prof"]["time_benchmark"]["game_day_real_seconds"] == 2
        self.prices = {x["id"]:x["base_price"] for x in data["trade"]["trade_goods"]}
        self.spread = next(x["value"] for x in data["trade"]["trade_params"] if x["id"]=="trade_base_buy_to_sell_ratio")
        self.prices["gold"] = 1
        self.industrial = set(re.findall(r"`([a-z_]+)`",next(l for l in data["policy"].splitlines() if l.startswith("| **工业建筑**"))))
        assert "steel_plant" in self.industrial
        self.industrial |= {i for i,b in self.b.items() if b["cat"] in ("工业","能源")}
        self.up = {i:Counter() for i in self.p}
        self.train = {i:Counter() for i in self.p}
        for key, target, field in [("upkeeps",self.up,"daily_amount"),("training_costs",self.train,"total_amount")]:
            for x in data["prof"][key]:
                target[x["profession_id"]][x["resource_id"]] += x[field]
        self.bind = data["prof"]["slot_bindings"]
        self.bindings = {(x["profession_id"],x["building_id"]):x for x in self.bind if x["binding_kind"]=="SLOT_REPLACE"}
        self.maintained = sorted({r for v in self.up.values() for r in v})
        self.snap = dict(sha256=self.hashes, buildings_count=len(self.b), resources_count=len(self.res), professions_count=len(self.p),
                         trade_goods_count=len(self.prices)-1, upkeep_rows=sum(map(len,self.up.values())), training_rows=sum(map(len,self.train.values())),
                         slot_bindings_count=len(self.bind), distinct_upkeep_resources=self.maintained)
        assert (len(self.res), len(self.p), self.snap["upkeep_rows"], self.snap["training_rows"],len(self.bind))==(44,15,39,31,27)

    def effectiveCost(self, pid, gamma):
        # 不改居民基本口粮；只缩放高于基础口粮的食物和职业特色消耗。
        return add(Counter(self.up["resident"]), diff(self.up[pid],self.up["resident"]), gamma)

    def pre(self, stage):
        out, used, industrial, required = (Counter() for _ in range(4))
        capacity = 0
        for i,count in stage["buildings"].items():
            b = self.b[i]
            f = b["switch_mode"] if i in stage["switches"] else b
            add(out, f["sec_out"], count)
            add(used, f["sec_in"], count)
            if b["power"]<0:
                out["power"] -= b["power"]*count
            else:
                used["power"] += b["power"]*count
            if i in self.industrial:
                add(industrial, f["sec_out"], count)
                industrial["power"] += max(0,-b["power"])*count
            required["resident"] += max(0, b["resident_cost"])*count
            add(required,b.get("cost_professions",{}),count)
            capacity += max(0,-b["pop"])*count
        return out, used, industrial, required, capacity

    def allocate(self, stage, people):
        # 一栋一个可提效岗位，不是建筑pop个岗位。高阶优先，组内以常态可售价值择高产岗位；
        # 渔民已派现代/小渔船时可兼水手，派到无水手编制的渔场则不能占另一条船。
        free = Counter(stage["buildings"])
        extra, covered, compatible = Counter(), [], 0
        for p in sorted(self.p.values(), key=lambda p:-p["effect_value"]):
            pid = p["id"]
            n = people[pid]
            if p["effect_mode"]!="SLOT_REPLACE" or not n:
                continue
            wishes = []
            for (who,i),binding in self.bindings.items():
                if who!=pid or not free[i]:
                    continue
                b = self.b[i]
                f = b["switch_mode"] if i in stage["switches"] else b
                worth = sum(self.prices[r]*v for r,v in f["sec_out"].items())
                wishes.append((-worth,i,binding,f))
            for _,i,binding,f in sorted(wishes):
                take = min(free[i],n)
                if not take:
                    break
                free[i] -= take
                n -= take
                add(extra,f["sec_out"],take*(binding["efficiency_mult"]-1))
                covered.append(dict(profession=pid, building=i, count=take))
                if pid=="fisherman" and self.b[i].get("cost_professions",{}).get("sailor"):
                    compatible += take
        return extra, covered, compatible

    def population(self, stageIdx, density):
        stage = self.stages[stageIdx]
        *_, required, cap = self.pre(stage)
        n = Counter({k:v for k,v in required.items() if k!="resident"})
        for i,base in WANTS[stageIdx].items():
            n[i] += int(math.floor(base*density+0.5))
        _, _, compat = self.allocate(stage,n)
        n["sailor"] -= compat
        n["resident"] = cap-sum(n.values())
        assert n["sailor"] >= 0 and n["resident"] >= required["resident"] and sum(n.values())==cap
        return n

    def flows(self,stage,people,gamma=1):
        out, used, industry, req, cap = self.pre(stage)
        extra, cover, compat = self.allocate(stage,people)
        eng = self.p["civ_engineer"]
        aura = min(eng["effect_cap"],eng["effect_value"]*people["civ_engineer"])
        add(extra,industry,aura)
        daily = Counter()
        for i,n in people.items():
            p = self.p[i]
            if p["effect_mode"]=="DIRECT_OUTPUT":
                extra[p["effect_resource_id"]] += p["effect_value"]*n
            add(daily,self.effectiveCost(i,gamma),n)
        net = add(add(diff(out,used),extra),daily,-1/self.day)
        return out,used,extra,daily,net,cover,compat

    def settle(self,people,stock,gamma=1):
        # 足额支付整套才存活。无法存活的人不预扣粮，不向后写回resident。
        left, survivors, log = Counter(stock), Counter(), []
        for p in sorted(self.p.values(),key=lambda x:-x["settlement_rank"]):
            i = p["id"]
            cost = self.effectiveCost(i,gamma)
            n = people[i]
            survives = min([n]+[math.floor((left[r]+1e-10)/v) for r,v in cost.items() if v>0])
            assert 0<=survives<=n
            add(left,cost,-survives)
            survivors[i] = survives
            log.append(dict(profession=i,rank=p["settlement_rank"],before=n,alive=survives,dead=n-survives))
        assert min(left.values(),default=0)>=-1e-8
        return survivors,left,log
