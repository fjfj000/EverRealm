#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EverRealm 基础数据统计、曲线拟合与数值模拟 —— TASK-01 ~ TASK-08 一键复现脚本。

只读仓库权威输入，全部产物写入 docs/分析/产出/20261231-deepseek/，绝不修改任何源 JSON。

用法：
  python3 docs/分析/产出/20261231-deepseek/scripts/run_all.py
  python3 docs/分析/产出/20261231-deepseek/scripts/run_all.py --seed 20261231 --battles 2000

口径：
  - 1 游戏日 = 2 真实秒 = 86,400 世界游戏秒（TickRate = 43,200）
  - 建筑产耗按真实秒；职业日耗按游戏日，折算时 ÷2
  - 所有随机模拟固定 --seed，样本量默认 2,000
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parents[1]
TABLES = OUT / "tables"
METRICS = OUT / "metrics.json"

# ---------------------------------------------------------------------------
# 输入加载：单一事实源
# ---------------------------------------------------------------------------
INPUTS = {
    "resources": "docs/设定/资源/输入/resources.json",
    "buildings": "docs/设定/建筑/输入/buildings.json",
    "professions": "docs/设定/职业/输入/professions.json",
    "territory_hierarchy": "docs/设定/领地/输入/territory_hierarchy.json",
    "territory_status": "docs/设定/领地/输入/territory_status.json",
    "faction_status": "docs/设定/势力/输入/faction_status.json",
    "units": "docs/设定/兵种/输入/units.json",
    "world_map": "docs/设定/世界/输入/world_map.json",
    "trade_market": "docs/设定/贸易/输入/trade_market.json",
    "tech_tree": "docs/科技/输入/tech_tree.json",
    "one_time_actions": "docs/一次性行动/输入/one_time_actions.json",
}


def load_inputs() -> tuple[dict, dict]:
    """加载全部权威输入，同时记录 SHA-256 前 16 位用于可复现核对。"""
    specs, snaps = {}, {}
    for key, rel in INPUTS.items():
        raw = (ROOT / rel).read_bytes()
        specs[key] = json.loads(raw.decode("utf-8"))
        snaps[key] = {"path": rel, "sha256_16": hashlib.sha256(raw).hexdigest()[:16], "bytes": len(raw)}
    return specs, snaps


# ---------------------------------------------------------------------------
# 战斗仿真：对齐《出征与战斗系统技术设计文档 v2.2》公式层
# ---------------------------------------------------------------------------
HIT_RATE = 0.90
PREFERRED_SHARE_CAP = 0.85
MIN_NON_PREFERRED_SHARE = 0.10
MAX_ROUNDS = 240
HIGHLAND_TAKEN = 0.80
TRENCH_TRANSFER = 0.30
TRENCH_SELF_REDUCE = 0.40
FATIGUE_MORALE = 0.85


def largest_remainder(weights: list[float], total: int) -> list[int]:
    """最大余数法：把浮点仇恨份额转成整数攻击预算，保证总和严格等于 total。"""
    if total <= 0 or not weights:
        return [0] * len(weights)
    s = sum(weights)
    if s <= 0:
        base = [total // len(weights)] * len(weights)
        for i in range(total % len(weights)):
            base[i] += 1
        return base
    raw = [w / s * total for w in weights]
    floors = [int(math.floor(x)) for x in raw]
    remain = total - sum(floors)
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - floors[i], -i), reverse=True)
    for i in order[:remain]:
        floors[i] += 1
    return floors


def hate_shares(attacker: str, targets: dict[str, int], hate_map: dict,
                unit_cat: dict, exponent: float) -> dict[str, float]:
    """仇恨幂次分配：首选目标份额封顶 85%，非首选保底 10%（技术文档 7.1）。"""
    eligible = {k: v for k, v in targets.items() if v > 0}
    if not eligible:
        return {}
    raw = {}
    row = hate_map.get(attacker, {})
    for tid, cnt in eligible.items():
        key = tid if tid in row else ("auxiliary" if unit_cat.get(tid) == "AUXILIARY" else tid)
        hw = float(row.get(key, 1.0))
        raw[tid] = cnt * (hw ** exponent)
    total = sum(raw.values())
    shares = {k: (v / total if total > 0 else 1.0 / len(raw)) for k, v in raw.items()}
    if len(shares) == 1:
        return shares
    preferred = max(shares, key=shares.get)
    if shares[preferred] > PREFERRED_SHARE_CAP:
        overflow = shares[preferred] - PREFERRED_SHARE_CAP
        shares[preferred] = PREFERRED_SHARE_CAP
        others = [k for k in shares if k != preferred]
        other_sum = sum(shares[k] for k in others) or 1.0
        for k in others:
            shares[k] += overflow * (shares[k] / other_sum)
    if 1.0 - shares[preferred] < MIN_NON_PREFERRED_SHARE:
        shares[preferred] = 1.0 - MIN_NON_PREFERRED_SHARE
        others = [k for k in shares if k != preferred]
        other_sum = sum(shares[k] for k in others) or 1.0
        for k in others:
            shares[k] = MIN_NON_PREFERRED_SHARE * (shares[k] / other_sum)
    return shares


def simulate_battle(army_a: dict, army_b: dict, units: dict, hate_map: dict, counters: dict,
                    rng: random.Random, *, rank_a: int = 0, rank_b: int = 0,
                    highland: bool = False, trench_engineers: int = 0,
                    fatigue_b: bool = False, hate_exponent: float = 2.0) -> dict:
    """可复现离散轮次战斗：同步快照、命中/落空分离、克制仅作用于命中、军阶/战壕/高地/援军疲惫。"""
    ranks = {r["rank_tier"]: r for r in units["__ranks__"]}
    ra, rb = ranks[rank_a], ranks[rank_b]
    unit_cat = {uid: u["category"] for uid, u in units.items() if uid != "__ranks__"}

    def build(comp: dict, rank: dict) -> dict:
        side = {}
        for uid, n in comp.items():
            if n <= 0:
                continue
            u = units[uid]
            hp_each = float(u["max_hp"]) * rank["hp_mult"]
            side[uid] = {"count": n, "hp": n * hp_each, "hp_each": hp_each, "atk_mult": rank["attack_mult"]}
        return side

    side = {"A": build(army_a, ra), "B": build(army_b, rb)}
    trench_hp = min(3000.0, 500.0 + 100.0 * trench_engineers) if trench_engineers else 0.0
    morale = {"A": 1.0, "B": FATIGUE_MORALE if fatigue_b else 1.0}
    hits = misses = 0
    first_alloc = None
    winner, rounds_done = "draw", 0

    for rnd in range(1, MAX_ROUNDS + 1):
        rounds_done = rnd
        plans = []
        for atk_key, def_key in (("A", "B"), ("B", "A")):
            targets = {k: v["count"] for k, v in side[def_key].items() if v["count"] > 0}
            if not targets:
                continue
            for uid, st in side[atk_key].items():
                u = units[uid]
                interval = int(u["attack_interval_rounds"])
                if st["count"] <= 0 or interval <= 0 or float(u["attack"]) <= 0:
                    continue
                if (rnd - 1) % interval != 0:
                    continue
                shares = hate_shares(uid, targets, hate_map, unit_cat, hate_exponent)
                keys = list(shares.keys())
                alloc = largest_remainder([shares[k] for k in keys], st["count"])
                if first_alloc is None:
                    first_alloc = {"side": atk_key, "attacker": uid,
                                   "alloc": {keys[i]: alloc[i] for i in range(len(keys))}}
                for i, tid in enumerate(keys):
                    n_atk = alloc[i]
                    if n_atk <= 0:
                        continue
                    n_hit = sum(1 for _ in range(n_atk) if rng.random() < HIT_RATE)
                    hits += n_hit
                    misses += n_atk - n_hit
                    if n_hit <= 0:
                        continue
                    mult = float(counters.get((uid, tid), 1.0))
                    dmg = (float(u["attack"]) * st["atk_mult"] * morale[atk_key]
                           * mult * float(units[tid]["damage_taken_mult"]))
                    plans.append((atk_key, def_key, tid, n_hit, dmg))
        # 同步应用伤害：战壕先转移 30%（自身承伤 ×0.6），高地再对防守方 ×0.8
        for atk_key, def_key, tid, n_hit, dmg_each in plans:
            st = side[def_key].get(tid)
            if not st or st["count"] <= 0:
                continue
            dmg = n_hit * dmg_each
            if def_key == "B" and trench_hp > 0:
                transfer = dmg * TRENCH_TRANSFER
                trench_hp = max(0.0, trench_hp - transfer * (1 - TRENCH_SELF_REDUCE))
                dmg -= transfer
            if def_key == "B" and highland:
                dmg *= HIGHLAND_TAKEN
            st["hp"] = max(0.0, st["hp"] - dmg)
            st["count"] = int(math.ceil(st["hp"] / st["hp_each"] - 1e-12)) if st["hp"] > 0 else 0
        hp_a = sum(v["hp"] for v in side["A"].values())
        hp_b = sum(v["hp"] for v in side["B"].values())
        if hp_a <= 0 and hp_b <= 0:
            winner = "draw"
            break
        if hp_b <= 0:
            winner = "A"
            break
        if hp_a <= 0:
            winner = "B"
            break

    return {
        "winner": winner, "rounds": rounds_done, "hits": hits, "misses": misses,
        "remain_a": sum(v["count"] for v in side["A"].values()),
        "remain_b": sum(v["count"] for v in side["B"].values()),
        "first_alloc": first_alloc,
    }


def run_scenario(name: str, army_a: dict, army_b: dict, units: dict, hate_map: dict,
                 counters: dict, seed: int, n: int, **kw) -> dict:
    """批量跑一个对抗场景，输出胜率 + 95% 置信区间 + 轮次分位。"""
    results = []
    for i in range(n):
        results.append(simulate_battle(army_a, army_b, units, hate_map, counters,
                                       random.Random(seed + i), **kw))
    wins_a = sum(1 for r in results if r["winner"] == "A")
    p = wins_a / n
    se = math.sqrt(p * (1 - p) / n) if 0 < p < 1 else 0.0
    rounds = sorted(r["rounds"] for r in results)
    tot_hits = sum(r["hits"] for r in results)
    tot_att = tot_hits + sum(r["misses"] for r in results)
    return {
        "name": name, "sample_size": n, "seed_start": seed,
        "win_rate_a": p,
        "ci95_low": max(0.0, p - 1.96 * se),
        "ci95_high": min(1.0, p + 1.96 * se),
        "rounds_p10": rounds[int(0.1 * (n - 1))],
        "rounds_p50": rounds[int(0.5 * (n - 1))],
        "rounds_p90": rounds[int(0.9 * (n - 1))],
        "hit_rate": tot_hits / tot_att if tot_att else None,
        "remain_a_mean": statistics.mean(r["remain_a"] for r in results),
        "remain_b_mean": statistics.mean(r["remain_b"] for r in results),
    }


# ---------------------------------------------------------------------------
# TASK-01：建筑递增倍率、回本曲线、科研产速与科技耗时
# ---------------------------------------------------------------------------
def task01(specs: dict) -> dict:
    b, r, tm, tech = specs["buildings"], specs["resources"], specs["trade_market"], specs["tech_tree"]
    by = {x["id"]: x for x in b["buildings"]}
    sell = {g["id"]: float(g["base_price"]) for g in tm["trade_goods"]}
    sell["gold"] = 1.0

    def cost_gold(cost: dict) -> float:
        return sum(sell.get(k, 0.0) * v for k, v in (cost or {}).items())

    def net_gold(x: dict) -> float:
        si, so = x.get("sec_in") or {}, x.get("sec_out") or {}
        return sum(sell.get(k, 0.0) * v for k, v in so.items()) - sum(sell.get(k, 0.0) * v for k, v in si.items())

    def net_rates(preset: dict) -> dict:
        sw = set(preset.get("switches") or [])
        net: dict[str, float] = defaultdict(float)
        for bid, c in preset["buildings"].items():
            x = by[bid]
            if bid in sw and x.get("switch_mode"):
                si, so = x["switch_mode"]["sec_in"], x["switch_mode"]["sec_out"]
            else:
                si, so = x.get("sec_in") or {}, x.get("sec_out") or {}
            for k, v in so.items():
                net[k] += v * c
            for k, v in si.items():
                net[k] -= v * c
        return dict(net)

    # 1) 三阶段产速
    stage_rows = []
    for p in b["stage_presets"]:
        n = net_rates(p)
        stage_rows.append({
            "stage": p["name"],
            "building_count": int(sum(p["buildings"].values())),
            "science_per_sec": round(n.get("science", 0.0), 4),
            "culture_per_sec": round(n.get("culture", 0.0), 4),
            "faith_per_sec": round(n.get("faith", 0.0), 6),
            "combat_knowledge_per_sec": round(n.get("combat_knowledge", 0.0), 6),
            "gold_per_sec": round(n.get("gold", 0.0), 4),
        })

    # 2) 边际回本座数（第 n 座成本 c0·g^(n-1)，同型建筑线性叠加产出）
    payback_rows = []
    for x in b["buildings"]:
        c0, d = cost_gold(x.get("first_cost")), net_gold(x)
        g = max((x.get("growth") or {}).values()) if x.get("growth") else 1.0
        if c0 <= 0 or d <= 1e-9:
            continue
        counts = {}
        for th in (20, 40, 80):
            counts[f"n_under_{th}h"] = sum(1 for n in range(1, 400) if c0 * g ** (n - 1) / (3600 * d) < th)
        payback_rows.append({
            "building_id": x["id"], "name": x["name"], "tier": x["tier"],
            "first_cost_gold": round(c0, 1), "net_gold_per_sec": round(d, 4),
            "growth": round(g, 3), **counts,
        })
    payback_rows.sort(key=lambda r: -r["n_under_20h"])

    # 3) 军事点第 1~10 座耗时（后期预设净产口径）
    late = b["stage_presets"][-1]
    late_net = net_rates(late)
    mp = by["military_point"]
    mp_rows = []
    for n in range(1, 11):
        cost = {k: mp["first_cost"][k] * mp["growth"][k] ** (n - 1) for k in mp["first_cost"]}
        hours = {k: cost[k] / late_net[k] / 3600 for k in ("gold", "cement", "steel") if late_net.get(k, 0) > 0}
        mp_rows.append({
            "seat": n,
            "gold_cost": round(cost["gold"], 0), "cement_cost": round(cost["cement"], 0),
            "steel_cost": round(cost["steel"], 0),
            "gold_hours": round(hours["gold"], 2), "cement_hours": round(hours["cement"], 2),
            "steel_hours": round(hours["steel"], 2), "bottleneck_hours": round(max(hours.values()), 2),
        })

    # 4) 五档领地模板（在现行三阶段预设上派生）
    def scale(preset: dict, factor: float) -> dict:
        return {k: max(1, round(v * factor)) for k, v in preset["buildings"].items()}

    t0 = scale(b["stage_presets"][0], 0.25)
    t12 = dict(b["stage_presets"][0]["buildings"])
    t3 = dict(b["stage_presets"][1]["buildings"])
    t45 = dict(b["stage_presets"][-1]["buildings"])
    for k, v in (("supercomputer_center", 1), ("particle_collider", 1), ("research_inst", 3), ("temple", 4)):
        t45[k] = t45.get(k, 0) + v
    t6 = dict(t45)
    for k, v in (("supercomputer_center", 2), ("particle_collider", 2), ("research_inst", 5), ("temple", 6)):
        t6[k] = t6.get(k, 0) + v
    templates = [("T0 开荒", t0), ("T1~T2 保护期末", t12), ("T3 工业城", t3),
                 ("T4~T5 高精科研城", t45), ("T6 奇观城", t6)]
    era_cost = {e["id"]: sum(float((t.get("cost") or {}).get("science") or 0)
                             for t in tech["techs"] if t["era"] == e["id"]) for e in tech["eras"]}
    template_rows = []
    for name, bd in templates:
        net = net_rates({"buildings": bd, "switches": []})
        pop = sum(by[k]["pop"] * v for k, v in bd.items() if by[k]["pop"] > 0)
        row = {
            "template": name, "building_count": int(sum(bd.values())), "pop": pop,
            "science_per_sec": round(net.get("science", 0.0), 4),
            "culture_per_sec": round(net.get("culture", 0.0), 4),
            "faith_per_sec": round(net.get("faith", 0.0), 6),
            "combat_knowledge_per_sec": round(net.get("combat_knowledge", 0.0), 6),
            "gold_per_sec": round(net.get("gold", 0.0), 4),
        }
        for mult in (1.0, 1.6, 2.4):
            for nc in (1, 3, 6, 15, 25):
                row[f"science_x{mult}_cities_{nc}"] = round(net.get("science", 0.0) * mult * nc, 2)
        template_rows.append(row)

    # 5) 科技时代耗时（以 T4~T5 模板 ×1.6 为基准，多城）
    t45_sci = net_rates({"buildings": t45, "switches": []}).get("science", 0.0) * 1.6
    tech_rows = []
    for nc in (1, 3, 6, 15, 25):
        row = {"cities": nc, "science_per_sec": round(t45_sci * nc, 2)}
        for e in tech["eras"]:
            row[f"{e['id']}_total_hours"] = round(era_cost[e["id"]] / (t45_sci * nc) / 3600, 1)
        tech_rows.append(row)

    # 6) 三档递增候选方案
    schemes = {
        "OPT_CONSERVATIVE_LOOSE": {"STACKABLE": 1.22, "MID_INDUSTRIAL": 1.38, "STRATEGIC": 1.75,
                                   "SOFT_CAP_STRATEGIC": 2.50, "WONDER_SOFT_CAP": 4.20},
        "OPT_BASELINE": {"STACKABLE": 1.22, "MID_INDUSTRIAL": 1.35, "STRATEGIC": 1.70,
                         "SOFT_CAP_STRATEGIC": 2.40, "WONDER_SOFT_CAP": 4.00},
        "OPT_BALANCED": {"STACKABLE": 1.18, "MID_INDUSTRIAL": 1.30, "STRATEGIC": 1.62,
                         "SOFT_CAP_STRATEGIC": 2.20, "WONDER_SOFT_CAP": 3.40},
        "OPT_HARDCORE": {"STACKABLE": 1.14, "MID_INDUSTRIAL": 1.26, "STRATEGIC": 1.55,
                         "SOFT_CAP_STRATEGIC": 2.00, "WONDER_SOFT_CAP": 3.00},
    }
    scheme_rows = []
    for opt, caps in schemes.items():
        for bid in ("paddy", "fishery", "lumber_camp", "large_steel_plant", "oil_well",
                    "plastic_plant", "military_point", "supercomputer_center", "particle_collider"):
            x = by[bid]
            c0, d = cost_gold(x.get("first_cost")), net_gold(x)
            g = max((x.get("growth") or {}).values()) if x.get("growth") else 1.0
            cap = caps[x["tier"]]
            g_eff = min(g, cap)
            if d > 0 and c0 > 0:
                n20 = sum(1 for n in range(1, 400) if c0 * g_eff ** (n - 1) / (3600 * d) < 20)
                scheme_rows.append({"option": opt, "building": x["name"], "tier": x["tier"],
                                    "g_current": round(g, 3), "cap": cap, "g_effective": round(g_eff, 3),
                                    "seats_under_20h": n20, "seat_label": "第 n 座",
                                    "bottleneck_hours": None})
            else:
                # 无直接净产出的建筑：按自身首座成本与后期净产口径求瓶颈耗时
                # 军事点取第 8 座（对齐 20h 校准目标），奇观取第 2 座（第 1 座从零起建不具备参考性）
                # 同时给出两套口径：
                #   core  = 黄金/水泥/钢（与既有 check_economy_balance.py 一致，忽略石头）
                #   all   = 全部首座成本资源（含石头，暴露本地开采类资源的真实约束）
                seat = 8 if bid == "military_point" else 2
                core = ("gold", "cement", "steel")
                detail, hours_core, hours_all = {}, None, None
                for k, v in (x.get("first_cost") or {}).items():
                    supply = late_net.get(k, 0.0)
                    need = v * g_eff ** (seat - 1)
                    if supply > 0:
                        h = need / supply / 3600
                        detail[k] = round(h, 2)
                        hours_all = h if hours_all is None else max(hours_all, h)
                        if k in core:
                            hours_core = h if hours_core is None else max(hours_core, h)
                    else:
                        detail[k] = "NO_SUPPLY"
                scheme_rows.append({"option": opt, "building": x["name"], "tier": x["tier"],
                                    "g_current": round(g, 3), "cap": cap, "g_effective": round(g_eff, 3),
                                    "seats_under_20h": None, "seat_label": f"第 {seat} 座",
                                    "bottleneck_hours_core": round(hours_core, 2) if hours_core else None,
                                    "bottleneck_hours_all": round(hours_all, 2) if hours_all else None,
                                    "bottleneck_detail": json.dumps(detail, ensure_ascii=False)})

    write_csv("task01_stage_rates.csv", stage_rows)
    write_csv("task01_payback_curve.csv", payback_rows)
    write_csv("task01_military_point_seats.csv", mp_rows)
    write_csv("task01_five_templates.csv", template_rows)
    write_csv("task01_tech_hours.csv", tech_rows)
    write_csv("task01_growth_options.csv", scheme_rows)

    return {
        "stage_rates": stage_rows,
        "payback_curve": payback_rows[:40],
        "military_point_seats": mp_rows,
        "five_templates": template_rows,
        "tech_hours_by_cities": tech_rows,
        "growth_options": scheme_rows,
        "late_net": {k: round(v, 4) for k, v in late_net.items()},
    }


# ---------------------------------------------------------------------------
# TASK-02：信仰四产线与僧侣兵维持量纲
# ---------------------------------------------------------------------------
def task02(specs: dict) -> dict:
    p, tech, tm = specs["professions"], specs["tech_tree"], specs["trade_market"]
    sell = {g["id"]: float(g["base_price"]) for g in tm["trade_goods"]}
    sell["gold"] = 1.0
    prof = {x["id"]: x for x in p["professions"]}

    lines = {
        "寺庙 1 座（通用底座）": 0.0002,
        "僧侣 10 人（神权）": prof["monk"]["effect_value"] * 10,
        "僧侣 50 人（神权）": prof["monk"]["effect_value"] * 50,
        "马克思学者 10 人（社会主义）": prof["marx_scholar"]["effect_value"] * 10,
        "DBC传媒 1 座（士阀财阀）": 0.01,
        "DBC传媒 3 座（士阀财阀）": 0.03,
    }
    curve_rows = []
    for name, rate in lines.items():
        row = {"production_line": name, "faith_per_sec": round(rate, 6), "faith_per_hour": round(rate * 3600, 2)}
        for h in (10, 50, 100, 200, 300):
            row[f"cumulative_{h}h"] = round(rate * h * 3600, 1)
        row["gold_per_hour"] = round(3600.0 if "DBC" in name else 0.0, 1)
        curve_rows.append(row)

    faith_gates = [{"tech": t["id"], "era": t["era"], "faith": t["cost"]["faith"]}
                   for t in tech["techs"] if (t.get("cost") or {}).get("faith")]
    gate_rows = []
    for g in faith_gates:
        row = {"tech": g["tech"], "era": g["era"], "faith_cost": g["faith"]}
        for name, rate in lines.items():
            row[f"hours_via_{name}"] = round(g["faith"] / rate / 3600, 1)
        gate_rows.append(row)

    # 僧侣兵日耗灵敏度：日耗 ÷2 = 每秒需求
    sens_rows = []
    for up in (0.002, 0.005, 0.01, 0.02, 0.05, 0.2, 1.0):
        per_sec = up / 2.0
        sens_rows.append({
            "faith_per_game_day": up, "faith_per_real_sec": round(per_sec, 6),
            "monks_needed": round(per_sec / prof["monk"]["effect_value"], 1),
            "temples_needed": round(per_sec / 0.0002, 1),
            "marx_scholars_needed": round(per_sec / prof["marx_scholar"]["effect_value"], 1),
            "dbc_media_needed": round(per_sec / 0.01, 2),
            "soldiers_supported_by_100_monks": round(100 * prof["monk"]["effect_value"] * 2 / up, 1),
        })

    # 三套统一量纲候选
    scale_rows = []
    for scale, label in ((1, "OPT_KEEP_SCALE"), (10, "OPT_SCALE_X10"), (100, "OPT_SCALE_X100")):
        scale_rows.append({
            "option": label, "multiplier": scale,
            "temple_per_sec": round(0.0002 * scale, 6),
            "monk_per_sec": round(prof["monk"]["effect_value"] * scale, 6),
            "marx_per_sec": round(prof["marx_scholar"]["effect_value"] * scale, 6),
            "dbc_per_sec": round(0.01 * scale, 6),
            "hours_t6_faith_25000_via_1_dbc": round(25000 / (0.01 * scale) / 3600, 1),
            "monks_for_one_soldier_at_1_per_day": round(1.0 / (0.00125 * scale), 1),
            "suggested_soldier_daily_upkeep": round(0.00125 * scale * 8, 4),
        })

    write_csv("task02_faith_lines.csv", curve_rows)
    write_csv("task02_faith_gates.csv", gate_rows)
    write_csv("task02_soldier_upkeep_sensitivity.csv", sens_rows)
    write_csv("task02_scale_options.csv", scale_rows)
    return {"production_lines": curve_rows, "faith_tech_gates": gate_rows,
            "soldier_upkeep_sensitivity": sens_rows, "scale_options": scale_rows}


# ---------------------------------------------------------------------------
# TASK-03：文化扩张轨迹与政策门槛
# ---------------------------------------------------------------------------
def task03(specs: dict) -> dict:
    gates = {1: 100, 2: 1000, 3: 10000, 4: 100000, 5: 1000000, 6: 10000000}
    # 单城文化产速：前期 0.12/s、中期插值至 0.50/s、后期 1.00/s（来自三阶段预设）
    def rate(h: float) -> float:
        if h <= 100:
            return 0.12
        if h <= 300:
            return 0.12 + (0.50 - 0.12) * (h - 100) / 200
        return 1.00

    trajs = {
        "A 龟缩单城种田": [(0, 1), (100, 1), (200, 2), (300, 3)],
        "B 100h 破盾稳健扩至 5 城": [(0, 1), (100, 1), (140, 3), (200, 5), (300, 6)],
        "C 200h 统一一府 25 城": [(0, 1), (100, 1), (150, 8), (200, 25), (300, 25)],
        "D 激进早破盾征服": [(0, 1), (40, 4), (80, 10), (150, 20), (250, 25)],
    }

    def cities_at(traj, h):
        if h <= traj[0][0]:
            return traj[0][1]
        for i in range(1, len(traj)):
            h0, c0 = traj[i - 1]
            h1, c1 = traj[i]
            if h <= h1:
                f = (h - h0) / (h1 - h0) if h1 > h0 else 1.0
                return c0 + (c1 - c0) * f
        return traj[-1][1]

    def hours_to(traj, target, intact):
        """吞并后新城的文化产出按建筑完好率打折（强攻 60% / 劝降 95%）。"""
        acc, h, step, prev_c = 0.0, 0.0, 0.25, cities_at(traj, 0)
        while h < 4000:
            h += step
            c = cities_at(traj, h)
            eff = prev_c + (c - prev_c) * intact if c > prev_c else c
            acc += rate(h) * eff * step * 3600
            prev_c = c
            if acc >= target:
                return round(h, 1)
        return None

    traj_rows = []
    for intact_label, intact in (("强攻保留60%", 0.60), ("劝降保留95%", 0.95)):
        for name, traj in trajs.items():
            row = {"trajectory": name, "annex_intact_ratio": intact}
            for lv, g in gates.items():
                row[f"Lv{lv}_hours"] = hours_to(traj, g, intact)
            traj_rows.append(row)

    # 多城稳态文化门槛（不含扩张爬坡，仅作上界对照）
    steady_rows = []
    for label, rate_s in (("前期单城 0.12/s", 0.12), ("中期单城 0.50/s", 0.50),
                          ("后期单城 1.00/s", 1.00), ("5城后期 5.00/s", 5.0),
                          ("15城后期 15.00/s", 15.0), ("25城终局 25.00/s", 25.0)):
        row = {"scenario": label, "culture_per_sec": rate_s}
        for lv, g in gates.items():
            row[f"Lv{lv}_hours"] = round(g / rate_s / 3600, 1)
        steady_rows.append(row)

    write_csv("task03_culture_trajectories.csv", traj_rows)
    write_csv("task03_culture_gates_steady.csv", steady_rows)
    return {"trajectories": traj_rows, "steady_state_gates": steady_rows}


# ---------------------------------------------------------------------------
# TASK-04：战斗 Monte Carlo
# ---------------------------------------------------------------------------
def task04(specs: dict, seed: int, n: int) -> dict:
    u_spec = specs["units"]
    units = {u["id"]: u for u in u_spec["units"]}
    units["__ranks__"] = u_spec["soldier_ranks"]
    hate_map = {row["attacker"]: row["weights"] for row in u_spec["hate_matrix"]}
    base_counters = {(c["attacker_id"], c["target_id"]): c["multiplier"] for c in u_spec["counter_matrix"]}

    sweeps = []

    def add_sweep(param: str, values: list, make_case) -> None:
        rows = []
        for idx, v in enumerate(values):
            counters, kwargs, name = make_case(v)
            rows.append(run_scenario(name, kwargs["a"], kwargs["b"], units, hate_map, counters,
                                     seed + idx * 10_000, n, **{k: v2 for k, v2 in kwargs.items() if k not in ("a", "b")}))
        sweeps.append({"param_name": param, "values": values, "results": rows})

    # A. 反装甲倍率
    def aa_case(mult):
        c = dict(base_counters)
        c[("anti_armor", "war_machine")] = float(mult)
        return c, {"a": {"anti_armor": 6}, "b": {"war_machine": 1}}, f"等战力 6 反装甲 vs 1 战争机器 (mult={mult})"
    add_sweep("anti_armor_mult", [4, 6, 8, 12, 16, 20, 25, 50], aa_case)

    # B. 反装甲混编
    def aa_mixed(mult):
        c = dict(base_counters)
        c[("anti_armor", "war_machine")] = float(mult)
        return c, {"a": {"anti_armor": 6, "infantry": 100}, "b": {"war_machine": 1, "infantry": 100}}, \
            f"混编 6 反装甲+100 突击 vs 1 战争机器+100 突击 (mult={mult})"
    add_sweep("anti_armor_mult_mixed", [16, 18, 20, 22, 24, 25, 28, 30], aa_mixed)

    # C. 狙击倍率（粗扫）
    def sniper_case(mult):
        c = dict(base_counters)
        c[("sniper", "machine_gunner")] = float(mult)
        c[("sniper", "sniper")] = float(mult)
        return c, {"a": {"sniper": 10}, "b": {"machine_gunner": 10}}, f"10 狙击 vs 10 机枪 (mult={mult})"
    add_sweep("sniper_counter_mult", [3, 5, 8, 10], sniper_case)

    # C2. 狙击倍率悬崖细扫：定位 0% → 100% 的可用容差带
    def sniper_fine(mult):
        c = dict(base_counters)
        c[("sniper", "machine_gunner")] = float(mult)
        c[("sniper", "sniper")] = float(mult)
        return c, {"a": {"sniper": 10}, "b": {"machine_gunner": 10}}, f"10 狙击 vs 10 机枪 (mult={mult})"
    add_sweep("sniper_counter_cliff", [8.0, 8.5, 9.0, 9.2, 9.4, 9.6, 9.8, 10.0, 11.0, 12.0], sniper_fine)

    # C3. 狙击带步兵肉盾：验证肉盾对克制的稀释效应
    def sniper_shield(mult):
        c = dict(base_counters)
        c[("sniper", "machine_gunner")] = float(mult)
        c[("sniper", "sniper")] = float(mult)
        return c, {"a": {"sniper": 10, "infantry": 100}, "b": {"machine_gunner": 10, "infantry": 100}}, \
            f"10 狙击+100 突击 vs 10 机枪+100 突击 (mult={mult})"
    add_sweep("sniper_counter_with_shield", [3, 5, 8, 10, 12], sniper_shield)

    # D. 仇恨指数
    def hate_case(exp):
        return dict(base_counters), {"a": {"machine_gunner": 10, "infantry": 100},
                                     "b": {"sniper": 10, "infantry": 100},
                                     "hate_exponent": exp}, f"仇恨 A 场景 (exponent={exp})"
    add_sweep("hate_exponent", [1.5, 2.0, 2.5], hate_case)

    # E. 军阶（R0 vs R3 压制幅度）
    rank_rows = []
    for ra, rb in ((0, 0), (1, 1), (2, 2), (3, 3), (0, 3), (3, 0)):
        rank_rows.append(run_scenario(f"10 狙击 R{ra} vs 10 机枪 R{rb}", {"sniper": 10}, {"machine_gunner": 10},
                                      units, hate_map, base_counters, seed, 1000, rank_a=ra, rank_b=rb))
    sweeps.append({"param_name": "soldier_rank_tier", "values": ["R0/R0", "R1/R1", "R2/R2", "R3/R3", "R0/R3", "R3/R0"],
                   "results": rank_rows})

    # F. 地形/战壕/援军疲惫
    c25 = dict(base_counters)
    c25[("anti_armor", "war_machine")] = 25.0
    env_rows = [
        run_scenario("平原 6 反装甲 vs 1 战争机器（无战壕）", {"anti_armor": 6}, {"war_machine": 1},
                     units, hate_map, c25, seed, 1000),
        run_scenario("高地 6 反装甲 vs 1 战争机器（无战壕）", {"anti_armor": 6}, {"war_machine": 1},
                     units, hate_map, c25, seed, 1000, highland=True),
        run_scenario("平原 6 反装甲 vs 1 战争机器 +10 工兵战壕", {"anti_armor": 6},
                     {"war_machine": 1, "engineer": 10}, units, hate_map, c25, seed, 1000, trench_engineers=10),
        run_scenario("混编 6 反装甲+100 突击 vs 1 战争机器+100 突击+10 工兵（高地战壕）",
                     {"anti_armor": 6, "infantry": 100}, {"war_machine": 1, "infantry": 100, "engineer": 10},
                     units, hate_map, c25, seed, 1000, highland=True, trench_engineers=10),
        run_scenario("仇恨 A 常态", {"machine_gunner": 10, "infantry": 100},
                     {"sniper": 10, "infantry": 100}, units, hate_map, base_counters, seed, 1000),
        run_scenario("仇恨 A 守方援军疲惫 -15% 士气", {"machine_gunner": 10, "infantry": 100},
                     {"sniper": 10, "infantry": 100}, units, hate_map, base_counters, seed, 1000, fatigue_b=True),
    ]
    sweeps.append({"param_name": "terrain_trench_fatigue", "values": ["平原", "高地", "战壕", "高地战壕混编", "常态", "援军疲惫"],
                   "results": env_rows})

    # G. 机械狗集群（零维持海战术性价比）
    dog_rows = [
        run_scenario("20 机械狗 vs 20 突击兵", {"mech_dog": 20}, {"infantry": 20}, units, hate_map, base_counters, seed, 1000),
        run_scenario("50 机械狗 vs 20 突击兵", {"mech_dog": 50}, {"infantry": 20}, units, hate_map, base_counters, seed, 1000),
        run_scenario("100 机械狗 vs 100 突击兵", {"mech_dog": 100}, {"infantry": 100}, units, hate_map, base_counters, seed, 1000),
        run_scenario("11 机械狗 vs 1 战争机器", {"mech_dog": 11}, {"war_machine": 1}, units, hate_map, base_counters, seed, 1000),
        run_scenario("22 机械狗 vs 2 战争机器", {"mech_dog": 22}, {"war_machine": 2}, units, hate_map, base_counters, seed, 1000),
    ]
    sweeps.append({"param_name": "mech_dog_swarm", "values": ["20v20", "50v20", "100v100", "11v1WM", "22v2WM"],
                   "results": dog_rows})

    # H. 僧侣兵（假想单位，验证量纲而非最终数值）
    monk = {"id": "monk_soldier", "name": "僧侣兵", "category": "COMBAT", "attack": 10,
            "attack_interval_rounds": 2, "max_hp": 200, "ammo_per_round": 1,
            "battlefield_capacity": 1.0, "damage_taken_mult": 1.0, "power_score": 31.6,
            "morale_immune": False, "survival_rate": 0.55, "train_pop": 1, "train_real_sec": 60,
            "train_cost": {}, "daily_upkeep": {"faith": 0.01}}
    units_monk = dict(units)
    units_monk["monk_soldier"] = monk
    hate_monk = dict(hate_map)
    hate_monk["monk_soldier"] = {}
    monk_rows = []
    for mg in (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 8.0):
        c = dict(base_counters)
        c[("machine_gunner", "monk_soldier")] = mg
        monk_rows.append(run_scenario(f"20 僧侣兵 vs 20 突击兵（机枪克制 ×{mg} 未触发）",
                                      {"monk_soldier": 20}, {"infantry": 20},
                                      units_monk, hate_monk, c, seed, 1000))
        monk_rows.append(run_scenario(f"20 僧侣兵 vs 20 机枪兵（克制 ×{mg}）",
                                      {"monk_soldier": 20}, {"machine_gunner": 20},
                                      units_monk, hate_monk, c, seed, 1000))
    sweeps.append({"param_name": "monk_soldier_counter", "values": [1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 8.0],
                   "results": monk_rows})

    flat = []
    for s in sweeps:
        for r in s["results"]:
            flat.append({"sweep": s["param_name"], **{k: v for k, v in r.items() if k != "first_alloc"}})
    write_csv("task04_battle_sweeps.csv", flat)
    return {"sweeps": sweeps}


# ---------------------------------------------------------------------------
# TASK-05：职业 ROI 与三阶段维持压力
# ---------------------------------------------------------------------------
def task05(specs: dict) -> dict:
    p, b, tm = specs["professions"], specs["buildings"], specs["trade_market"]
    by = {x["id"]: x for x in b["buildings"]}
    sell = {g["id"]: float(g["base_price"]) for g in tm["trade_goods"]}
    sell["gold"] = 1.0
    buy = {k: v * 3.5 for k, v in sell.items()}
    prof = {x["id"]: x for x in p["professions"]}
    train = defaultdict(dict)
    for x in p["training_costs"]:
        train[x["profession_id"]][x["resource_id"]] = x["total_amount"]
    upk = defaultdict(dict)
    for x in p["upkeeps"]:
        upk[x["profession_id"]][x["resource_id"]] = x["daily_amount"]

    # 岗位替换类 ROI：增量 = 单岗产出 ×(倍数-1)，维持增量 = 该职业日耗 - 居民日耗
    slots = {"farmer": ("paddy", 2.0), "agronomist": ("paddy", 2.5), "lumberjack": ("lumber_camp", 1.5),
             "master_lumberjack": ("sawmill", 2.5), "fisherman": ("fishery", 2.0)}
    roi_rows = []
    for pid, (bid, mult) in slots.items():
        x = by[bid]
        out_gold = sum(sell.get(k, 0.0) * v for k, v in (x.get("sec_out") or {}).items())
        per_slot = out_gold / max(1, x["pop"])
        delta_day = per_slot * (mult - 1) * 2.0
        cost_train = sum(sell.get(k, 0.0) * v for k, v in train[pid].items())
        upk_day = sum(sell.get(k, 0.0) * v for k, v in upk[pid].items())
        base_day = sum(sell.get(k, 0.0) * v for k, v in upk["resident"].items())
        net_day = delta_day - (upk_day - base_day)
        roi_rows.append({
            "profession": prof[pid]["name"], "profession_id": pid, "slot_building": x["name"],
            "efficiency_mult": mult, "delta_gold_per_day": round(delta_day, 4),
            "upkeep_gold_per_day": round(upk_day - base_day, 4),
            "net_gold_per_day": round(net_day, 4),
            "training_cost_gold": round(cost_train, 1),
            "payback_hours": round(cost_train / (net_day / 2.0) / 3600, 2) if net_day > 0 else None,
        })

    # 农学家化肥按市场买价口径（唯一会翻负的岗位）
    fert_buy = upk["agronomist"].get("fertilizer", 0.0) * buy["fertilizer"]
    roi_rows.append({
        "profession": "农学家（化肥按 3.5× 买价）", "profession_id": "agronomist",
        "slot_building": "水稻田", "efficiency_mult": 2.5,
        "delta_gold_per_day": round(by["paddy"]["sec_out"]["food"] * sell["food"] * 1.5 * 2, 4),
        "upkeep_gold_per_day": round(upk["agronomist"].get("food", 0) * sell["food"]
                                     + upk["agronomist"].get("gold", 0) + fert_buy, 4),
        "net_gold_per_day": round(by["paddy"]["sec_out"]["food"] * sell["food"] * 1.5 * 2
                                  - (upk["agronomist"].get("food", 0) * sell["food"]
                                     + upk["agronomist"].get("gold", 0) + fert_buy), 4),
        "training_cost_gold": round(sum(sell.get(k, 0.0) * v for k, v in train["agronomist"].items()), 1),
        "payback_hours": None,
    })

    # 直产类
    direct_rows = []
    for pid in ("teacher", "scientist", "monk", "marx_scholar", "civ_engineer"):
        x = prof[pid]
        direct_rows.append({
            "profession": x["name"], "profession_id": pid, "effect_mode": x["effect_mode"],
            "output_resource": x["effect_resource_id"] or "（光环）",
            "output_per_sec": x["effect_value"], "cap": x["effect_cap"],
            "train_game_days": x["train_game_days"],
            "training_cost": train[pid], "daily_upkeep": upk[pid],
        })

    # 三阶段维持占用：按「硬编制 + 合理科研配比」口径，而非每职业各 10 人的均匀压力
    # 硬编制来源：人口与职业体系策划设计文档 v1.0 第 4 节
    #   水手：小渔船 1 / 小商船 1 / 现代渔船 4
    #   全科：卫生院 5 / 医院 10；专科：医院 5 / 医学中心 20；专家：医学中心 10
    # 科研配比假设：研究院 5 科学家/座、大学 5 教师/座、小学 1 教师/座、中学 2 教师/座
    def hard_staff(bd: dict) -> dict[str, float]:
        st = defaultdict(float)
        st["sailor"] = bd.get("small_boat", 0) * 1 + bd.get("merchant_ship", 0) * 1 + bd.get("modern_boat", 0) * 4
        st["general_doctor"] = bd.get("health_center", 0) * 5 + bd.get("hospital", 0) * 10
        st["specialist_doctor"] = bd.get("hospital", 0) * 5 + bd.get("medical_center", 0) * 20
        st["medical_expert"] = bd.get("medical_center", 0) * 10
        st["teacher"] = bd.get("university", 0) * 5 + bd.get("primary_school", 0) * 1 + bd.get("middle_school", 0) * 2
        st["scientist"] = bd.get("research_inst", 0) * 5
        return {k: v for k, v in st.items() if v > 0}

    pressure_rows = []
    for preset in b["stage_presets"]:
        sw = set(preset.get("switches") or [])
        net = defaultdict(float)
        for bid, c in preset["buildings"].items():
            x = by[bid]
            si, so = (x["switch_mode"]["sec_in"], x["switch_mode"]["sec_out"]) if bid in sw and x.get("switch_mode") \
                else (x.get("sec_in") or {}, x.get("sec_out") or {})
            for k, v in so.items():
                net[k] += v * c
            for k, v in si.items():
                net[k] -= v * c
        staff = hard_staff(preset["buildings"])
        for res in ("food", "gold", "culture", "steel", "wood", "herb", "medicine",
                    "antibiotic", "precision_inst", "fertilizer", "salt"):
            need = sum(upk[pid].get(res, 0.0) * n for pid, n in staff.items()) / 2.0
            if need <= 0:
                continue
            supply = net.get(res, 0.0)
            pressure_rows.append({
                "stage": preset["name"], "resource": res,
                "staff_headcount": round(sum(staff.values()), 0),
                "demand_per_sec": round(need, 4),
                "supply_per_sec": round(supply, 4),
                "occupancy_pct": round(need / supply * 100, 2) if supply > 0 else None,
                "red_flag": bool(supply <= 0 or need / supply > 0.35),
            })

    # 三阶段硬编制明细
    staff_rows = []
    for preset in b["stage_presets"]:
        for pid, n in hard_staff(preset["buildings"]).items():
            staff_rows.append({
                "stage": preset["name"], "profession": prof[pid]["name"], "profession_id": pid,
                "headcount": round(n, 0),
                "gold_per_day": round(upk[pid].get("gold", 0.0) * n, 2),
                "food_per_day": round(upk[pid].get("food", 0.0) * n, 1),
                "wood_per_day": round(upk[pid].get("wood", 0.0) * n, 2),
            })

    write_csv("task05_profession_roi.csv", roi_rows)
    write_csv("task05_profession_direct.csv", direct_rows)
    write_csv("task05_stage_pressure.csv", pressure_rows)
    write_csv("task05_stage_staff.csv", staff_rows)
    return {"slot_roi": roi_rows, "direct_output": direct_rows,
            "stage_pressure": pressure_rows, "stage_staff": staff_rows}


# ---------------------------------------------------------------------------
# TASK-06：物流留存率与反套利
# ---------------------------------------------------------------------------
def task06(specs: dict) -> dict:
    w, b, tm = specs["world_map"], specs["buildings"], specs["trade_market"]
    pm = {p["id"]: float(p["value"]) for p in w["world_map_params"]}
    by = {x["id"]: x for x in b["buildings"]}
    sell = {g["id"]: float(g["base_price"]) for g in tm["trade_goods"]}
    K = 3.5

    # 跳数 → 中位大圆距离（130 节点全对 Dijkstra 抽样实测）
    hop_distance = {1: 25.0, 2: 99.2, 3: 135.3, 5: 233.1, 8: 359.7, 12: 517.9, 15: 590.8}
    base_loss = pm["convoy_daily_loss_main_road"]
    speed = pm["convoy_base_speed_per_day"]
    war = pm["convoy_under_attack_loss_mult"]
    cap = pm["convoy_loss_reduction_cap"]
    tech = (pm["convoy_tech_guild_loss_reduce"] + pm["convoy_tech_ops_loss_reduce"]
            + pm["convoy_tech_dispatch_loss_reduce"])

    retention_rows = []
    for tier in w["logistics_tiers"]:
        for tech_on in (False, True):
            for wartime in (False, True):
                red = min(cap, tier["loss_reduce_ratio"] + (tech if tech_on else 0.0))
                loss = base_loss * (1 - red) * (war if wartime else 1.0)
                spd = speed * (1 + tier["speed_bonus_ratio"])
                row = {"logistics_tier": tier["id"], "tier_name": tier["name"],
                       "tech_unlocked": tech_on, "wartime": wartime,
                       "loss_per_day_pct": round(loss * 100, 2), "speed_per_day": round(spd, 2)}
                for hop, dist in hop_distance.items():
                    days = dist / spd
                    ret = (1 - loss) ** days
                    row[f"retention_{hop}hop_pct"] = round(ret * 100, 1)
                    row[f"breakeven_pressure_{hop}hop_pct"] = round((1 / ret - 1) * 100, 0)
                retention_rows.append(row)

    arbitrage_rows = []
    bad = 0
    for x in b["buildings"]:
        si, so = x.get("sec_in") or {}, x.get("sec_out") or {}
        if not si or not so:
            continue
        if not (all(k == "gold" or k in sell for k in si) and all(k == "gold" or k in sell for k in so)):
            continue
        in_gold = sum(v * (1.0 if k == "gold" else sell[k] * K) for k, v in si.items())
        out_gold = sum(v * (1.0 if k == "gold" else sell[k]) for k, v in so.items())
        ratio = out_gold / in_gold if in_gold else 0.0
        if out_gold >= in_gold:
            bad += 1
        arbitrage_rows.append({"building_id": x["id"], "name": x["name"],
                               "buy_cost_gold": round(in_gold, 3), "sell_revenue_gold": round(out_gold, 3),
                               "ratio": round(ratio, 4), "violation": out_gold >= in_gold})

    # 市场深度冲击：三阶段可售盈余打穿深度的游戏日
    depth = {g["id"]: int(g["market_depth"]) for g in tm["trade_goods"]}
    half_life = {g["id"]: int(g["pressure_half_life_days"]) for g in tm["trade_goods"]}
    shock_rows = []
    for preset in b["stage_presets"]:
        sw = set(preset.get("switches") or [])
        net = defaultdict(float)
        for bid, c in preset["buildings"].items():
            x = by[bid]
            si, so = (x["switch_mode"]["sec_in"], x["switch_mode"]["sec_out"]) if bid in sw and x.get("switch_mode") \
                else (x.get("sec_in") or {}, x.get("sec_out") or {})
            for k, v in so.items():
                net[k] += v * c
            for k, v in si.items():
                net[k] -= v * c
        for gid in ("food", "steel", "wood", "coal", "iron", "cement"):
            if net.get(gid, 0) <= 0:
                continue
            per_day = net[gid] * 2
            shock_rows.append({
                "stage": preset["name"], "resource": gid,
                "surplus_per_game_day": round(per_day, 1), "market_depth": depth[gid],
                "days_to_saturate": round(depth[gid] / per_day, 2),
                "real_seconds_to_saturate": round(depth[gid] / per_day * 2, 1),
                "pressure_half_life_days": half_life[gid],
            })

    write_csv("task06_logistics_retention.csv", retention_rows)
    write_csv("task06_arbitrage_rescan.csv", arbitrage_rows)
    write_csv("task06_market_depth_shock.csv", shock_rows)
    return {"retention_matrix": retention_rows, "arbitrage_rescan": arbitrage_rows,
            "arbitrage_violations": bad, "market_depth_shock": shock_rows}


# ---------------------------------------------------------------------------
# TASK-07：声望 300h 供需账本
# ---------------------------------------------------------------------------
def task07(specs: dict) -> dict:
    f, a = specs["faction_status"], specs["one_time_actions"]
    pm = {p["id"]: p["value"] for p in f["faction_params"]}
    soft = float(pm["prestige_expedition_annual_soft_cap"])
    years_300h = 300 * 4.5
    acts = {x["code"]: x for x in f["prestige_actions"]}

    # 四类流派的收入结构按「实际可触发次数」估算，而非理论软池上限
    flows = [
        {"flow": "① 纯种田繁荣+一次性行动", "battles_300h": 0, "grade_mean": 0.0, "counties": 2,
         "prefectures": 0, "prosperity_tiers": 6, "persuasion": 0, "hegemony": 0, "orthodoxy": 10},
        {"flow": "② 常规征服流", "battles_300h": 35, "grade_mean": 2.0, "counties": 8,
         "prefectures": 1, "prosperity_tiers": 6, "persuasion": 2, "hegemony": 1, "orthodoxy": 0},
        {"flow": "③ 声望劝降流", "battles_300h": 12, "grade_mean": 1.6, "counties": 10,
         "prefectures": 2, "prosperity_tiers": 5, "persuasion": 10, "hegemony": 1, "orthodoxy": 0},
        {"flow": "④ 王朝正统+颜色革命", "battles_300h": 8, "grade_mean": 1.2, "counties": 3,
         "prefectures": 0, "prosperity_tiers": 7, "persuasion": 1, "hegemony": 0, "orthodoxy": 10},
    ]
    ledger_rows = []
    for fl in flows:
        gain_battle = min(fl["battles_300h"] * fl["grade_mean"], years_300h * soft)
        gain_promo = (fl["counties"] * acts["PROMOTION_COUNTY"]["base_amount"]
                      + fl["prefectures"] * acts["PROMOTION_PREFECTURE"]["base_amount"])
        gain_prosperity = fl["prosperity_tiers"] * acts["PROSPERITY_MILESTONE"]["base_amount"]
        gain_orthodoxy = fl["orthodoxy"]
        spend = (fl["persuasion"] * acts["PERSUASION"]["base_amount"]
                 + fl["hegemony"] * acts["HEGEMONY"]["base_amount"])
        tech_spend = 25.0 + 60.0  # T5 + T6 声望科技
        total_in = gain_battle + gain_promo + gain_prosperity + gain_orthodoxy
        row = {
            "flow": fl["flow"],
            "gain_battle": round(gain_battle, 1), "gain_promotion": round(gain_promo, 1),
            "gain_prosperity": round(gain_prosperity, 1), "gain_orthodoxy": round(gain_orthodoxy, 1),
            "total_income": round(total_in, 1),
            "spend_diplomacy": round(spend, 1), "spend_tech_t5_t6": tech_spend,
            "net_before_tech": round(total_in - spend, 1),
            "net_after_tech": round(total_in - spend - tech_spend, 1),
        }
        for h in (50, 100, 150, 200, 300):
            row[f"net_at_{h}h"] = round((total_in - spend - tech_spend) * h / 300, 1)
        ledger_rows.append(row)

    ceiling = {
        "years_in_300h": years_300h,
        "expedition_soft_cap_per_year": soft,
        "expedition_theoretical_ceiling": round(years_300h * soft, 1),
        "promotion_ceiling": 26 * acts["PROMOTION_COUNTY"]["base_amount"]
                             + 5 * acts["PROMOTION_PREFECTURE"]["base_amount"],
        "prosperity_ceiling": 10 * acts["PROSPERITY_MILESTONE"]["base_amount"],
        "orthodoxy_ceiling": float(pm["prestige_orthodoxy_good_gov_cap"]),
        "event_single_cap": float(pm["prestige_event_single_max_abs"]),
        "tech_spend_total": 85.0,
        "note": "理论软池上限（10,800）远大于 300h 内实际可打的仗数，真实约束是出兵次数而非软池",
    }

    write_csv("task07_prestige_ledger.csv", ledger_rows)
    return {"flows": ledger_rows, "ceiling": ceiling}


# ---------------------------------------------------------------------------
# TASK-08：结算性能基准
# ---------------------------------------------------------------------------
def task08(specs: dict) -> dict:
    b = specs["buildings"]
    by = {x["id"]: x for x in b["buildings"]}
    late = b["stage_presets"][-1]
    sw = set(late.get("switches") or [])

    def settle() -> dict:
        net = defaultdict(float)
        for bid, c in late["buildings"].items():
            x = by[bid]
            si, so = (x["switch_mode"]["sec_in"], x["switch_mode"]["sec_out"]) if bid in sw and x.get("switch_mode") \
                else (x.get("sec_in") or {}, x.get("sec_out") or {})
            for k, v in so.items():
                net[k] += v * c
            for k, v in si.items():
                net[k] -= v * c
        return net

    N = 5000
    t0 = time.perf_counter()
    for _ in range(N):
        settle()
    per_city = (time.perf_counter() - t0) / N

    rows = []
    for hours in (1, 8, 24):
        days = hours * 1800  # 1 真实小时 = 1800 游戏日
        row = {"offline_real_hours": hours, "game_days": days,
               "full_tick_seconds": round(per_city * 130 * days, 2)}
        for lod in (30, 60, 200):
            row[f"lod_{lod}d_seconds"] = round(per_city * 130 * days / lod, 3)
        rows.append(row)

    base = {
        "single_city_settle_us": round(per_city * 1e6, 2),
        "single_city_buildings": int(sum(late["buildings"].values())),
        "cities_130_per_day_ms": round(per_city * 130 * 1000, 3),
        "offline_matrix": rows,
        "note": "纯 Python 参考实现；TypeScript 运行时通常快 2~5×，此处为悲观上界",
    }
    write_csv("task08_perf_baseline.csv", rows)
    return base


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def write_csv(name: str, rows: list[dict]) -> None:
    if not rows:
        return
    TABLES.mkdir(parents=True, exist_ok=True)
    keys: list[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with (TABLES / name).open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in keys})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261231)
    ap.add_argument("--battles", type=int, default=2000)
    ap.add_argument("--skip-battle", action="store_true")
    args = ap.parse_args()

    specs, snaps = load_inputs()
    print(f"seed={args.seed} battles_per_scenario={args.battles}")
    print(f"输入快照: 资源 {len(specs['resources']['resources'])} / 建筑 {len(specs['buildings']['buildings'])} / "
          f"职业 {len(specs['professions']['professions'])} / 领地 {len(specs['territory_hierarchy']['territories'])} / "
          f"兵种 {len(specs['units']['units'])} / 科技 {len(specs['tech_tree']['techs'])} / "
          f"行动 {len(specs['one_time_actions']['actions'])}")

    result = {
        "task_id": "TASK-01~08",
        "generated_at": "2026-12-31T18:00:00+08:00",
        "seed": args.seed,
        "sample_size": args.battles,
        "source_snapshots": snaps,
        "object_counts": {
            "resources": len(specs["resources"]["resources"]),
            "buildings": len(specs["buildings"]["buildings"]),
            "professions": len(specs["professions"]["professions"]),
            "territories": len(specs["territory_hierarchy"]["territories"]),
            "units": len(specs["units"]["units"]),
            "techs": len(specs["tech_tree"]["techs"]),
            "actions": len(specs["one_time_actions"]["actions"]),
            "trade_goods": len(specs["trade_market"]["trade_goods"]),
            "world_nodes": len(specs["world_map"]["nodes"]),
        },
        "assumptions": [
            "1 游戏日 = 2 真实秒；建筑产耗按真实秒，职业日耗按游戏日（折算 ÷2）",
            "战斗按技术文档 v2.2 公式层离散推演，尚未接入 Battle Runtime",
            "未模拟弹药库存上限、伤员转化、军官主动技能、士气状态机与后勤拥堵",
            "多城模型按单城产速线性加总，未计入吞并战损、拥堵与污染",
            "政策 109 条仍为 Markdown 表格摘录，未进入产速乘区",
            "僧侣兵为假想单位（攻 10 / 周期 2 / 血 200），仅用于验证量纲与克制方向",
            "回本曲线按基准卖价折算，未叠加市场压力滑点与贸易效率折扣",
        ],
    }

    print("TASK-01 ...")
    result["task01"] = task01(specs)
    print("TASK-02 ...")
    result["task02"] = task02(specs)
    print("TASK-03 ...")
    result["task03"] = task03(specs)
    print("TASK-05 ...")
    result["task05"] = task05(specs)
    print("TASK-06 ...")
    result["task06"] = task06(specs)
    print("TASK-07 ...")
    result["task07"] = task07(specs)
    print("TASK-08 ...")
    result["task08"] = task08(specs)
    if not args.skip_battle:
        print("TASK-04（Monte Carlo，较慢）...")
        result["task04"] = task04(specs, args.seed, args.battles)

    METRICS.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {METRICS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
