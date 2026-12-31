"""四种玩家的声望账本；可重放事件带，候选方案共用随机数。Python 3.9+。"""
import argparse
import csv
import hashlib
import json
import math
import random
import re
import statistics
from pathlib import Path


OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[4]
M, D, V = "[模型推演]", "[文档记载]", "[实测脚本]"
PATHS = {
    "f": "docs/设定/势力/输入/faction_status.json", "a": "docs/一次性行动/输入/one_time_actions.json",
    "t": "docs/科技/输入/tech_tree.json", "map": "docs/设定/领地/输入/territory_hierarchy.json",
    "status": "docs/设定/领地/输入/territory_status.json", "p": "docs/政策/政策模块策划设计文档_v2.0.md",
    "battle": "docs/战斗/出征与战斗系统技术设计文档_v2.2.md",
    "fdoc": "docs/设定/势力/势力模块与势力状态策划设计文档_v1.0.md",
    "adoc": "docs/一次性行动/一次性行动模块策划设计文档_v1.0.md",
    "handoff": "docs/分析/数据统计与数值模拟任务交接文档_v1.0.md",
}
SCENES = ("种田行动", "常规征服", "高频劝降", "宗法外交")
T5, T6 = "TECH_GOV_HEGEMONY_DIP", "TECH_GOV_ETERNAL_REALM"
BANQUET, EXPO, BORDER = "ACT_DIP_STATE_BANQUET", "ACT_CIV_MUSEUM_EXPO", "ACT_DIP_BORDER_SHOW"
COLOR = "ACT_DIP_COLOR_REV"
NODES = (50, 100, 150, 200, 300)


def sources():
    raw, sha = {}, {}
    for key, path in PATHS.items():
        blob = (ROOT/path).read_bytes()
        sha[path] = hashlib.sha256(blob).hexdigest()
        print(sha[path], path)
        raw[key] = json.loads(blob) if path.endswith(".json") else blob.decode()
    return raw, sha


def field(pattern, text):
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f"源数据无法解析：{pattern}")
    return match[1]


def rules(raw):
    f, a, t = raw["f"], raw["a"], raw["t"]
    p = {x["id"]: int(x["value"]) for x in f["faction_params"] if x["value"].is_integer()}
    actions = {x["id"]: x for x in a["actions"]}
    tech = {x["id"]: x for x in t["techs"]}
    fees = {x["code"]: int(x["base_amount"]) for x in f["prestige_actions"]}
    pool = a["design_rules"]["status_reward_algorithms"]["annual_repeatable_prestige_soft_cap"]
    rewards = {x["id"]: sum(int(n) for item in x["guaranteed"]
                            for n in re.findall(r"声望\+(\d+)", item["desc"])) for x in actions.values() if x["max_uses"] == 1}
    repeat = {}
    for aid in (BANQUET, EXPO, BORDER):
        branches = actions[aid]["branches"]
        repeat[aid] = (branches[0]["prob"], int(field(r"声望\+(\d+)", branches[0]["desc"])))
    desc = next(x["desc"] for x in f["prestige_actions"] if x["code"] == "PROSPERITY_MILESTONE")
    agg = list(map(int, field(r"总指数[^（）]*档位（([\d/]+)共", desc).split("/")))
    terr = raw["map"]["territories"]
    pref = {r["id"]: set() for r in raw["map"]["prefectures"]}
    county = {r["id"]: set() for r in raw["map"]["counties"]}
    for r in terr:
        county[r["county_id"]].add(r["id"])
        pref[r["prefecture_id"]].add(r["id"])
    ids = sorted(next(v for v in pref.values() if len(v) == 25))
    ruleset = dict(p=p, actions=actions, tech=tech, fees=fees, annual=pool["year_game_days"], acap=pool["cap_per_game_year"],
                   dayHour=int(3600/raw["status"]["time_benchmark"]["real_seconds_per_game_day"]),
                   grades={x["code"]: x["prestige_reward"] for x in f["expedition_grades"]},
                   agg=agg, peakMax=int(next(x["value"] for x in raw["status"]["status_params"] if x["id"]=="prosperity_max_level")),
                   unique=rewards, repeat=repeat, cds={aid: actions[aid]["cooldown_days"] for aid in repeat},
                   ids=ids, county=county, pref=pref, riotChance=float(field(r"基础(\d+)%/50%判定",raw["p"]))/100,
                   econBp=int(field(r"声望里程碑获取\+(\d+)%",tech["TECH_INFO_ECON"]["effect"]))*100,
                   countyBp=round(float(field(r"声望获取各\+([\d.]+)%",tech[T5]["effect"]))*100),
                   eternalBp=int(field(r"声望获取\+(\d+)%",tech[T6]["effect"]))*100,
                   policyResearch=int(field(r"科技研究消耗\+(\d+)%",next(s for s in raw["p"].splitlines() if s.startswith("| `GOV_IMPERIAL_ORTHODOXY`")))),
                   decay=a["design_rules"]["count_growth_decay"]["idle_multiplier"])
    assert pool["exclude_unique_milestones"] and (len(rewards),sum(rewards.values())) == (8,28)
    assert [tech[k]["cost"]["prestige"] for k in (T5,T6)] == [25,60] and T5 in tech[T6]["prereq_techs"]
    assert "不挤占年度软池" in raw["battle"] and "溢出声望按配置折算为少量" in raw["adoc"]
    return ruleset


class Account:
    def __init__(self, cfg, scene, opt, audit):
        self.c, self.scene, self.opt, self.audit = cfg, scene, opt, audit
        self.bal = cfg["p"]["prestige_init_balance"]
        self.gain = self.spent = self.penalty = self.frac = self.denied = 0
        self.overflow = [0, 0]
        self.year = -1
        self.seen, self.core, self.recent, self.lastAction = set(), {cfg["ids"][0]}, {}, {}
        self.owned = {cfg["ids"][0]}
        self.claimed, self.counties, self.learned = set(), set(), set()
        self.log, self.nodes = [], []
        self.day = self.good = self.govPaid = self.peak = 0
        self.econ = False

    def move(self, day):
        assert day >= self.day
        self.day = day
        year = day//self.c["annual"]
        if self.year != year:
            self.year, self.bpool, self.apool = year, 0, 0

    def row(self, kind, key, raw=0, grant=0, spend=0, loss=0, overflow=0, reason="ok", target=""):
        if self.audit:
            self.log.append(dict(option=self.opt[0], scene=self.scene, ledger_index=len(self.log)+1,
                                 day=self.day, hour=round(self.day/self.c["dayHour"],6),
                                 year=self.year, event=kind, id=key, target=target, base_or_requested=raw, granted=grant,
                                 paid=spend, penalty=loss, overflow_base_points=overflow, reason=reason,
                                 annual_battle_used=self.bpool, annual_action_used=self.apool, gain_total=self.gain,
                                 spent_total=self.spent, penalty_total=self.penalty, balance=self.bal, fraction=self.frac/10000,
                                 cities=len(self.owned), evidence=M))

    def award(self, kind, key, base, full=None, overflow=0, reason="ok", target=""):
        # 年池先按基础点截断，之后乘局部增益；按万分位整数保留尾差，避免浮点进位漂移。
        bp = 10000 + (self.c["econBp"] if self.econ and kind in ("peak","aggregate","county","prefecture") else 0)
        bp += self.c["countyBp"]*len(self.counties) if T5 in self.learned else 0
        bp += self.c["eternalBp"] if T6 in self.learned else 0
        add, self.frac = divmod(self.frac + base*bp, 10000)
        self.gain += add
        self.bal += add
        self.row(kind,key,base if full is None else full,grant=add,overflow=overflow,reason=reason,target=target)

    def pay(self, kind, key, price, target=""):
        if self.bal < price:
            self.denied += 1
            self.row(kind,key,price,reason="余额不足，整笔拒绝",target=target)
            return False
        self.spent += price
        self.bal -= price
        self.row(kind,key,price,spend=price,target=target)
        return True

    def penalize(self, key, raw):
        loss = min(raw,self.bal)
        self.bal -= loss
        self.penalty += loss
        self.row("penalty",key,raw,loss=loss,reason="负面夹零")

    def once(self, kind, key, amount):
        token = kind + ":" + key
        if token not in self.claimed:
            self.claimed.add(token)
            self.award(kind,key,amount)

    def prosper(self, peak, satelliteCap=20):
        self.peak = peak
        # 宏观只读指数的场景代理：首城peak，其余各城保守取不高于20级；不回写任何本地状态。
        total = peak + (len(self.owned)-1)*min(peak,satelliteCap)
        step = self.c["p"]["prestige_prosperity_milestone_step"]
        reward = self.c["fees"]["PROSPERITY_MILESTONE"]
        for level in range(step,min(peak,self.c["peakMax"])+1,step):
            self.once("peak",str(level),reward)
        for level in self.c["agg"]:
            if level <= total:
                self.once("aggregate",str(level),reward)

    def acquire(self, target):
        if target in self.owned:
            return
        self.owned.add(target)
        for cid, members in self.c["county"].items():
            if target in members and members <= self.owned:
                self.counties.add(cid)
                self.once("county",cid,self.c["fees"]["PROMOTION_COUNTY"])
        for pid,members in self.c["pref"].items():
            if target in members and members <= self.owned:
                self.once("prefecture",pid,self.c["fees"]["PROMOTION_PREFECTURE"])
        self.prosper(self.peak)

    def fight(self, key, target, grade, isCore, resistance="regular"):
        c = self.c
        if key in self.seen:
            self.row("battle",key,reason="重复出征ID",target=target)
            return
        self.seen.add(key)
        raw = c["grades"][grade]
        if resistance != "regular":
            self.row("battle:"+grade,key,reason=resistance,target=target)
        elif self.day-self.recent.get(target,-10**10) < c["p"]["prestige_expedition_target_cooldown_days"]:
            self.row("battle:"+grade,key,raw,reason="同目标冷却",target=target)
        else:
            exempt = isCore and target not in self.core
            add = raw if exempt else min(raw,self.opt[2]-self.bpool)
            if not exempt:
                self.bpool += add
            overflow = raw-add
            self.overflow[0] += overflow
            if add:
                self.recent[target] = self.day
            self.award("battle:"+grade,key,add,raw,overflow,"新本体豁免" if exempt else "普通年池→战知/军官经验",target)
        if isCore and resistance != "bandit":
            self.core.add(target)
            self.acquire(target)

    def repeat(self, aid, branch):
        if self.day-self.lastAction.get(aid,-10**10) < self.c["cds"][aid]:
            self.row("action",aid,reason="行动冷却")
            return
        self.lastAction[aid] = self.day
        if branch == "negative":
            self.penalize(aid, int(field(r"损声望(\d+)",self.c["actions"][aid]["branches"][-1]["desc"])))
            return
        raw = self.c["repeat"][aid][1] if branch == "positive" else 0
        add = min(raw, self.opt[3]-self.apool)
        self.apool += add
        self.overflow[1] += raw-add
        self.award("repeat",aid,add,raw,raw-add,"可重复年池→金/文化" if raw else "未中奖")

    def tech(self,k):
        if k in self.learned:
            self.row("tech",k,reason="已研究，不重复扣")
            return
        # 其余科技、材料和设施条件在脚本日程中视作已满足，只让声望与T5依赖成为变量。
        if k == T6 and T5 not in self.learned:
            self.row("tech",k,self.c["tech"][k]["cost"]["prestige"],reason="缺T5前置")
            return
        base = self.c["tech"][k]["cost"]["prestige"]
        pct = self.c["policyResearch"] if self.scene == "宗法外交" else 0
        price = (base*(100+pct)+50)//100
        if self.pay("tech",k,price):
            self.learned.add(k)

    def node(self,h):
        assert self.bal == self.c["p"]["prestige_init_balance"]+self.gain-self.spent-self.penalty and self.bal >= 0
        self.nodes.append(dict(option=self.opt[0],scene=self.scene,hour=h,gain=self.gain,spend=self.spent,
                               penalty=self.penalty,total_out=self.spent+self.penalty,balance=self.bal,cities=len(self.owned),
                               counties=len(self.counties),t5=int(T5 in self.learned),t6=int(T6 in self.learned),
                               refused=self.denied,battle_overflow=self.overflow[0],action_overflow=self.overflow[1],evidence=M))


def tape(c, scene, rng):
    """生成输入事件，不看声望余额；四方案共用同一条随机带。事件绝对日排序，节点收盘在最后。"""
    out = []
    d = c["dayHour"]
    def at(hour,kind,*args):
        out.append((round(hour*d),kind,args))
    at(0,"prosper",1)
    at(50,"prosper",5)
    at(100,"prosper",7)
    at(101,"econ")
    for h,level in [(115,10),(155,18),(195,23),(230,32),(290,42)]:
        at(h,"prosper",level)
    uniques = [(112,"ACT_EXP_CIRCUMNAV"),(147,"ACT_ECO_GOLD_STANDARD"),(176,"ACT_REL_GREAT_COUNCIL"),
               (204,"ACT_SCI_MANHATTAN"),(237,"ACT_DIP_WORLD_SUMMIT"),(249,"ACT_MIL_IRON_PARADE"),(284,"ACT_SCI_FIRST_COLLISION")]
    for h,aid in uniques:
        if scene == "种田行动" and aid in ("ACT_MIL_IRON_PARADE","ACT_SCI_FIRST_COLLISION"):
            continue
        if scene != "常规征服" and aid=="ACT_MIL_IRON_PARADE":
            continue
        at(h,"unique",aid)
    for i, h in enumerate(range(110,297,4 if scene=="种田行动" else 12)):
        for aid in [BANQUET, EXPO]:
            at(h,"repeat",aid,"positive" if rng.random()<c["repeat"][aid][0] else "neutral")
    grades = tuple(c["grades"])
    cityIds = c["ids"]
    if scene in ("常规征服","高频劝降"):
        num = 24 if scene=="常规征服" else 4
        for i in range(num):
            at(105+i*5,"fight","core-"+str(i),cityIds[i+1],grades[i%len(grades)],True)
        # 集中的8次普通据点争夺，含1次冷却内重攻和一次跨年后的同目标重攻。
        for i,(delta,target,grade) in enumerate([(0,"P0","S"),(1,"P1","SS"),(2,"P0","S"),(3,"P2","C"),
                                                 (4,"P3","B"),(400,"P0","A"),(401,"P4","S"),(402,"P5","SS")]):
            out.append((125*d+delta,"fight",("post-"+str(i),target,grade,False)))
    if scene=="常规征服":
        at(246,"hegemony")
    elif scene=="高频劝降":
        for i,h in enumerate(range(128,300,8)):
            at(h,"persuade","request-"+str(i))
    elif scene=="宗法外交":
        # 101h后首个游戏新年起按基础50/50抽签；到上限后不再创建无资金变化的良政记录。
        credited, good = 0, 0
        for year in range(101*d//c["annual"]+1,300*d//c["annual"]+1):
            if rng.random() < c["riotChance"]:
                good += 1
                if (good-1)%c["p"]["prestige_orthodoxy_good_gov_step"] == 0:
                    out.append((year*c["annual"],"good",(good,)))
                    credited += 1
                if credited >= c["p"]["prestige_orthodoxy_good_gov_cap"]:
                    break
        # 敌方已造成暴动的条件压力，不把发起成本或败露罚款扣到王朝钱包。
        action = c["actions"][COLOR]
        previous, uses = None, 0
        for h in (144,190,255):
            for i in range(7):
                day = h*d+i*action["cooldown_days"]
                if previous is not None:
                    idle = day-previous-action["cooldown_days"]
                    uses = max(0,uses-max(0,idle)//(action["cooldown_days"]*c["decay"]))
                price = math.floor(action["cost"]["prestige"]*action["growth_rate"]**uses+0.5)
                out.append((day,"riot",(price,)))
                previous,uses=day,uses+1
    for h in (215,260,295):
        at(h,"tech",T5)
    for h in (270,300):
        at(h,"tech",T6)
    for h in NODES:
        at(h,"node",h)
    return sorted(out,key=lambda item:(item[0],item[1]=="node"))


def simulate(c,scene,opt,events,audit):
    acc = Account(c,scene,opt,audit)
    for day,kind,args in events:
        acc.move(day)
        if kind=="econ":
            acc.econ=True
            acc.row("prereq","TECH_INFO_ECON",reason="101h外生就绪")
        elif kind=="unique":
            acc.once("unique",args[0],c["unique"][args[0]])
        elif kind=="hegemony":
            acc.pay(kind,"hegemony",c["fees"]["HEGEMONY"])
        elif kind=="persuade":
            target = next((i for i in c["ids"] if i not in acc.owned),None)
            if target and acc.pay(kind,args[0],opt[1],target):
                acc.acquire(target)  # 假定发起后必成功；作为声望约束下扩张的乐观上界。
        elif kind=="good":
            acc.govPaid += 1
            assert acc.govPaid<=c["p"]["prestige_orthodoxy_good_gov_cap"]
            acc.award(kind,str(args[0]),1)
        elif kind=="riot":
            fee = max(c["p"]["prestige_orthodoxy_riot_base_cost"], min(c["p"]["prestige_orthodoxy_riot_max_cost"], args[0]//3))
            acc.pay(kind,"来袭投入="+str(args[0]),fee)
        elif kind in ("repeat","fight","prosper","tech","node"):
            getattr(acc,kind)(*args)
        else:
            raise ValueError(kind)
        assert acc.bal>=0 and 0<=acc.bpool<=opt[2] and 0<=acc.apool<=opt[3]
    return acc


def tests(c,opt):
    a = Account(c,"边界",opt,True)
    a.move(0)
    logs = []
    def ck(name,actual,expected):
        assert actual==expected,(name,actual,expected)
        logs.append(dict(check=name,actual=actual,expected=expected,evidence=V))
    for i in range(3):
        a.fight(str(i),"post"+str(i),"SS",False)
    ck("常规同年3场SS：8发7转", (a.bal,a.overflow[0]), (8,7))
    target=c["ids"][1]
    a.fight("first",target,"SS",True)
    ck("年池满时新本体独立发5", (a.bal,a.bpool), (13,8))
    a.fight("first",target,"SS",True)
    a.move(399)
    a.fight("retry",target,"SS",True)
    ck("幂等与399日无奖",a.bal,13)
    a.move(400)
    a.fight("retake",target,"SS",True)
    ck("400日重占走普通年池",(a.bal,a.bpool),(18,5))
    a.fight("empty","neutral","C",True,"empty")
    a.fight("bandit","bandit","SS",False,"bandit")
    ck("空城与山匪不发奖",a.bal,18)
    for offset,aid in [(0,BORDER),(1,BANQUET),(2,EXPO),(182,EXPO),(201,BANQUET),(220,BORDER)]:
        a.move(400+offset)
        a.repeat(aid,"positive")
    ck("含真实行动CD的同年正面极端：5入3转",(a.apool,a.overflow[1]),(5,3))
    a.once("unique","ACT_DIP_WORLD_SUMMIT",c["unique"]["ACT_DIP_WORLD_SUMMIT"])
    a.once("unique","ACT_DIP_WORLD_SUMMIT",c["unique"]["ACT_DIP_WORLD_SUMMIT"])
    ck("终生里程碑不占行动池且仅一次",a.bal,28)
    a.move(800)
    a.repeat(BANQUET,"positive")
    ck("跨年不重置个别行动冷却",a.apool,0)
    a.move(801)
    a.repeat(BANQUET,"positive")
    ck("跨年行动池重置",a.apool,1)
    a.pay("test","insufficient",a.bal+1)
    ck("超额消费整笔拒绝",a.bal,29)
    a.penalize("loss",35)
    ck("负面夹零",a.bal,0)
    b=Account(c,"边界",opt,True)
    b.move(0)
    for target in c["ids"][1:]:
        b.acquire(target)
    b.acquire(c["ids"][-1])
    ck("全控真实25城且重入", (len(b.counties), b.gain), (5,90))
    b.prosper(100)
    for members in c["pref"].values():
        for target in sorted(members):
            b.acquire(target)
    ck("全图两轨达16档（新增城20级）",sum(x["granted"] for x in b.log if x["event"] in ("peak","aggregate")),32)
    # 130城全满级的总指数跨过最后一档；已领档位不可按城重发。
    b.prosper(100, satelliteCap=100)
    ck("130城满级繁荣奖励总封顶",sum(x["granted"] for x in b.log if x["event"] in ("peak","aggregate")),34)
    ck("全图真实26县5府晋升",sum(x["granted"] for x in b.log if x["event"] in ("county","prefecture")),460)
    b.econ=True
    for i in range(7):
        b.award("peak","frac",2)
    ck("里程碑+8%七次2点保留小数",b.frac,1200)
    t=Account(c,"边界",opt,True)
    t.move(0)
    t.award("fixture","独立测试资金",85)
    t.tech(T6)
    ck("85点足额仍不能跳过T5", (t.bal,len(t.learned)), (85,0))
    t.tech(T5)
    t.tech(T6)
    t.tech(T6)
    ck("T5再T6真扣25+60且不可重扣",(t.spent,t.bal,len(t.learned)),(85,0,2))
    return logs


def writeCsv(name,rows):
    with (OUT/"tables"/(name+".csv")).open("w",encoding="utf-8",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def stats(items):
    n=len(items)
    series=sorted(items)
    mean=statistics.mean(items)
    half=1.96*statistics.stdev(items)/math.sqrt(n)
    def quant(p):
        pos=(n-1)*p
        left=math.floor(pos)
        return round(series[left]+(series[min(left+1,n-1)]-series[left])*(pos-left),5)
    return dict(mean=round(mean,5),p10=quant(0.1),p50=quant(0.5),p90=quant(0.9),
                mean_ci95_low=round(mean-half,5),mean_ci95_high=round(mean+half,5))


def main(seed,n):
    assert n>=1000
    raw,sha=sources()
    c=rules(raw)
    current=("现行",c["fees"]["PERSUASION"],c["p"]["prestige_expedition_annual_soft_cap"],c["acap"])
    options=[current,("宽松外交",12,10,5),("均衡控流",14,7,4),("偏硬核",18,6,3)]
    checks=tests(c,current)
    metricKeys=("gain","spend","penalty","total_out","balance","cities","t5","t6","refused","battle_overflow","action_overflow")
    runs,ledger,checkpoints={},[],[]
    for j,scene in enumerate(SCENES):
        for i in range(n):
            events=tape(c,scene,random.Random(seed+j*1_000_003+i))
            for opt in options:
                acc=simulate(c,scene,opt,events,i==0)
                if i==0:
                    ledger+=acc.log
                    checkpoints+=acc.nodes
                for node in acc.nodes:
                    for k in metricKeys:
                        runs.setdefault((opt[0],scene,node["hour"],k),[]).append(node[k])
    results=[dict(option=o,scene=s,hour=h,metric=k,**stats(v),evidence=M) for (o,s,h,k),v in runs.items()]
    def select(opt,scene,metric,h=300):
        return next(r for r in results if (r["option"],r["scene"],r["hour"],r["metric"])==(opt,scene,h,metric))
    assumptions=[
        "整数游戏日，1日=2秒、400日=1年，300h共1350年；保护期内最高繁荣7级、无奖励活动与征服，是文档参考开局而非禁止一切合法繁荣奖励。节点包含恰在该时刻的事件。",
        "出生在真实25城府，县/府称号按辖区全控自动发奖、终生幂等，不另设声望门槛或花费。首城繁荣输入按0/50/100/115/155/195/230/290h给定1/5/7/10/18/23/32/42级；其余城取min(首城,20)，总指数用各城等级和。未反解人口。",
        "常规流24次新本体+8次普通据点=32次正规胜仗；C~SS为条件输入，不模拟战术胜率。劝降流先打4本体+8据点，之后每8h尝试，已付声望后假定成功，是扩张乐观上界。霸权只作宣示不吞地；开局首城不视作敌方首占。",
        "非声望行动材料、金币与前置建筑/科技均在安排时刻备齐；种田不参加阅兵及对撞仪式；其余按tape清单。模拟国宴30%/博展1%分支；行动间隔远超CD及回落；本表不证明经济可支付性。例行轨迹未撞行动年池；压力测试同时用合规CD的国宴、博展、>=2000士兵演习。",
        "101h假定政治经济学就绪；+8%用于繁荣及县府里程碑，未扩到一般行动。T5后每完整县+0.5%，T6后+10%，走尾差池。未选择重建工程/铁血等可选政策科技。万邦盟会的300游戏日劝降折扣不与8h间隔尝试重叠（237h后最近为240h）。",
        "科技在215/260/295h试T5，在270/300h试T6；声望真扣费，T6还需已购T5，其他科研/材料均外生就绪，不是实际科研毕业率。宗法正统科技研究消耗+5%假设覆盖声望端，整数半入，对应26/63；基础仍25/60。",
        "王朝处于宗法正统，无资本帝国主动发动颜色革命；按无太庙、良政概率50%每游戏年抽签，首次和每额外10年+1，10点封顶。144/190/255h各承受7次按敌方CD递增的已触发暴动，标记来袭声望，假定1.5倍基准文化充足才可抵消；无换算基准，未虚构文化点数。未模拟敌方失败与败露。",
        "年池先截断基础分，再应用尾差；普通出征被冷却截断不计为折算。行动/出征溢出只记原声望点及去向，配置无具体金/文化、战知/军官经验汇率。世界事件、国债、主动颜色革命、预留朝贡不进入四类主轨。拒付与惩罚分别记录。",
        "sample_size为每方案每流派样本；每个样本按seed+流派序号×1000003+样本号回放（方案间配对）。统计区间为均值正态近似95%区间，不是玩家分布；P10/50/90为线性经验分位。",
    ]
    opts=[]
    for i,opt in enumerate(options[1:],1):
        opts.append(dict(option_id=f"OPT_{i}",label=opt[0],params=dict(persuasion=opt[1],battle_pool=opt[2],action_pool=opt[3]),
                         key_outcomes={s:{k:select(opt[0],s,k)["mean"] for k in ("balance","cities","t5","t6","refused")} for s in SCENES},evidence=M))
    titleEvents = [r for r in ledger if r["scene"]=="常规征服" and r["option"]=="现行" and r["event"] in ("county","prefecture")]
    countyFirst, prefFirst = titleEvents[0], titleEvents[-1]
    rangeLine = next(line for line in raw["fdoc"].splitlines() if line.startswith("| 首个一级府"))
    prefRange = list(map(int,re.search(r"~(\d+)\s*~\s*(\d+)",rangeLine).groups()))
    flags=[dict(severity="P1",metric="persuasion_refused_300h",observed=select("现行","高频劝降","refused")["mean"],target_range=None,
                note="主动消费可能抢占研究预算；拒付含所有主动消费。",evidence=M),
           dict(severity="P1",metric="conquest_end_balance",observed=select("现行","常规征服","balance")["mean"],target_range=None,
                note="打满一府、仅一次霸权后的剩余，不等于全局通胀。",evidence=M),
           dict(severity="P1",metric="first_prefecture_gross_sample0",observed=prefFirst["gain_total"],target_range=prefRange,
                note="源文档典型累计毛获取参考，不是硬上限；本样本含额外普通据点、行动、科技尾差。",evidence=M)]
    (OUT/"tables").mkdir(exist_ok=True)
    for name,rows in [("ledger_sample0",ledger),("checkpoints_sample0",checkpoints),("distributions",results),("edge_cases",checks)]:
        writeCsv(name,rows)
    data=dict(task_id="TASK-07",generated_at="2026-12-31T16:51:00+08:00",timestamp_basis="批次逻辑时间",seed=seed,
              sample_size=n,total_scenario_runs=n*len(SCENES)*len(options),source_snapshots=dict(sha256=sha,evidence=D,
              faction_param_count=len(raw["f"]["faction_params"]),actions_count=len(c["actions"]),techs_count=len(c["tech"]),
              titles={"county_reward":c["fees"]["PROMOTION_COUNTY"],"prefecture_reward":c["fees"]["PROMOTION_PREFECTURE"]},
              tech_cost_and_prereqs={k:{field:c["tech"][k][field] for field in ("cost","prereq_buildings","prereq_techs","effect")} for k in (T5,T6)},
              action_unique_base=c["unique"],base_annual_caps=list(current[2:])),assumptions=assumptions,
              red_flags=flags,sweeps=[dict(param_name="劝降消费/出征池/行动池",values=options,results=results)],
              candidate_options=opts,checks=checks,checkpoints_sample0=checkpoints,
              detail_files=["tables/ledger_sample0.csv","tables/checkpoints_sample0.csv","tables/distributions.csv","tables/edge_cases.csv"])
    (OUT/"metrics.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    lines=["# TASK-07｜300h 声望供需", "",f"{D} 县/府是全控发奖 +10/+40，不收费；T5/T6 是两项指定科技实际扣25/60，还需科技、建筑和材料，T6以前者为前置。中立起步、保护期无声望是本日程，不是通用冻结。", "",
           f"{M} 每流派每方案 {n} 次，配对比较；下表为现行各节点平均余额，与300h累计收支。无轨迹外推。", "",
           "| 流派 | 50/100/150/200/300h 平均净余额 | 300h 获取 / 主动支出 / 惩罚 | T5 / T6 支付率 |","|---|---:|---:|---:|"]
    for s in SCENES:
        lines.append(f"| {M} {s} | "+" / ".join(f"{select('现行',s,'balance',h)['mean']:.1f}" for h in NODES)+" | "+
                     " / ".join(f"{select('现行',s,k)['mean']:.1f}" for k in ("gain","spend","penalty"))+" | "+
                     " / ".join(f"{select('现行',s,k)['mean']:.0%}" for k in ("t5","t6"))+" |")
    lines+=["",f"{M} 300h劝降流平均持城 {select('现行','高频劝降','cities')['mean']:.2f}，主动拒付 {flags[0]['observed']:.2f} 笔；征服流有余款但只有一府，不能据此判定全图通胀。均值95%区间与玩家P10/P50/P90见 distributions.csv。", "",
            f"{M} 现行代表样本首县（{countyFirst['hour']:g}h）累计毛得{countyFirst['gain_total']}；首府（{prefFirst['hour']:g}h）毛得{prefFirst['gain_total']}，高于势力文档首府典型 {prefRange[0]}~{prefRange[1]}。本样本含额外普通据点、行动与科技尾差，应按阶段而非把300h余额直接对照此区间。","",
            "| 候选：劝降价 / 出征池 / 行动池 | 劝降流平均持城 / 拒付 | 征服流余款 |", "|---|---:|---:|"]
    for opt in options[1:]:
        lines+=[f"| {M} {opt[0]} {opt[1]}/{opt[2]}/{opt[3]} | {select(opt[0],'高频劝降','cities')['mean']:.2f} / {select(opt[0],'高频劝降','refused')['mean']:.2f} | {select(opt[0],'常规征服','balance')['mean']:.2f} |"]
    lines+=["",f"{V} 现行同年普通3场SS：15原始→8声望+7点转化基数；年池满仍可首占+5，399日重占不给，400日后按普通年池。行动同年8点→5声望+3转化基数。130城繁荣双轨基础最多34，县府首晋基础最多460。","",
            "模型与未覆盖：",*["- "+s for s in assumptions],"", "ledger_sample0.csv 是每组固定样本0的完整资金事件，不是平均玩家；distributions.csv 给出全部节点的获取、支出、净额、研究支付与软池明细。"]
    (OUT/"summary.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(f"{n*16} runs; {len(checks)} edge assertions; {len(results)} distribution rows")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--seed",type=int,required=True)
    parser.add_argument("--samples",type=int,default=1000)
    args=parser.parse_args()
    main(args.seed,args.samples)
