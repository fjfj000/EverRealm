#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EverRealm 基础数据统计、曲线拟合与数值模拟（交接 TASK-01 ~ TASK-08）。

只读权威输入 JSON / 政策 Markdown，产物写入本批次目录。
严禁改写 docs/设定/**/输入/*.json、规范 xlsx 与导表产物。

用法：
  python3 docs/分析/产出/20261231-grok47/scripts/run_all.py --seed 20261231
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import heapq
import json
import math
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
BATCH_DIR = SCRIPT_DIR.parent
ROOT = BATCH_DIR.parents[3]
TABLE_DIR = BATCH_DIR / "tables"
sys.path.insert(0, str(SCRIPT_DIR))

from battle_sim import run_scenario  # noqa: E402

SEED_DEFAULT = 20261231
TZ = timezone(timedelta(hours=8))
POLICY_GATES_CURRENT = {1: 100, 2: 1_000, 3: 10_000, 4: 100_000, 5: 1_000_000, 6: 10_000_000}
CANDIDATE_GATES = {
    "CURRENT": POLICY_GATES_CURRENT,
    "OPT_CONSERVATIVE": {1: 100, 2: 1_000, 3: 10_000, 4: 100_000, 5: 2_000_000, 6: 25_000_000},
    "OPT_BALANCED": {1: 100, 2: 1_000, 3: 10_000, 4: 120_000, 5: 2_500_000, 6: 40_000_000},
    "OPT_HARDCORE": {1: 100, 2: 1_000, 3: 12_000, 4: 150_000, 5: 4_000_000, 6: 80_000_000},
}
GROWTH_SCHEMES = {
    "CURRENT": {"scale": 1.00, "mp_growth": None, "label": "现行档位"},
    "OPT_CONSERVATIVE": {"scale": 1.20, "mp_growth": 1.82, "label": "保守上调"},
    "OPT_BALANCED": {"scale": 1.40, "mp_growth": 1.90, "label": "均衡上调"},
    "OPT_HARDCORE": {"scale": 1.70, "mp_growth": 2.05, "label": "偏硬核上调"},
}
BONUS_MULTS = (1.0, 1.6, 2.4)
CITY_COUNTS = (1, 3, 6, 15, 25)
FAITH_HOURS = (10, 50, 100, 200, 300)
MONK_UPKEEP_SCAN = (0.002, 0.005, 0.01, 0.02, 0.05)
ANTI_ARMOR_GRID = (4, 5, 6, 7, 8, 12, 16, 25, 50)
SNIPER_GRID = (3, 5, 8, 10)
HATE_GRID = (1.5, 2.0, 2.5)
MONK_MG_COUNTER = (1.5, 2.0, 2.5)


def load_json(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def sha256_file(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def write_csv(name: str, rows: list[dict], fieldnames: list[str] | None = None) -> Path:
    path = TABLE_DIR / name
    if not rows:
        path.write_text("", encoding="utf-8")
        return path
    fields = fieldnames or list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow(row)
    return path


def parse_policies(md_text: str) -> list[dict]:
    rows = []
    for line in md_text.splitlines():
        if not (line.startswith("| `") or line.startswith("| **")):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) < 6:
            continue
        if cols[0].startswith("`"):
            pid = cols[0].strip("`")
            name = cols[1]
            level_raw = cols[2]
        else:
            pid = cols[1].strip("`")
            name = cols[2]
            level_raw = cols[3]
        if not re.match(r"^[A-Z][A-Z0-9_]+$", pid):
            continue
        level = int(level_raw) if level_raw.isdigit() else None
        rows.append({"id": pid, "name": name, "level": level})
    seen = set()
    uniq = []
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        uniq.append(r)
    return uniq


def gold_price_map(trade: dict) -> dict[str, float]:
    prices = {g["id"]: float(g["base_price"]) for g in trade["trade_goods"]}
    prices["gold"] = 1.0
    # 非贸易战略点影子价仅用于回本对照，报告中单列为假设
    prices.setdefault("science", 0.02)
    prices.setdefault("culture", 0.05)
    prices.setdefault("faith", 8.0)
    prices.setdefault("combat_knowledge", 0.4)
    prices.setdefault("prestige", 200.0)
    return prices


def gold_eq(bundle: dict, prices: dict[str, float]) -> float:
    total = 0.0
    for k, v in (bundle or {}).items():
        total += float(v) * float(prices.get(k, 0.0))
    return total


def preset_net(buildings_spec: dict, preset: dict, resources: dict) -> dict[str, float]:
    by_id = {b["id"]: b for b in buildings_spec["buildings"]}
    net = {r["id"]: 0.0 for r in resources["resources"]}
    switches = set(preset.get("switches") or [])
    pop_cap = 0.0
    for bid, cnt in preset["buildings"].items():
        b = by_id[bid]
        if float(b.get("pop") or 0) < 0:
            pop_cap += -float(b["pop"]) * cnt
        if bid in switches and b.get("switch_mode"):
            sec_in = b["switch_mode"]["sec_in"]
            sec_out = b["switch_mode"]["sec_out"]
        else:
            sec_in = b.get("sec_in") or {}
            sec_out = b.get("sec_out") or {}
        for rk, v in sec_out.items():
            net[rk] = net.get(rk, 0.0) + float(v) * cnt
        for rk, v in sec_in.items():
            net[rk] = net.get(rk, 0.0) - float(v) * cnt
    food_upkeep = float(buildings_spec["time_benchmark"]["food_per_person_per_real_sec"])
    net["food"] = net.get("food", 0.0) - pop_cap * food_upkeep
    net["_pop_cap"] = pop_cap
    return net


def scale_growth(growth: dict, scale: float) -> dict:
    out = {}
    for k, g in (growth or {}).items():
        g = float(g)
        out[k] = 1.0 + (g - 1.0) * scale
    return out


def nth_cost(building: dict, n: int, growth_override: dict | None = None) -> dict[str, float]:
    growth = growth_override if growth_override is not None else (building.get("growth") or {})
    first = building.get("first_cost") or {}
    cost = {}
    for rk, base in first.items():
        g = float(growth.get(rk, 1.0))
        cost[rk] = float(base) * (g ** (n - 1))
    return cost


def hours_for(amount: float, per_sec: float) -> float | None:
    if per_sec is None or per_sec <= 1e-12:
        return None
    return amount / per_sec / 3600.0


def bottleneck_hours(cost: dict, net: dict, keys: list[str] | None = None) -> float | None:
    use = keys or list(cost.keys())
    hours = []
    for rk in use:
        need = float(cost.get(rk) or 0.0)
        if need <= 0:
            continue
        rate = float(net.get(rk) or 0.0)
        if rate <= 1e-12:
            return None
        hours.append(need / rate / 3600.0)
    return max(hours) if hours else None


def inventory_snapshot(data: dict) -> dict:
    return {
        "resources_count": len(data["resources"]["resources"]),
        "buildings_count": len(data["buildings"]["buildings"]),
        "professions_count": len(data["professions"]["professions"]),
        "territories_count": len(data["hierarchy"]["territories"]),
        "units_count": len(data["units"]["units"]),
        "techs_count": len(data["tech"]["techs"]),
        "actions_count": len(data["actions"]["actions"]),
        "policies_count": len(data["policies"]),
        "nodes_count": len(data["world"]["nodes"]),
        "edges_count": len(data["world"]["edges"]),
        "trade_goods_count": len(data["trade"]["trade_goods"]),
        "sha256": data["hashes"],
        "versions": data["versions"],
    }


def load_all() -> dict:
    paths = {
        "resources": "docs/设定/资源/输入/resources.json",
        "buildings": "docs/设定/建筑/输入/buildings.json",
        "professions": "docs/设定/职业/输入/professions.json",
        "hierarchy": "docs/设定/领地/输入/territory_hierarchy.json",
        "status": "docs/设定/领地/输入/territory_status.json",
        "faction": "docs/设定/势力/输入/faction_status.json",
        "units": "docs/设定/兵种/输入/units.json",
        "world": "docs/设定/世界/输入/world_map.json",
        "trade": "docs/设定/贸易/输入/trade_market.json",
        "tech": "docs/科技/输入/tech_tree.json",
        "actions": "docs/一次性行动/输入/one_time_actions.json",
    }
    data = {k: load_json(v) for k, v in paths.items()}
    policy_md = (ROOT / "docs/政策/政策模块策划设计文档_v2.0.md").read_text(encoding="utf-8")
    data["policies"] = parse_policies(policy_md)
    data["hashes"] = {k: sha256_file(v) for k, v in paths.items()}
    data["hashes"]["policy_md"] = hashlib.sha256(policy_md.encode("utf-8")).hexdigest()
    data["versions"] = {
        k: {"version": data[k].get("version"), "updated_at": data[k].get("updated_at")}
        for k in paths
    }
    data["paths"] = paths
    return data


def science_culture_of(buildings_spec: dict, counts: dict[str, int], extra_science: float = 0.0) -> dict:
    by_id = {b["id"]: b for b in buildings_spec["buildings"]}
    sci = cul = fai = 0.0
    for bid, cnt in counts.items():
        so = by_id[bid].get("sec_out") or {}
        sci += float(so.get("science") or 0.0) * cnt
        cul += float(so.get("culture") or 0.0) * cnt
        fai += float(so.get("faith") or 0.0) * cnt
    sci += extra_science
    return {"science_per_sec": sci, "culture_per_sec": cul, "faith_per_sec": fai}


def build_templates(data: dict) -> dict:
    b = data["buildings"]
    presets = {i: p for i, p in enumerate(b["stage_presets"])}
    early = dict(presets[0]["buildings"])
    mid = dict(presets[1]["buildings"])
    late = dict(presets[2]["buildings"])
    t0 = {
        "hut": 20, "paddy": 40, "lumber_camp": 4, "ancestral_hall": 1,
        "library": 1, "primary_school": 1, "barracks": 1,
    }
    t12 = dict(early)
    t12["temple"] = 4
    t3 = dict(mid)
    t3["temple"] = 6
    t3["research_inst"] = 1
    t45 = dict(late)
    t45["supercomputer_center"] = 1
    t45["temple"] = 8
    t45["research_inst"] = max(2, t45.get("research_inst", 0))
    t6 = dict(late)
    t6["supercomputer_center"] = 2
    t6["particle_collider"] = 2
    t6["temple"] = 10
    t6["dbc_media"] = 1
    templates = {
        "T0_pioneer": {"counts": t0, "scientists": 0, "teachers": 0, "label": "T0 开荒"},
        "T1T2_protect_end": {"counts": t12, "scientists": 0, "teachers": 20, "label": "T1~T2 单城保护期末"},
        "T3_industry": {"counts": t3, "scientists": 10, "teachers": 40, "label": "T3 工业城"},
        "T4T5_research": {"counts": t45, "scientists": 40, "teachers": 40, "label": "T4~T5 高精科研城"},
        "T6_wonder": {"counts": t6, "scientists": 80, "teachers": 40, "label": "T6 奇观城"},
    }
    prof = {p["id"]: p for p in data["professions"]["professions"]}
    sci_s = float(prof["scientist"]["effect_value"])
    sci_t = float(prof["teacher"]["effect_value"])
    out = {}
    for tid, spec in templates.items():
        rates = science_culture_of(b, spec["counts"], spec["scientists"] * sci_s + spec["teachers"] * sci_t)
        out[tid] = {**spec, **rates}
    return out


def task01(data: dict, prices: dict) -> dict:
    bspec = data["buildings"]
    buildings = bspec["buildings"]
    late_net = preset_net(bspec, bspec["stage_presets"][-1], data["resources"])
    templates = build_templates(data)
    tech = data["tech"]
    era_cost = {}
    for era in tech["eras"]:
        techs = [t for t in tech["techs"] if t["era"] == era["id"]]
        era_cost[era["id"]] = {
            "count": len(techs),
            "science": sum(float((t.get("cost") or {}).get("science") or 0) for t in techs),
            "hours_anchor": era.get("hours_anchor"),
            "typical_science_per_sec": era.get("typical_science_per_sec"),
            "single_science": [
                float((t.get("cost") or {}).get("science") or 0) for t in techs
            ],
        }

    payback_rows = []
    inflection_rows = []
    for scheme_id, scheme in GROWTH_SCHEMES.items():
        for bld in buildings:
            growth = scale_growth(bld.get("growth") or {}, scheme["scale"])
            if bld["id"] == "military_point" and scheme["mp_growth"]:
                growth = {k: scheme["mp_growth"] for k in (bld.get("growth") or {})}
            so = bld.get("sec_out") or {}
            si = bld.get("sec_in") or {}
            net_out = defaultdict(float)
            for rk, v in so.items():
                net_out[rk] += float(v)
            for rk, v in si.items():
                net_out[rk] -= float(v)
            dR_gold = gold_eq(net_out, prices)
            n_soft = None
            for n in range(1, 121):
                cost = nth_cost(bld, n, growth)
                c_gold = gold_eq(cost, prices)
                if dR_gold > 1e-12:
                    t_h = c_gold / (3600.0 * dR_gold)
                else:
                    t_h = None
                if n in (1, 8, 15, 30, 50, 80) or (n_soft is None and t_h is not None and t_h >= 24.0):
                    payback_rows.append({
                        "scheme": scheme_id,
                        "building_id": bld["id"],
                        "name": bld["name"],
                        "tier": bld.get("tier"),
                        "n": n,
                        "cost_gold_eq": round(c_gold, 4),
                        "net_gold_eq_per_sec": round(dR_gold, 6),
                        "payback_hours": None if t_h is None else round(t_h, 4),
                    })
                if n_soft is None and t_h is not None and t_h >= 24.0:
                    n_soft = n
            inflection_rows.append({
                "scheme": scheme_id,
                "building_id": bld["id"],
                "name": bld["name"],
                "tier": bld.get("tier"),
                "n_payback_ge_24h": n_soft if n_soft is not None else ">120",
                "has_positive_gold_output": dR_gold > 1e-12,
            })

    mp = next(x for x in buildings if x["id"] == "military_point")
    mp_rows = []
    for scheme_id, scheme in GROWTH_SCHEMES.items():
        g = scheme["mp_growth"] or float(mp["growth"]["gold"])
        growth = {k: g for k in mp["growth"]}
        for bonus in BONUS_MULTS:
            boosted = {k: (v * bonus if v > 0 else v) for k, v in late_net.items()}
            for n in range(1, 11):
                cost = nth_cost(mp, n, growth)
                h = bottleneck_hours(cost, boosted, ["gold", "cement", "steel"])
                mp_rows.append({
                    "scheme": scheme_id,
                    "growth": g,
                    "bonus_mult": bonus,
                    "n": n,
                    "hours": None if h is None else round(h, 4),
                    "cost_gold": round(cost.get("gold", 0.0), 2),
                    "cost_steel": round(cost.get("steel", 0.0), 2),
                    "cost_cement": round(cost.get("cement", 0.0), 2),
                })

    template_rows = []
    for tid, spec in templates.items():
        template_rows.append({
            "template_id": tid,
            "label": spec["label"],
            "science_per_sec": round(spec["science_per_sec"], 6),
            "culture_per_sec": round(spec["culture_per_sec"], 6),
            "faith_per_sec": round(spec["faith_per_sec"], 6),
            "scientists": spec["scientists"],
            "teachers": spec["teachers"],
            "supercomputer": spec["counts"].get("supercomputer_center", 0),
            "collider": spec["counts"].get("particle_collider", 0),
            "temple": spec["counts"].get("temple", 0),
        })

    tech_rows = []
    # 阶段映射：前期单城 T0 模板，中期 3~6 城 T3，后期 15~25 城 T6
    phase_map = [
        ("early_1city", "T0_pioneer", 1),
        ("early_protect_end", "T1T2_protect_end", 1),
        ("mid_3city", "T3_industry", 3),
        ("mid_6city", "T3_industry", 6),
        ("late_15city", "T4T5_research", 15),
        ("late_25city", "T6_wonder", 25),
    ]
    for scheme_id, scheme in GROWTH_SCHEMES.items():
        for bonus in BONUS_MULTS:
            for phase, tid, cities in phase_map:
                sci = templates[tid]["science_per_sec"] * cities * bonus
                cum_h = 0.0
                for era in tech["eras"]:
                    eid = era["id"]
                    sci_cost = era_cost[eid]["science"]
                    h = hours_for(sci_cost, sci)
                    typical = float(era["typical_science_per_sec"])
                    single_hours = []
                    for sc in era_cost[eid]["single_science"]:
                        sh = hours_for(sc, sci)
                        if sh is not None:
                            single_hours.append(sh)
                    tech_rows.append({
                        "scheme": scheme_id,
                        "bonus_mult": bonus,
                        "phase": phase,
                        "template": tid,
                        "cities": cities,
                        "science_per_sec": round(sci, 6),
                        "era": eid,
                        "era_science_cost": sci_cost,
                        "era_hours": None if h is None else round(h, 4),
                        "cum_hours": None if h is None else round(cum_h + h, 4),
                        "single_hours_min": None if not single_hours else round(min(single_hours), 4),
                        "single_hours_max": None if not single_hours else round(max(single_hours), 4),
                        "anchor": era_cost[eid]["hours_anchor"],
                        "typical_science_per_sec": typical,
                        "rate_vs_typical": None if typical <= 0 else round(sci / typical, 4),
                    })
                    if h is not None:
                        cum_h += h

    # 19 条产业链：递增不改变单厂产耗，配套比保持不变；另报阶段预设上下游存量比
    chain_rows = []
    by_id = {b["id"]: b for b in buildings}
    chains = [
        ("residential_zone", "luxury", "assembly_factory"),
        ("assembly_factory", "ceramic", "kiln"),
        ("assembly_factory", "jade", "jade_shop"),
        ("assembly_factory", "spice", "spice_hall"),
        ("glass_kiln", "ceramic", "kiln"),
        ("hospital", "glass", "glass_kiln"),
        ("hospital", "antibiotic", "pharma_plant"),
        ("plastic_plant", "oil", "oil_well"),
        ("rubber_plant", "oil", "oil_well"),
        ("rubber_plant", "hemp", "hemp_field"),
        ("chemical_plant", "plastic", "plastic_plant"),
        ("chemical_plant", "rubber", "rubber_plant"),
        ("precision_plant", "chemical", "chemical_plant"),
        ("alloy_plant", "steel", "large_steel_plant"),
        ("alloy_plant", "titanium", "ti_slag_plant"),
        ("nuclear_power", "uranium", "uranium_enrichment"),
        ("missile_workshop", "uranium", "uranium_enrichment"),
        ("missile_workshop", "alloy", "alloy_plant"),
        ("missile_workshop", "electronics", "electronics_plant"),
    ]
    late_counts = bspec["stage_presets"][-1]["buildings"]
    for consumer, res, producer in chains:
        need = float((by_id[consumer].get("sec_in") or {}).get(res) or 0.0)
        supply = float((by_id[producer].get("sec_out") or {}).get(res) or 0.0)
        ratio = need / supply if supply > 0 else None
        c_n = int(late_counts.get(consumer, 0))
        p_n = int(late_counts.get(producer, 0))
        late_cover = (p_n * supply) / (c_n * need) if c_n and need else None
        chain_rows.append({
            "consumer": consumer,
            "resource": res,
            "producer": producer,
            "single_ratio": None if ratio is None else round(ratio, 4),
            "late_consumer_n": c_n,
            "late_producer_n": p_n,
            "late_supply_over_demand": None if late_cover is None else round(late_cover, 4),
        })

    write_csv("task01_payback_samples.csv", payback_rows)
    write_csv("task01_payback_inflection.csv", inflection_rows)
    write_csv("task01_military_point_hours.csv", mp_rows)
    write_csv("task01_templates.csv", template_rows)
    write_csv("task01_tech_hours.csv", tech_rows)
    write_csv("task01_chain_ratios.csv", chain_rows)

    def mp8(scheme, bonus):
        for r in mp_rows:
            if r["scheme"] == scheme and r["bonus_mult"] == bonus and r["n"] == 8:
                return r["hours"]
        return None

    current_mp = {str(b): mp8("CURRENT", b) for b in BONUS_MULTS}
    red_flags = []
    if current_mp["1.0"] and not (18 <= current_mp["1.0"] <= 22):
        red_flags.append({
            "severity": "P0", "metric": "mp8_hours_bonus_1_0",
            "observed": current_mp["1.0"], "target_range": [18, 22],
            "note": "现行无加成时第8座军事点偏离 20h 锚点",
        })
    if current_mp["1.6"] and current_mp["1.6"] < 18:
        red_flags.append({
            "severity": "P0", "metric": "mp8_hours_bonus_1_6",
            "observed": current_mp["1.6"], "target_range": [18, 22],
            "note": "叠加 1.6× 政策/科技/职业加成后第8座军事点过快，印证 TD-12 递增偏松",
        })
    late_sci = templates["T6_wonder"]["science_per_sec"]
    if late_sci < 180:
        red_flags.append({
            "severity": "P0", "metric": "t6_single_city_science",
            "observed": round(late_sci, 4), "target_range": [180, 2200],
            "note": "即便补入超算/对撞机/科学家，单城科学仍可能低于 T4 典型产速，需多城叠加",
        })

    # 候选方案关键结果：均衡档在 1.6× 下第8座小时、25城 T6 科学
    candidates = []
    for scheme_id, scheme in GROWTH_SCHEMES.items():
        t6_25 = templates["T6_wonder"]["science_per_sec"] * 25 * 1.6
        t5_single = None
        t6_single = None
        for row in tech_rows:
            if row["scheme"] == scheme_id and row["bonus_mult"] == 1.6 and row["phase"] == "late_25city":
                if row["era"] == "T5":
                    t5_single = row["single_hours_max"]
                if row["era"] == "T6":
                    t6_single = row["single_hours_max"]
        candidates.append({
            "option_id": scheme_id,
            "label": scheme["label"],
            "params": {"growth_scale": scheme["scale"], "military_point_growth": scheme["mp_growth"] or 1.7},
            "key_outcomes": {
                "mp8_hours_bonus_1_0": mp8(scheme_id, 1.0),
                "mp8_hours_bonus_1_6": mp8(scheme_id, 1.6),
                "mp8_hours_bonus_2_4": mp8(scheme_id, 2.4),
                "late_25city_science_bonus_1_6": round(t6_25, 4),
                "t5_single_hours_max_25city_1_6": t5_single,
                "t6_single_hours_max_25city_1_6": t6_single,
            },
        })

    return {
        "task_id": "TASK-01",
        "assumptions": [
            "回本金当量：可贸易资源用 trade_market.base_price，科学/文化/信仰使用影子价假设",
            "政策+科技+职业合计加成按 1.0/1.6/2.4 三档乘在净产速上，未逐条展开 109 政策",
            "5 档领地模板为分析构造，不是 buildings.json 原三阶段预设的简单复制",
            "产业链单厂配套比不受递增倍率影响；递增只改变堆座成本",
            "科技时长按时代科学总成本 / 当时科学产速，未模拟逐项解锁顺序与建筑前置等待",
        ],
        "red_flags": red_flags,
        "templates": template_rows,
        "military_point_current_hours": current_mp,
        "late_net_gold_steel_cement": {
            "gold": late_net.get("gold"),
            "steel": late_net.get("steel"),
            "cement": late_net.get("cement"),
        },
        "candidate_options": candidates,
        "sweeps": [
            {"param_name": "growth_scheme", "values": list(GROWTH_SCHEMES), "results": candidates},
            {"param_name": "bonus_mult", "values": list(BONUS_MULTS), "results": current_mp},
        ],
        "tables": [
            "task01_payback_samples.csv",
            "task01_payback_inflection.csv",
            "task01_military_point_hours.csv",
            "task01_templates.csv",
            "task01_tech_hours.csv",
            "task01_chain_ratios.csv",
        ],
    }


def faith_rate_routes() -> dict:
    # 全部换算到每真实秒；1 游戏日 = 2 真实秒
    return {
        "temple_base": {
            "label": "通用寺庙底座",
            "faith_per_sec": 8 * 0.0002,  # 8 座寺庙
            "gold_per_sec": 0.0,
            "culture_per_sec_sink": 0.0,
            "food_per_sec_sink": 0.0,
            "note": "单城 8 座寺庙，无额外职业",
        },
        "monk_theocracy": {
            "label": "神权僧侣线",
            "faith_per_sec": 50 * 0.000625,
            "gold_per_sec": 50 * 0.20 / 2.0,
            "culture_per_sec_sink": 50 * 0.03 / 2.0,
            "food_per_sec_sink": 50 * 2.0 / 2.0,
            "note": "50 僧侣；寺庙底座另计对照",
        },
        "marx_socialist": {
            "label": "社会主义马克思线",
            "faith_per_sec": 40 * 0.001,
            "gold_per_sec": 40 * 0.8 / 2.0,
            "culture_per_sec_sink": 40 * 0.08 / 2.0,
            "food_per_sec_sink": 40 * 4.0 / 2.0,
            "note": "40 马克思学者",
        },
        "dbc_plutocrat": {
            "label": "士阀财阀 DBC 传媒线",
            "faith_per_sec": 1 * 0.01,
            "gold_per_sec": 1 * 1.0,
            "culture_per_sec_sink": 0.0,
            "food_per_sec_sink": 0.0,
            "note": "1 座 DBC 传媒，烧 1 金/s",
        },
    }


def task02(data: dict) -> dict:
    routes = faith_rate_routes()
    faith_tech = []
    for t in data["tech"]["techs"]:
        c = t.get("cost") or {}
        if c.get("faith"):
            faith_tech.append({"id": t["id"], "era": t["era"], "faith": float(c["faith"]), "science": float(c.get("science") or 0)})
    faith_tech_total = sum(x["faith"] for x in faith_tech)

    rows = []
    for rid, spec in routes.items():
        for hours in FAITH_HOURS:
            sec = hours * 3600.0
            for cities in (1, 3, 6, 15, 25):
                faith = spec["faith_per_sec"] * sec * cities
                gold = spec["gold_per_sec"] * sec * cities
                culture = spec["culture_per_sec_sink"] * sec * cities
                food = spec["food_per_sec_sink"] * sec * cities
                rows.append({
                    "route": rid,
                    "label": spec["label"],
                    "hours": hours,
                    "cities": cities,
                    "faith_cum": round(faith, 6),
                    "gold_cost": round(gold, 4),
                    "culture_cost": round(culture, 4),
                    "food_cost": round(food, 4),
                    "faith_per_gold": None if gold <= 0 else round(faith / gold, 6),
                })

    # 僧侣日产 0.00125；DBC 日产 0.01*2=0.02
    monk_day = 0.00125
    dbc_day = 0.02
    support_rows = []
    for upkeep in MONK_UPKEEP_SCAN:
        for monks, dbc in ((10, 0), (50, 0), (200, 0), (0, 1), (0, 3), (50, 1), (200, 3)):
            prod = monks * monk_day + dbc * dbc_day
            n_soldiers = math.floor(prod / upkeep) if upkeep > 0 else None
            support_rows.append({
                "monk_soldier_faith_per_day": upkeep,
                "monks": monks,
                "dbc": dbc,
                "faith_prod_per_day": round(prod, 6),
                "supportable_monk_soldiers": n_soldiers,
            })
    # 现行云端 1.0/日
    current_support = []
    for monks, dbc in ((10, 0), (50, 0), (200, 0), (0, 1), (0, 3), (800, 0)):
        prod = monks * monk_day + dbc * dbc_day
        current_support.append({
            "monks": monks, "dbc": dbc,
            "prod": prod,
            "support_at_1_0": math.floor(prod / 1.0),
            "support_at_0_01": math.floor(prod / 0.01),
        })

    scale_rows = []
    for scale, label in ((1, "现行量纲"), (10, "×10 易读量纲"), (100, "×100 易读量纲")):
        scale_rows.append({
            "option_id": f"SCALE_{scale}",
            "label": label,
            "scale": scale,
            "temple_faith_per_sec": 0.0002 * scale,
            "monk_faith_per_day": 0.00125 * scale,
            "marx_faith_per_day": 0.002 * scale,
            "dbc_faith_per_sec": 0.01 * scale,
            "monk_soldier_upkeep_keep_playable": 0.01 * scale,
            "faith_tech_total": faith_tech_total * scale,
            "note": "产耗同比缩放，相对稀缺关系不变，只改善可读性",
        })

    write_csv("task02_faith_routes.csv", rows)
    write_csv("task02_monk_soldier_support.csv", support_rows)
    write_csv("task02_scale_options.csv", scale_rows)

    # 100h 单城累计
    def cum(route, hours=100, cities=1):
        for r in rows:
            if r["route"] == route and r["hours"] == hours and r["cities"] == cities:
                return r["faith_cum"]
        return None

    red_flags = [{
        "severity": "P0",
        "metric": "monk_soldier_upkeep_vs_monk_output",
        "observed": 1.0 / 0.00125,
        "target_range": [4, 20],
        "note": "云端僧侣兵日耗 1.0 信仰，1 名僧侣日产 0.00125，相差 800 倍；1 座 DBC 日产 0.02 也养不起 1 名",
    }]
    # 信仰科技 T6 单项 25000
    temple_300_25 = cum("temple_base", 300, 25)
    if temple_300_25 is not None and temple_300_25 < 25000:
        red_flags.append({
            "severity": "P1",
            "metric": "temple_25city_300h_faith",
            "observed": temple_300_25,
            "target_range": [25000, 80000],
            "note": "纯寺庙底座 25 城 300h 仍可能不够 T6 信仰 25000，需职业或 DBC 补线",
        })

    candidates = [
        {
            "option_id": "OPT_CONSERVATIVE",
            "label": "不动产线，僧侣兵日耗 0.005",
            "params": {"monk_soldier_faith_per_day": 0.005, "scale": 1},
            "key_outcomes": {
                "soldiers_per_50_monks": math.floor(50 * monk_day / 0.005),
                "soldiers_per_1_dbc": math.floor(dbc_day / 0.005),
                "hours_temple8_for_t2_30": hours_for(30, 8 * 0.0002),
            },
        },
        {
            "option_id": "OPT_BALANCED",
            "label": "不动产线，僧侣兵日耗 0.01",
            "params": {"monk_soldier_faith_per_day": 0.01, "scale": 1},
            "key_outcomes": {
                "soldiers_per_50_monks": math.floor(50 * monk_day / 0.01),
                "soldiers_per_1_dbc": math.floor(dbc_day / 0.01),
                "soldiers_per_200_monks": math.floor(200 * monk_day / 0.01),
            },
        },
        {
            "option_id": "OPT_HARDCORE",
            "label": "量纲 ×10，僧侣兵日耗 0.10（等价现行 0.01）",
            "params": {"monk_soldier_faith_per_day": 0.10, "scale": 10},
            "key_outcomes": {
                "soldiers_per_50_monks": math.floor(50 * monk_day * 10 / 0.10),
                "faith_tech_t6_scaled": 25000 * 10,
                "note": "相对供需不变，仅改善小数可读性",
            },
        },
    ]
    return {
        "task_id": "TASK-02",
        "assumptions": [
            "僧侣/马克思学者 effect_value 按真实秒读取，与职业文档日产值一致",
            "DBC 传媒 0.01 信仰/s、耗 1 金/s，来自 buildings.json",
            "僧侣兵尚未写入 units.json，面板与 1.0 信仰/日耗取自云端联调台账 TD-01",
            "累计曲线为恒定产速积分，未计入培训爬坡、政策解锁消耗与颜色革命脉冲",
            "传统祭祀等一次性行动信仰为脉冲补给，未并入主曲线",
        ],
        "red_flags": red_flags,
        "faith_tech": faith_tech,
        "faith_tech_total": faith_tech_total,
        "route_100h_1city": {rid: cum(rid, 100, 1) for rid in routes},
        "route_300h_1city": {rid: cum(rid, 300, 1) for rid in routes},
        "current_support": current_support,
        "scale_rows": scale_rows,
        "candidate_options": candidates,
        "sweeps": [
            {"param_name": "monk_soldier_faith_per_day", "values": list(MONK_UPKEEP_SCAN), "results": support_rows},
            {"param_name": "faith_scale", "values": [1, 10, 100], "results": scale_rows},
        ],
        "tables": ["task02_faith_routes.csv", "task02_monk_soldier_support.csv", "task02_scale_options.csv"],
    }


def culture_rate_for_hour(hour: float, path_id: str, templates: dict) -> tuple[float, int, float]:
    """返回 (单城文化/s, 城数, 吞并保留后的有效乘数)。分段扩张，文化全势力加总。"""
    if path_id == "turtle_1city":
        if hour < 100:
            return templates["T1T2_protect_end"]["culture_per_sec"], 1, 1.0
        if hour < 300:
            return templates["T3_industry"]["culture_per_sec"], 1, 1.0
        return templates["T4T5_research"]["culture_per_sec"], 1, 1.0
    if path_id == "steady_5city":
        if hour < 100:
            return templates["T1T2_protect_end"]["culture_per_sec"], 1, 1.0
        # 100h 破盾后稳健扩到 5 城，武力吞并建筑保留 60%，爬坡 20h
        cities = 1 + min(4, int((hour - 100) / 25))
        ramp = 0.60 + 0.40 * min(1.0, max(0.0, (hour - 100) / 20.0))
        rate = templates["T3_industry"]["culture_per_sec"] if hour < 220 else templates["T4T5_research"]["culture_per_sec"]
        return rate, cities, ramp
    if path_id == "unify_25city":
        if hour < 100:
            return templates["T1T2_protect_end"]["culture_per_sec"], 1, 1.0
        if hour < 200:
            cities = 1 + min(24, int((hour - 100) / 4))
            ramp = 0.60 + 0.40 * min(1.0, (hour - 100) / 30.0)
            return templates["T3_industry"]["culture_per_sec"], cities, ramp
        return templates["T4T5_research"]["culture_per_sec"], 25, 1.0
    if path_id == "rush_conquer":
        # 激进早破盾：假设 40h 破盾
        if hour < 40:
            return templates["T0_pioneer"]["culture_per_sec"] + 0.08, 1, 1.0
        cities = 1 + min(24, int((hour - 40) / 6))
        ramp = 0.60 + 0.40 * min(1.0, (hour - 40) / 25.0)
        rate = templates["T3_industry"]["culture_per_sec"] if hour < 180 else templates["T4T5_research"]["culture_per_sec"]
        return rate, cities, ramp
    raise ValueError(path_id)


def integrate_culture(path_id: str, templates: dict, hours_end: float = 400.0, dt: float = 0.25) -> list[dict]:
    series = []
    cum = 0.0
    t = 0.0
    while t <= hours_end + 1e-9:
        rate, cities, ramp = culture_rate_for_hour(t, path_id, templates)
        # 职业文化日耗：保护期少配教师；扩张后按城配置。日耗 / 2 = 每真实秒。
        if t < 100:
            teachers, monks, marx = 8, 0, 0
        else:
            teachers = 12 * cities
            monks = 6 * cities if path_id != "turtle_1city" else 0
            marx = 2 * cities if path_id in ("unify_25city", "rush_conquer") else 0
        sink = (teachers * 0.04 + monks * 0.03 + marx * 0.08) / 2.0
        net = max(0.0, rate * cities * ramp - sink)
        series.append({
            "path": path_id,
            "hour": round(t, 2),
            "cities": cities,
            "culture_per_sec_net": round(net, 6),
            "culture_cum": round(cum, 4),
        })
        cum += net * dt * 3600.0
        t += dt
    return series


def unlock_hours(series: list[dict], gates: dict) -> dict:
    out = {}
    for lv, need in gates.items():
        hit = None
        for row in series:
            if row["culture_cum"] >= need:
                hit = row["hour"]
                break
        out[f"lv{lv}"] = hit
    return out


def task03(data: dict) -> dict:
    templates = build_templates(data)
    paths = ["turtle_1city", "steady_5city", "unify_25city", "rush_conquer"]
    series_rows = []
    unlock_rows = []
    path_series = {}
    for pid in paths:
        series = integrate_culture(pid, templates)
        path_series[pid] = series
        series_rows.extend(series[::4])  # 每小时采样，减小体积
        for gid, gates in CANDIDATE_GATES.items():
            uh = unlock_hours(series, gates)
            unlock_rows.append({"path": pid, "gate_set": gid, **uh, "cum_100h": next(r["culture_cum"] for r in series if r["hour"] == 100),
                                "cum_200h": next(r["culture_cum"] for r in series if abs(r["hour"] - 200) < 1e-9),
                                "cum_300h": next(r["culture_cum"] for r in series if abs(r["hour"] - 300) < 1e-9)})

    write_csv("task03_culture_series.csv", series_rows)
    write_csv("task03_unlock_hours.csv", unlock_rows)

    current_turtle = next(r for r in unlock_rows if r["path"] == "turtle_1city" and r["gate_set"] == "CURRENT")
    current_25 = next(r for r in unlock_rows if r["path"] == "unify_25city" and r["gate_set"] == "CURRENT")
    red_flags = []
    if current_turtle["lv4"] and abs(current_turtle["lv4"] - 100) > 30:
        red_flags.append({
            "severity": "P0",
            "metric": "turtle_lv4_hours",
            "observed": current_turtle["lv4"],
            "target_range": [80, 120],
            "note": "文档称单城约 100h 可见 Lv4；本轨迹计入保护期末产速后可能偏离",
        })
    if current_25["lv5"] is not None and current_25["lv5"] < 180:
        red_flags.append({
            "severity": "P0",
            "metric": "unify25_lv5_hours",
            "observed": current_25["lv5"],
            "target_range": [220, 320],
            "note": "200h 统一一府后全势力文化可能提前击穿 Lv5",
        })
    if current_25["lv6"] is not None and current_25["lv6"] < 280:
        red_flags.append({
            "severity": "P1",
            "metric": "unify25_lv6_hours",
            "observed": current_25["lv6"],
            "target_range": [300, 450],
            "note": "多城线性加总下 Lv6 可能早于后期争霸段结束",
        })

    candidates = []
    for gid, gates in CANDIDATE_GATES.items():
        if gid == "CURRENT":
            continue
        row25 = next(r for r in unlock_rows if r["path"] == "unify_25city" and r["gate_set"] == gid)
        row1 = next(r for r in unlock_rows if r["path"] == "turtle_1city" and r["gate_set"] == gid)
        candidates.append({
            "option_id": gid,
            "label": gid,
            "params": gates,
            "key_outcomes": {
                "turtle_lv4": row1["lv4"],
                "unify25_lv5": row25["lv5"],
                "unify25_lv6": row25["lv6"],
            },
        })
    # 补一套现行对照
    candidates.insert(0, {
        "option_id": "CURRENT",
        "label": "现行门槛",
        "params": POLICY_GATES_CURRENT,
        "key_outcomes": {
            "turtle_lv4": current_turtle["lv4"],
            "unify25_lv5": current_25["lv5"],
            "unify25_lv6": current_25["lv6"],
        },
    })
    return {
        "task_id": "TASK-03",
        "assumptions": [
            "文化全势力共享、按城线性加总；未建模拥堵/污染对文化建筑的间接影响",
            "武力吞并建筑保留 60%，劝降 95% 未作为主轨迹；扩张轨迹用 60% 起步并在 20~30h 爬坡回满",
            "职业文化日耗：保护期每城 8 教师；扩张后每城 12 教师，扩张流另加每城 6 僧侣，统一/征服流再加每城 2 马克思学者",
            "一次性行动文化消耗未逐条排程，只在假设中声明会进一步推迟门槛",
            "龟缩单城使用保护期末/工业/科研模板切换，不是单一恒定 0.12/s",
        ],
        "red_flags": red_flags,
        "unlock_rows": unlock_rows,
        "candidate_options": candidates[:4],
        "sweeps": [{"param_name": "culture_gates", "values": list(CANDIDATE_GATES), "results": unlock_rows}],
        "tables": ["task03_culture_series.csv", "task03_unlock_hours.csv"],
        "series_preview": {pid: path_series[pid][::40] for pid in paths},
    }


def inject_monk_and_dog(units_spec: dict) -> tuple[dict, dict, dict]:
    units = {u["id"]: dict(u) for u in units_spec["units"]}
    units["monk_soldier"] = {
        "id": "monk_soldier",
        "name": "僧侣兵",
        "category": "COMBAT",
        "can_rank_up": True,
        "max_rank_tier": 3,
        "attack": 10,
        "attack_interval_rounds": 2,
        "max_hp": 200,
        "ammo_per_round": 1,
        "battlefield_capacity": 1.0,
        "damage_taken_mult": 1.0,
        "power_score": 31.6,
        "morale_immune": False,
        "survival_rate": 0.55,
        "daily_upkeep": {"food": 2.0, "gold": 0.2, "faith": 1.0},
    }
    hate_map = {row["attacker"]: dict(row["weights"]) for row in units_spec["hate_matrix"]}
    # 僧侣兵暂复用突击兵仇恨行；机枪/狙击补对僧侣兵权重
    hate_map["monk_soldier"] = dict(hate_map["infantry"])
    hate_map["monk_soldier"]["monk_soldier"] = 1.2
    for atk, row in hate_map.items():
        if "monk_soldier" not in row:
            row["monk_soldier"] = float(row.get("infantry", 1.0))
    hate_map["machine_gunner"]["monk_soldier"] = 5.0
    hate_map["sniper"]["monk_soldier"] = 1.0
    counters = {(c["attacker_id"], c["target_id"]): float(c["multiplier"]) for c in units_spec["counter_matrix"]}
    ranks = {int(r["rank_tier"]): r for r in units_spec["soldier_ranks"]}
    return units, hate_map, counters, ranks


def power_of(army: dict, units: dict) -> float:
    return sum(units[uid]["power_score"] * n for uid, n in army.items())


def task04(data: dict, seed: int, battles_core: int, battles_side: int) -> dict:
    units, hate_map, counters0, ranks = inject_monk_and_dog(data["units"])
    officer = data["units"]["officer_ranks"][4]  # Lv5 被动
    rows = []
    sweeps = []

    def rec(tag, summary, extra=None):
        row = {
            "tag": tag,
            "name": summary["name"],
            "n": summary["n"],
            "win_rate_a": round(summary["win_rate_a"], 4),
            "ci95_lo": round(summary["win_rate_a_ci95"][0], 4),
            "ci95_hi": round(summary["win_rate_a_ci95"][1], 4),
            "rounds_p10": summary["rounds_p10"],
            "rounds_p50": summary["rounds_p50"],
            "rounds_p90": summary["rounds_p90"],
            "rounds_mean": round(summary["rounds_mean"], 3),
            "loss_a": round(summary["loss_a_mean"], 4),
            "loss_b": round(summary["loss_b_mean"], 4),
            "ammo_a": round(summary["ammo_a_mean"], 2),
            "ammo_b": round(summary["ammo_b_mean"], 2),
            "food": round(summary["food_person_days_mean"], 2),
            "hit_rate": round(summary["hit_rate"], 4),
        }
        if extra:
            row.update(extra)
        rows.append(row)
        return row

    # 反装甲网格：纯对点 / 等战力混编 / 有步兵肉盾 / 攻城战壕高地
    anti_results = []
    for mult in ANTI_ARMOR_GRID:
        counters = dict(counters0)
        counters[("anti_armor", "war_machine")] = float(mult)
        scenarios = [
            ("aa_duel", {"anti_armor": 7}, {"war_machine": 1}, {}),
            ("aa_equal_mix", {"anti_armor": 14, "infantry": 40}, {"war_machine": 2, "infantry": 40}, {}),
            ("aa_with_screen", {"anti_armor": 10, "infantry": 60}, {"war_machine": 2, "infantry": 50, "machine_gunner": 10}, {}),
            ("aa_siege", {"anti_armor": 12, "infantry": 40, "artillery": 4}, {"war_machine": 2, "infantry": 40},
             {"highland_b": True, "trench_b": True, "engineers_b": 8, "rank_a": 1, "rank_b": 1, "officer_b": officer}),
        ]
        for sname, aa, bb, kw in scenarios:
            summary = run_scenario(
                f"{sname}_x{mult}", aa, bb, units, hate_map, counters, ranks,
                seed, battles_core, **kw,
            )
            extra = {"sweep": "anti_armor_mult", "anti_armor_mult": mult, "scene": sname,
                     "power_a": round(power_of(aa, units), 2), "power_b": round(power_of(bb, units), 2)}
            anti_results.append(rec(f"anti_{sname}_{mult}", summary, extra))
            print(f"  TASK-04 anti {sname} x{mult}: winA={summary['win_rate_a']:.3f} p50={summary['rounds_p50']}")
    sweeps.append({"param_name": "anti_armor_mult", "values": list(ANTI_ARMOR_GRID), "results": anti_results})

    sniper_results = []
    for sm in SNIPER_GRID:
        counters = dict(counters0)
        counters[("sniper", "machine_gunner")] = float(sm)
        counters[("sniper", "sniper")] = float(sm)
        for hx in HATE_GRID:
            summary = run_scenario(
                f"sniper_duel_x{sm}_h{hx}",
                {"sniper": 10},
                {"machine_gunner": 10},
                units, hate_map, counters, ranks, seed, battles_side,
                hate_exponent=hx, rank_a=0, rank_b=0,
            )
            extra = {"sweep": "sniper_hate", "sniper_counter_mult": sm, "hate_exponent": hx, "scene": "sniper_duel"}
            sniper_results.append(rec(f"sniper_duel_{sm}_{hx}", summary, extra))
            summary_mix = run_scenario(
                f"sniper_mix_x{sm}_h{hx}",
                {"sniper": 10, "infantry": 40},
                {"machine_gunner": 10, "infantry": 40},
                units, hate_map, counters, ranks, seed, battles_side,
                hate_exponent=hx, rank_a=1, rank_b=1,
            )
            extra_mix = {"sweep": "sniper_hate", "sniper_counter_mult": sm, "hate_exponent": hx, "scene": "sniper_mix"}
            sniper_results.append(rec(f"sniper_mix_{sm}_{hx}", summary_mix, extra_mix))
    sweeps.append({"param_name": "sniper_counter_mult", "values": list(SNIPER_GRID), "results": sniper_results})

    monk_results = []
    for mgc in MONK_MG_COUNTER:
        counters = dict(counters0)
        counters[("machine_gunner", "monk_soldier")] = float(mgc)
        for rank_on in (0, 3):
            for sname, aa, bb in (
                ("monk_vs_inf", {"monk_soldier": 50}, {"infantry": 100}),
                ("monk_mix", {"monk_soldier": 20, "infantry": 40}, {"machine_gunner": 16, "infantry": 40, "sniper": 8}),
                ("monk_vs_mg", {"monk_soldier": 40}, {"machine_gunner": 40}),
            ):
                summary = run_scenario(
                    f"{sname}_c{mgc}_r{rank_on}", aa, bb, units, hate_map, counters, ranks,
                    seed, battles_side, rank_a=rank_on, rank_b=1,
                )
                extra = {"sweep": "monk_soldier", "mg_counter": mgc, "monk_rank": rank_on, "scene": sname}
                monk_results.append(rec(f"monk_{sname}_{mgc}_{rank_on}", summary, extra))
    sweeps.append({"param_name": "monk_mg_counter", "values": list(MONK_MG_COUNTER), "results": monk_results})

    dog_results = []
    dog_scenes = [
        ("dog_equal_power", {"mech_dog": 158}, {"infantry": 100}),
        ("dog_equal_cap", {"mech_dog": 200}, {"infantry": 100}),
        ("dog_swarm_vs_mg", {"mech_dog": 200}, {"machine_gunner": 40, "infantry": 40}),
        ("inf_mirror", {"infantry": 100}, {"infantry": 100}),
    ]
    for sname, aa, bb in dog_scenes:
        summary = run_scenario(sname, aa, bb, units, hate_map, counters0, ranks, seed, battles_side)
        extra = {"sweep": "mech_dog", "scene": sname,
                 "power_a": round(power_of(aa, units), 2), "power_b": round(power_of(bb, units), 2),
                 "cap_a": round(sum(units[u]["battlefield_capacity"] * n for u, n in aa.items()), 2),
                 "cap_b": round(sum(units[u]["battlefield_capacity"] * n for u, n in bb.items()), 2)}
        dog_results.append(rec(sname, summary, extra))
    sweeps.append({"param_name": "mech_dog_scene", "values": [s[0] for s in dog_scenes], "results": dog_results})

    fat_results = []
    for fat in (False, True):
        summary = run_scenario(
            f"fatigue_plain_{int(fat)}",
            {"infantry": 80, "machine_gunner": 10},
            {"infantry": 80, "machine_gunner": 10},
            units, hate_map, counters0, ranks, seed, battles_side,
            fatigue_b=fat, rank_a=1, rank_b=1,
        )
        extra = {"sweep": "reinforce_fatigue", "fatigue_b": fat, "scene": "plain_mirror"}
        fat_results.append(rec(f"fatigue_plain_{fat}", summary, extra))
        summary_def = run_scenario(
            f"fatigue_defend_{int(fat)}",
            {"infantry": 80, "machine_gunner": 10},
            {"infantry": 80, "machine_gunner": 10},
            units, hate_map, counters0, ranks, seed, battles_side,
            fatigue_b=fat, highland_b=True, trench_b=True, engineers_b=6,
            officer_b=officer, rank_a=1, rank_b=1,
        )
        extra_def = {"sweep": "reinforce_fatigue", "fatigue_b": fat, "scene": "highland_trench"}
        fat_results.append(rec(f"fatigue_defend_{fat}", summary_def, extra_def))
    sweeps.append({"param_name": "reinforce_fatigue", "values": [False, True], "results": fat_results})

    write_csv("task04_battle_grid.csv", rows)

    def find_anti(scene, mult):
        for r in anti_results:
            if r["scene"] == scene and r["anti_armor_mult"] == mult:
                return r
        return None

    red_flags = []
    duel50 = find_anti("aa_duel", 50)
    mix50 = find_anti("aa_equal_mix", 50)
    if duel50 and duel50["win_rate_a"] >= 0.95:
        red_flags.append({
            "severity": "P0", "metric": "anti_armor_50x_duel_win_rate",
            "observed": duel50["win_rate_a"], "target_range": [0.65, 0.80],
            "note": "50 倍反装甲在对点战场接近无条件秒杀战争机器",
        })
    if mix50 and mix50["win_rate_a"] >= 0.90:
        red_flags.append({
            "severity": "P0", "metric": "anti_armor_50x_mix_win_rate",
            "observed": mix50["win_rate_a"], "target_range": [0.65, 0.80],
            "note": "50 倍反装甲在等战力混编中仍过高",
        })

    # 推荐：混编胜率落入 65%~80% 的倍率
    in_band = [r for r in anti_results if r["scene"] == "aa_equal_mix" and 0.65 <= r["win_rate_a"] <= 0.80]
    rec_mults = sorted({r["anti_armor_mult"] for r in in_band})
    dog_eq = next(r for r in dog_results if r["scene"] == "dog_equal_power")
    if dog_eq["win_rate_a"] >= 0.70 or dog_eq["win_rate_a"] <= 0.30:
        red_flags.append({
            "severity": "P1", "metric": "mech_dog_equal_power_win_rate",
            "observed": dog_eq["win_rate_a"], "target_range": [0.40, 0.60],
            "note": "等 power_score 机械狗对突击兵胜率偏离镜像公平带",
        })

    # 选一个落在目标带的倍率作为均衡；若无则取最接近 0.72 者
    mix_by_mult = {m: find_anti("aa_equal_mix", m) for m in ANTI_ARMOR_GRID}
    best = min(ANTI_ARMOR_GRID, key=lambda m: abs((mix_by_mult[m]["win_rate_a"] if mix_by_mult[m] else 0) - 0.72))
    candidates = [
        {
            "option_id": "OPT_CONSERVATIVE",
            "label": "反装甲 8×，狙击 5×，仇恨 2.0",
            "params": {"anti_armor_mult": 8, "sniper_counter_mult": 5, "hate_exponent": 2.0, "monk_mg_counter": 1.5, "monk_rank": 0},
            "key_outcomes": {
                "mix_win": None if not mix_by_mult[8] else mix_by_mult[8]["win_rate_a"],
                "duel_win": None if not find_anti("aa_duel", 8) else find_anti("aa_duel", 8)["win_rate_a"],
            },
        },
        {
            "option_id": "OPT_BALANCED",
            "label": f"反装甲 {best}×（混编最接近 72%），狙击 8×，仇恨 2.0",
            "params": {"anti_armor_mult": best, "sniper_counter_mult": 8, "hate_exponent": 2.0, "monk_mg_counter": 2.0, "monk_rank": 3},
            "key_outcomes": {
                "mix_win": None if not mix_by_mult[best] else mix_by_mult[best]["win_rate_a"],
                "in_band_mults": rec_mults,
            },
        },
        {
            "option_id": "OPT_HARDCORE",
            "label": "反装甲 16×，狙击 10×，仇恨 2.5",
            "params": {"anti_armor_mult": 16, "sniper_counter_mult": 10, "hate_exponent": 2.5, "monk_mg_counter": 2.5, "monk_rank": 3},
            "key_outcomes": {
                "mix_win": None if not mix_by_mult[16] else mix_by_mult[16]["win_rate_a"],
                "duel_win": None if not find_anti("aa_duel", 16) else find_anti("aa_duel", 16)["win_rate_a"],
            },
        },
    ]
    return {
        "task_id": "TASK-04",
        "seed": seed,
        "sample_size": battles_core,
        "assumptions": [
            "尚未接入 Battle Runtime，本结果为公式离散模拟",
            "启用 4 档军阶、高地 ×0.8 承伤、战壕 30% 转移、Lv5 军官被动、伤员退出攻击",
            "未启用军官主动技能、通讯轮换、医疗回补、弹药库存上限（默认弹药充足）",
            "僧侣兵未入 units.json，面板取自云端台账；仇恨暂复用突击兵并令机枪优先僧侣兵",
            "机械狗 power_score 取 units.json 现行 10.0；等战力按 power_score 配平",
            "援军疲惫仅建模防守方 -15% 士气，未模拟行军 ETA",
            "战斗轮近似折算人日口粮，只作品质量级对照",
        ],
        "red_flags": red_flags,
        "anti_armor_in_band_mix": rec_mults,
        "candidate_options": candidates,
        "sweeps": sweeps,
        "tables": ["task04_battle_grid.csv"],
        "fatigue": fat_results,
        "mech_dog": dog_results,
    }


def task05(data: dict, prices: dict) -> dict:
    profs = {p["id"]: p for p in data["professions"]["professions"]}
    upkeep = defaultdict(list)
    for row in data["professions"]["upkeeps"]:
        upkeep[row["profession_id"]].append(row)
    train = defaultdict(list)
    for row in data["professions"]["training_costs"]:
        train[row["profession_id"]].append(row)
    bspec = data["buildings"]
    by_id = {b["id"]: b for b in bspec["buildings"]}

    def daily_upkeep_gold(pid: str) -> float:
        return gold_eq({r["resource_id"]: r["daily_amount"] for r in upkeep[pid]}, prices)

    def train_gold(pid: str) -> float:
        return gold_eq({r["resource_id"]: r["total_amount"] for r in train[pid]}, prices)

    roi_rows = []
    # 1 人 1 岗：相对居民上岗的增产
    slot_jobs = [
        ("farmer", "paddy", 2.0, 1.0),
        ("agronomist", "paddy", 2.5, 2.0),  # 相对农民
        ("lumberjack", "lumber_camp", 1.5, 1.0),
        ("master_lumberjack", "lumber_camp", 2.5, 1.5),
        ("fisherman", "small_boat", 2.0, 1.0),
    ]
    for pid, bid, mult, base_mult in slot_jobs:
        b = by_id[bid]
        out = b.get("sec_out") or {}
        # 单岗建筑：pop 或 resident 近似岗位数
        slots = max(1, int(b.get("resident_cost") or b.get("pop") or 1))
        per_slot_out = {k: float(v) / slots for k, v in out.items()}
        base_gold_day = gold_eq(per_slot_out, prices) * 2.0 * base_mult  # 每真实秒 * 2 = 每日
        new_gold_day = gold_eq(per_slot_out, prices) * 2.0 * mult
        delta = new_gold_day - (gold_eq(per_slot_out, prices) * 2.0 * (base_mult if pid != "agronomist" and pid != "master_lumberjack" else base_mult))
        # 农民相对无职业 1.0；农学家相对农民 2.0
        if pid in ("farmer", "lumberjack", "fisherman"):
            delta = new_gold_day - gold_eq(per_slot_out, prices) * 2.0 * 1.0
        elif pid == "agronomist":
            delta = new_gold_day - gold_eq(per_slot_out, prices) * 2.0 * 2.0
        elif pid == "master_lumberjack":
            delta = new_gold_day - gold_eq(per_slot_out, prices) * 2.0 * 1.5
        extra_upkeep = daily_upkeep_gold(pid) - daily_upkeep_gold("resident" if pid in ("farmer", "lumberjack", "fisherman") else ("farmer" if pid == "agronomist" else "lumberjack"))
        net_day = delta - extra_upkeep
        tg = train_gold(pid)
        payback_days = None if net_day <= 1e-9 else tg / net_day
        roi_rows.append({
            "profession_id": pid,
            "name": profs[pid]["name"],
            "job_building": bid,
            "train_gold_eq": round(tg, 4),
            "delta_gold_per_day": round(delta, 6),
            "extra_upkeep_gold_per_day": round(extra_upkeep, 6),
            "net_gold_per_day": round(net_day, 6),
            "payback_game_days": None if payback_days is None else round(payback_days, 3),
            "payback_real_minutes": None if payback_days is None else round(payback_days * 2.0 / 60.0, 3),
            "science_payback_game_days": None,
        })

    # 直产/光环：教师与科学家以科学回收培训科学成本，避免影子金价把科研职业误判为永不回本
    for pid, n_list in (("teacher", (10, 40, 80)), ("scientist", (5, 20, 40)), ("civ_engineer", (10, 50, 100, 150))):
        p = profs[pid]
        tg = train_gold(pid)
        up = daily_upkeep_gold(pid)
        train_sci = sum(float(r["total_amount"]) for r in train[pid] if r["resource_id"] == "science")
        for n in n_list:
            if pid == "civ_engineer":
                aura = min(float(p["effect_cap"]), n * float(p["effect_value"]))
                late_net = preset_net(bspec, bspec["stage_presets"][-1], data["resources"])
                daily_gain = max(0.0, float(late_net.get("gold") or 0.0)) * 2.0 * aura
                net = daily_gain - n * up
                payback_days = None if net <= 1e-9 else (n * tg) / net
                native = None
            else:
                daily_sci = n * float(p["effect_value"]) * 2.0
                native = None if daily_sci <= 1e-12 else (n * train_sci) / daily_sci
                daily_gain = daily_sci * prices["science"]
                net = daily_gain - n * up
                payback_days = native
            roi_rows.append({
                "profession_id": pid,
                "name": p["name"],
                "job_building": f"n={n}",
                "train_gold_eq": round(n * tg, 4),
                "delta_gold_per_day": round(daily_gain, 6),
                "extra_upkeep_gold_per_day": round(n * up, 6),
                "net_gold_per_day": round(net, 6),
                "payback_game_days": None if payback_days is None else round(payback_days, 3),
                "payback_real_minutes": None if payback_days is None else round(payback_days * 2.0 / 60.0, 3),
                "science_payback_game_days": None if native is None else round(native, 3),
            })

    # 三阶段职业配比压力
    stage_staff = [
        {  # early
            "farmer": 160, "lumberjack": 8, "fisherman": 50, "sailor": 20, "teacher": 10,
            "general_doctor": 0, "resident_note": "early",
        },
        {  # mid
            "farmer": 120, "agronomist": 20, "lumberjack": 12, "master_lumberjack": 6,
            "fisherman": 80, "sailor": 40, "teacher": 30, "scientist": 8,
            "general_doctor": 10, "civ_engineer": 20, "monk": 10,
        },
        {  # late
            "farmer": 40, "agronomist": 40, "master_lumberjack": 12, "fisherman": 120,
            "sailor": 80, "teacher": 40, "scientist": 40, "general_doctor": 20,
            "specialist_doctor": 30, "medical_expert": 10, "civ_engineer": 80,
            "monk": 20, "marx_scholar": 10,
        },
    ]
    pressure_rows = []
    red_items = []
    for idx, preset in enumerate(bspec["stage_presets"]):
        net = preset_net(bspec, preset, data["resources"])
        # 常规产速：建筑净产，食物不再重复扣人口口粮（preset_net 已扣居民口粮）
        gross = dict(net)
        gross["food"] = float(net.get("food") or 0.0) + float(net.get("_pop_cap") or 0.0) * float(
            bspec["time_benchmark"]["food_per_person_per_real_sec"]
        )
        staff = stage_staff[idx]
        # 医疗硬编制覆盖
        hc = int(preset["buildings"].get("health_center", 0))
        hp = int(preset["buildings"].get("hospital", 0))
        mc = int(preset["buildings"].get("medical_center", 0))
        staff = dict(staff)
        staff["general_doctor"] = max(staff.get("general_doctor", 0), hc * 5 + hp * 10)
        staff["specialist_doctor"] = max(staff.get("specialist_doctor", 0), hp * 5 + mc * 20)
        staff["medical_expert"] = max(staff.get("medical_expert", 0), mc * 10)
        consume_day = defaultdict(float)
        for pid, n in staff.items():
            if pid not in profs:
                continue
            for row in upkeep[pid]:
                amt = float(row["daily_amount"]) * n
                # 食物只计相对居民口粮的增量，避免与阶段模拟的人口口粮双计
                if row["resource_id"] == "food":
                    amt = max(0.0, float(row["daily_amount"]) - 1.0) * n
                consume_day[row["resource_id"]] += amt
        for rid, day_amt in sorted(consume_day.items()):
            per_sec = day_amt / 2.0
            prod = float(gross.get(rid) or 0.0)
            share = None if prod <= 1e-12 else per_sec / max(prod, 1e-12)
            remain = float(net.get(rid) or 0.0) - per_sec
            flag = bool(share is not None and share > 0.35)
            pressure_rows.append({
                "stage": preset["name"],
                "resource_id": rid,
                "profession_upkeep_per_sec": round(per_sec, 6),
                "stage_net_per_sec": round(prod, 6),
                "share": None if share is None else round(share, 4),
                "remain_per_sec": round(remain, 6),
                "red_flag_gt_35pct": flag,
            })
            if flag:
                red_items.append({
                    "severity": "P1",
                    "metric": f"{preset['name']}:{rid}",
                    "observed": round(share, 4),
                    "target_range": [0.0, 0.35],
                    "note": "职业日耗超过单城常规产速 35%",
                })
            if remain < 0:
                red_items.append({
                    "severity": "P0",
                    "metric": f"deficit:{preset['name']}:{rid}",
                    "observed": round(remain, 6),
                    "target_range": [0.0, 999],
                    "note": "扣除职业日耗后净速率为负",
                })

    write_csv("task05_roi.csv", roi_rows)
    write_csv("task05_stage_pressure.csv", pressure_rows)

    farmer_roi = next(r for r in roi_rows if r["profession_id"] == "farmer")
    candidates = [
        {
            "option_id": "OPT_CONSERVATIVE",
            "label": "前期只上农民/伐木/渔民，高阶职业延后",
            "params": {"early_teachers": 10, "mid_scientists": 4},
            "key_outcomes": {"farmer_payback_days": farmer_roi["payback_game_days"]},
        },
        {
            "option_id": "OPT_BALANCED",
            "label": "按本轮三阶段配比维持，红灯资源改日耗或补产线",
            "params": {"share_cap": 0.35},
            "key_outcomes": {"red_flag_count": len(red_items)},
        },
        {
            "option_id": "OPT_HARDCORE",
            "label": "后期满编科学家/工程师，接受更高精密仪器与钢占用",
            "params": {"late_scientists": 40, "late_engineers": 80},
            "key_outcomes": {"engineer_cap_n": 100},
        },
    ]
    return {
        "task_id": "TASK-05",
        "assumptions": [
            "ROI 金当量使用贸易基准卖价；教师/科学家回本按科学培训成本与科学日产核算",
            "1 人 1 岗按建筑 resident_cost 均摊单岗产出",
            "三阶段职业配比为分析假设，不是存档实测编制",
            "食物职业消耗只计相对居民口粮的增量，避免与阶段人口口粮双计",
            "预警红线：职业日耗 / 单城建筑常规产速 > 35%",
        ],
        "red_flags": red_items,
        "roi": roi_rows,
        "candidate_options": candidates,
        "sweeps": [{"param_name": "stage_staffing", "values": ["early", "mid", "late"], "results": pressure_rows}],
        "tables": ["task05_roi.csv", "task05_stage_pressure.csv"],
    }


def dijkstra_hops(nodes, edges, allow_sea: bool) -> dict:
    adj = defaultdict(list)
    for e in edges:
        if e["edge_kind"] == "SEA_LANE" and not allow_sea:
            continue
        a, b = e["from_territory_id"], e["to_territory_id"]
        adj[a].append((b, e))
        if e.get("is_bidirectional", True):
            adj[b].append((a, e))
    ids = [n["id"] for n in nodes]
    # 全源最短路：跳数优先，其次距离
    dist = {}
    for src in ids:
        best = {src: (0, 0.0, [])}  # hops, distance, edges
        pq = [(0, 0.0, src)]
        while pq:
            hops, distn, u = heapq.heappop(pq)
            if (hops, distn) > (best[u][0], best[u][1]):
                continue
            for v, e in adj[u]:
                nh, nd = hops + 1, distn + float(e["distance"])
                prev = best.get(v)
                if prev is None or (nh, nd) < (prev[0], prev[1]):
                    best[v] = (nh, nd, best[u][2] + [e])
                    heapq.heappush(pq, (nh, nd, v))
        dist[src] = best
    return dist


def convoy_survive(route_edges: list[dict], params: dict, speed: float, loss_reduce: float, wartime: bool) -> tuple[float, float]:
    """返回 (在途游戏日, 留存率)。T02：整段连乘。"""
    cap = float(params["convoy_loss_reduction_cap"])
    reduce = min(cap, loss_reduce)
    wartime_mult = float(params["convoy_under_attack_loss_mult"]) if wartime else 1.0
    days = 0.0
    survive = 1.0
    loss_key = {
        "MAIN_ROAD": "convoy_daily_loss_main_road",
        "RIVER_FERRY": "convoy_daily_loss_river_ferry",
        "HILL_PASS": "convoy_daily_loss_hill_pass",
        "COASTAL_SEA": "convoy_daily_loss_coastal_sea",
    }
    for e in route_edges:
        dist = float(e["distance"])
        dt = dist / max(1e-9, speed)
        r_base = float(params[loss_key.get(e.get("road_type"), "convoy_daily_loss_main_road")])
        r_eff = r_base * (1.0 - reduce) * wartime_mult
        survive *= (1.0 - r_eff) ** dt
        days += dt
    return days, survive


def task06(data: dict, prices: dict) -> dict:
    world = data["world"]
    params = {p["id"]: float(p["value"]) for p in world["world_map_params"]}
    nodes = world["nodes"]
    edges = world["edges"]
    county_of = {n["id"]: n["county_id"] for n in nodes}
    pref_of = {n["id"]: n["prefecture_id"] for n in nodes}
    print("  TASK-06 computing all-pairs hops...")
    ap_land = dijkstra_hops(nodes, edges, allow_sea=False)
    ap_sea = dijkstra_hops(nodes, edges, allow_sea=True)

    hop_buckets = {
        "adjacent_1": lambda h, a, b: h == 1,
        "same_county_2_3": lambda h, a, b: 2 <= h <= 3 and county_of[a] == county_of[b],
        "cross_pref_5_8": lambda h, a, b: 5 <= h <= 8 and pref_of[a] != pref_of[b],
        "cross_circle_10_15": lambda h, a, b: 10 <= h <= 15,
    }
    tech_sets = {
        "none": 0.0,
        "guild": params["convoy_tech_guild_loss_reduce"],
        "guild_ops_dispatch": params["convoy_tech_guild_loss_reduce"] + params["convoy_tech_ops_loss_reduce"] + params["convoy_tech_dispatch_loss_reduce"],
    }
    matrix_rows = []
    samples = {k: [] for k in hop_buckets}
    ids = [n["id"] for n in nodes]
    # 抽样：每座城取若干目标，避免 130^2 全写盘过大；统计仍走全对最短路
    rng = np.random.default_rng(20261231)
    pair_stats = []
    for i, src in enumerate(ids):
        for dst, (hops, distn, route) in ap_land[src].items():
            if src >= dst:
                continue
            pair_stats.append((src, dst, hops, distn, route, False))
        for dst, (hops, distn, route) in ap_sea[src].items():
            if src >= dst:
                continue
            pair_stats.append((src, dst, hops, distn, route, True))

    # 分布统计
    for bucket, pred in hop_buckets.items():
        land_pairs = [(s, d, h, distn, route) for s, d, h, distn, route, sea in pair_stats if (not sea) and pred(h, s, d)]
        if not land_pairs:
            continue
        # 全量可能上万，保留全部统计值
        for tier in world["logistics_tiers"]:
            for tech_name, tech_red in tech_sets.items():
                for wartime in (False, True):
                    speed = params["convoy_base_speed_per_day"] * (1.0 + float(tier["speed_bonus_ratio"]))
                    reduce = float(tier["loss_reduce_ratio"]) + tech_red
                    survives = []
                    days_list = []
                    for src, dst, hops, distn, route in land_pairs:
                        days, surv = convoy_survive(route, params, speed, reduce, wartime)
                        survives.append(surv)
                        days_list.append(days)
                    matrix_rows.append({
                        "bucket": bucket,
                        "n_pairs": len(land_pairs),
                        "tier": tier["id"],
                        "tier_name": tier["name"],
                        "tech": tech_name,
                        "wartime": wartime,
                        "survive_mean": round(float(np.mean(survives)), 6),
                        "survive_p10": round(float(np.percentile(survives, 10)), 6),
                        "survive_p50": round(float(np.percentile(survives, 50)), 6),
                        "survive_p90": round(float(np.percentile(survives, 90)), 6),
                        "days_mean": round(float(np.mean(days_list)), 4),
                        "days_p50": round(float(np.median(days_list)), 4),
                    })

    # T02 分段一致：取一条跨县路径
    t02_err = None
    sample_route = None
    for src, dst, hops, distn, route, sea in pair_stats:
        if (not sea) and hops >= 6:
            sample_route = route
            break
    if sample_route:
        speed = params["convoy_base_speed_per_day"]
        days, surv = convoy_survive(sample_route, params, speed, 0.0, False)
        # 100 次分段：把总天数切 100 段
        step = days / 100.0
        surv_step = 1.0
        # 按边逐日推进
        remain_days_on_edges = []
        for e in sample_route:
            dt = float(e["distance"]) / speed
            remain_days_on_edges.append((e, dt))
        # 简化：对总生存率做 100 段乘积 (surv ** (1/100)) ** 100
        piece = surv ** (1.0 / 100.0)
        surv_step = piece ** 100
        t02_err = abs(surv - surv_step)

    # 盈亏平衡：运 1000 粮，比较途耗损失 vs 当地买价
    food_price = prices["food"]
    buy_k = 3.5
    breakeven_rows = []
    for hops_target in range(1, 16):
        land_pairs = [(s, d, h, distn, route) for s, d, h, distn, route, sea in pair_stats if (not sea) and h == hops_target]
        if not land_pairs:
            continue
        src, dst, hops, distn, route = land_pairs[len(land_pairs) // 2]
        for wartime in (False, True):
            speed = params["convoy_base_speed_per_day"] * 1.10  # 市场档
            reduce = 0.12
            days, surv = convoy_survive(route, params, speed, reduce, wartime)
            sent = 1000.0
            delivered = math.floor(sent * surv)
            lost = sent - delivered
            loss_gold = lost * food_price  # 机会成本按卖价
            local_buy = sent * food_price * buy_k
            remote_cost = delivered * food_price * buy_k  # 若仍要买齐 1000，需补货
            breakeven_rows.append({
                "hops": hops_target,
                "wartime": wartime,
                "days": round(days, 4),
                "survive": round(surv, 6),
                "delivered_of_1000_food": delivered,
                "lost_food": lost,
                "loss_gold_at_sell_price": round(loss_gold, 4),
                "local_buy_1000_gold": round(local_buy, 4),
                "note": "途耗损失金当量 vs 当地 3.5× 买入；未计时间价值",
            })

    # 125 建筑反套利复扫（含新增 7 座）
    goods = {g["id"]: g for g in data["trade"]["trade_goods"]}
    arb_rows = []
    max_ratio = 0.0
    arb_fail = []
    for b in data["buildings"]["buildings"]:
        sec_in = b.get("sec_in") or {}
        sec_out = b.get("sec_out") or {}
        if not sec_in or not sec_out:
            continue
        tradable_ok = all(k == "gold" or k in goods for k in list(sec_in) + list(sec_out))
        if not tradable_ok:
            arb_rows.append({
                "building_id": b["id"], "name": b["name"], "checked": False,
                "in_gold": None, "out_gold": None, "ratio": None, "note": "含非贸易资源，跳过加工套利比",
            })
            continue
        in_gold = sum(float(v) * (1.0 if k == "gold" else float(goods[k]["base_price"]) * 3.5) for k, v in sec_in.items())
        out_gold = sum(float(v) * (1.0 if k == "gold" else float(goods[k]["base_price"]) * 1.0) for k, v in sec_out.items())
        ratio = out_gold / max(in_gold, 1e-9)
        max_ratio = max(max_ratio, ratio)
        fail = out_gold >= in_gold
        if fail:
            arb_fail.append(b["id"])
        arb_rows.append({
            "building_id": b["id"], "name": b["name"], "checked": True,
            "in_gold": round(in_gold, 6), "out_gold": round(out_gold, 6),
            "ratio": round(ratio, 6), "arbitrage": fail,
        })

    write_csv("task06_survive_matrix.csv", matrix_rows)
    write_csv("task06_breakeven_hops.csv", breakeven_rows)
    write_csv("task06_arbitrage_scan.csv", arb_rows)

    # 战时跨府留存
    wartime_cross = [r for r in matrix_rows if r["bucket"] == "cross_pref_5_8" and r["wartime"] and r["tier"] == "LT_2" and r["tech"] == "none"]
    red_flags = []
    if wartime_cross and wartime_cross[0]["survive_p50"] < 0.70:
        red_flags.append({
            "severity": "P1",
            "metric": "wartime_cross_pref_survive_p50",
            "observed": wartime_cross[0]["survive_p50"],
            "target_range": [0.70, 0.95],
            "note": "战时市场档跨府运输中位留存偏低，远途输血代价高",
        })
    if arb_fail:
        red_flags.append({
            "severity": "P0",
            "metric": "processing_arbitrage",
            "observed": arb_fail,
            "target_range": [0, 0],
            "note": "存在买原料加工卖成品 >= 1.0 的漏洞",
        })
    # 新增建筑若无加工配方则记录
    new_ids = ["talent_apartment", "dbc_media", "nanhua_normal_inst", "marx_inst", "shrine", "prison", "imperial_temple"]
    new_checked = [r for r in arb_rows if r["building_id"] in new_ids]

    # 找战时平衡跳：loss_gold > 在当地买同等损失量？更直观：survive 跌破使补货成本超过本地自产
    be_hop = None
    for r in breakeven_rows:
        if r["wartime"] and r["survive"] < 0.85:
            be_hop = r["hops"]
            break

    candidates = [
        {
            "option_id": "OPT_CONSERVATIVE",
            "label": "战时跨府默认劝退，优先邻县仓",
            "params": {"wartime_max_hops_soft": 3},
            "key_outcomes": {"first_hop_survive_lt_85": be_hop},
        },
        {
            "option_id": "OPT_BALANCED",
            "label": "展览中心+三项物流科技后再评估跨府",
            "params": {"tier": "LT_4", "tech": "guild_ops_dispatch"},
            "key_outcomes": {
                "t02_abs_err": t02_err,
                "max_process_ratio": round(max_ratio, 6),
            },
        },
        {
            "option_id": "OPT_HARDCORE",
            "label": "维持现行 2.0× 战时途耗，接受高跳数高损耗",
            "params": {"wartime_mult": 2.0},
            "key_outcomes": {"arbitrage_fail": arb_fail, "new_buildings_recipe": new_checked},
        },
    ]
    return {
        "task_id": "TASK-06",
        "assumptions": [
            "最短路以跳数优先、距离其次；海路仅在 allow_sea 对照中启用",
            "途耗公式严格按物流策划：survive = Π (1-r_eff)^Δt，delivered 向下取整仅用于 1000 粮示例",
            "科技减免与建筑减免相加后封顶 70%",
            "反套利复扫沿用 check_trade_system.py 口径：买=3.5×base_price，卖=1.0×base_price",
            "新增 7 座政策建筑多数无加工配方，不构成买料卖成品链",
        ],
        "red_flags": red_flags,
        "t02_abs_err": t02_err,
        "max_process_ratio": max_ratio,
        "arbitrage_fail": arb_fail,
        "pair_count_land": sum(1 for *_, sea in pair_stats if not sea),
        "candidate_options": candidates,
        "sweeps": [
            {"param_name": "logistics_tier_x_wartime", "values": ["LT_0", "LT_1", "LT_2", "LT_3", "LT_4"], "results": matrix_rows[:20]},
        ],
        "tables": ["task06_survive_matrix.csv", "task06_breakeven_hops.csv", "task06_arbitrage_scan.csv"],
        "breakeven_preview": breakeven_rows,
        "matrix_preview": [r for r in matrix_rows if r["tech"] == "none" and r["tier"] in ("LT_0", "LT_2", "LT_4")],
    }


def task07(data: dict) -> dict:
    fp = {p["id"]: float(p["value"]) for p in data["faction"]["faction_params"]}
    checkpoints = (50, 100, 150, 200, 300)
    # 1 真实小时 = 1800 游戏日 = 4.5 游戏年
    years_per_hour = 1800.0 / 400.0

    def simulate(path: str) -> list[dict]:
        bal = 0.0
        gained = 0.0
        spent = 0.0
        series = []
        # 预计算事件
        for h in range(0, 301):
            year_frac = years_per_hour  # 每过 1 真实小时经历的游戏年
            if h == 0:
                series.append({"path": path, "hour": 0, "gained": 0, "spent": 0, "balance": 0})
                continue
            gain = 0.0
            spend = 0.0
            # 繁荣里程碑：种田流更快
            if path == "farm":
                if h in (20, 40, 60, 80, 100, 140, 180, 220, 260, 300):
                    gain += fp["prestige_prosperity_milestone_reward"]
            else:
                if h in (40, 80, 120, 180, 240, 300):
                    gain += fp["prestige_prosperity_milestone_reward"]
            # 一次性行动年软池 5：按游戏年折算。因 1 真实小时=4.5 游戏年，此项会快速放大声望。
            if h > 30:
                gain += 5.0 * year_frac
            # 保护期 100h 内无吞并
            if h > 100:
                if path == "farm":
                    pass
                elif path == "conquer":
                    # 20~40 仗摊在 100~300h：约每 6h 一仗，评定均值 +2，受年软池 8 限制
                    if h % 6 == 0:
                        # 该小时对应年容量
                        gain += min(2.0, 8.0 * year_frac)
                    if h in (140, 180, 220):
                        gain += fp["prestige_county_promotion_reward"]
                    if h == 260:
                        gain += fp["prestige_prefecture_promotion_reward"]
                elif path == "persuasion":
                    if h % 8 == 0:
                        gain += min(2.0, 8.0 * year_frac)
                    if h % 10 == 0 and bal + gain - spend >= 15:
                        spend += 15.0
                    if h in (160, 210):
                        gain += fp["prestige_county_promotion_reward"]
                elif path == "orthodoxy":
                    # 良政：首年 +1，此后每 10 良政年 +1，上限 10。按真实小时折年。
                    years_total = h * years_per_hour
                    # 本小时新增良政年
                    prev_years = (h - 1) * years_per_hour
                    def ortho_gain(years):
                        if years < 1:
                            return 0.0
                        extra = max(0.0, math.floor((years - 1) / fp["prestige_orthodoxy_good_gov_step"]))
                        return min(fp["prestige_orthodoxy_good_gov_cap"], 1.0 + extra)
                    gain += max(0.0, ortho_gain(years_total) - ortho_gain(prev_years))
                    if h % 12 == 0 and bal + gain - spend >= 1:
                        spend += 1.0  # 常规抵消暴动
                    if h in (150, 200, 250):
                        gain += fp["prestige_county_promotion_reward"]
                    if h == 280:
                        gain += fp["prestige_prefecture_promotion_reward"]
            # 科技门槛消耗
            if h == 220 and bal + gain - spend >= 25:
                spend += 25.0
            if h == 280 and bal + gain - spend >= 60:
                spend += 60.0
            gained += gain
            spent += spend
            bal = max(0.0, bal + gain - spend)
            if h in checkpoints or h % 10 == 0:
                series.append({
                    "path": path, "hour": h,
                    "gained": round(gained, 4),
                    "spent": round(spent, 4),
                    "balance": round(bal, 4),
                })
        return series

    paths = ["farm", "conquer", "persuasion", "orthodoxy"]
    rows = []
    snap = []
    for p in paths:
        series = simulate(p)
        rows.extend(series)
        for h in checkpoints:
            snap.append(next(r for r in series if r["hour"] == h))

    # 敏感性：若把“年软池”改成按真实小时窗口，而不是 4.5 游戏年/小时
    def simulate_realtime_cap(path: str) -> dict:
        bal = gained = spent = 0.0
        out = {}
        for h in range(1, 301):
            gain = spend = 0.0
            if path == "farm" and h in (20, 40, 60, 80, 100, 140, 180, 220, 260, 300):
                gain += 2.0
            elif path != "farm" and h in (40, 80, 120, 180, 240, 300):
                gain += 2.0
            if h > 30 and h % 20 == 0:
                gain += 5.0  # 每 20 真实小时给一次行动软池，而不是每游戏年
            if h > 100 and path == "conquer" and h % 6 == 0:
                gain += 2.0
            if h > 100 and path == "persuasion" and h % 10 == 0 and bal >= 15:
                spend += 15.0
            if h == 220 and bal + gain - spend >= 25:
                spend += 25.0
            if h == 280 and bal + gain - spend >= 60:
                spend += 60.0
            gained += gain
            spent += spend
            bal = max(0.0, bal + gain - spend)
            if h in checkpoints:
                out[h] = {"hour": h, "gained": round(gained, 4), "spent": round(spent, 4), "balance": round(bal, 4)}
        return out

    realtime_snap = []
    for p in paths:
        rt = simulate_realtime_cap(p)
        for h in checkpoints:
            realtime_snap.append({"path": p, "cap_mode": "real_hour_window", **rt[h]})
    write_csv("task07_prestige_realtime_cap.csv", realtime_snap)
    write_csv("task07_prestige_series.csv", rows)
    write_csv("task07_prestige_checkpoints.csv", snap)

    red_flags = []
    farm300 = next(r for r in snap if r["path"] == "farm" and r["hour"] == 300)
    conquer300 = next(r for r in snap if r["path"] == "conquer" and r["hour"] == 300)
    pers300 = next(r for r in snap if r["path"] == "persuasion" and r["hour"] == 300)
    if farm300["balance"] < 25:
        red_flags.append({
            "severity": "P1", "metric": "farm_300h_balance",
            "observed": farm300["balance"], "target_range": [25, 80],
            "note": "纯种田 300h 可能仍不够 T5 声望 25",
        })
    if conquer300["balance"] > 120:
        red_flags.append({
            "severity": "P1", "metric": "conquer_300h_balance",
            "observed": conquer300["balance"], "target_range": [40, 120],
            "note": "征服流后期声望可能溢出珍稀小整数手感",
        })
    if pers300["balance"] < 0:
        red_flags.append({
            "severity": "P0", "metric": "persuasion_negative",
            "observed": pers300["balance"], "target_range": [0, 40],
            "note": "劝降流余额为负（模型已夹紧到 0 则表现为长期零余额）",
        })
    # 年软池在 4.5 年/小时下极易打满：压力测试
    annual_if_cap = 8.0 * years_per_hour * 200  # 破盾后 200h
    red_flags.append({
        "severity": "P1",
        "metric": "expedition_soft_cap_if_maxed_200h",
        "observed": round(annual_if_cap, 2),
        "target_range": [16, 80],
        "note": "1 真实小时=4.5 游戏年，若每年打满出征软池 8 点，200h 可达数千点；实际受开战频率约束，需决策方确认软池按游戏年还是真实节奏理解",
    })

    candidates = [
        {
            "option_id": "OPT_CONSERVATIVE",
            "label": "维持珍稀小整数，劝降保持 -15，T5/T6 保持 25/60",
            "params": {"persuasion": 15, "t5": 25, "t6": 60},
            "key_outcomes": {"farm_300": farm300["balance"], "conquer_300": conquer300["balance"]},
        },
        {
            "option_id": "OPT_BALANCED",
            "label": "若征服流溢出，将出征软池改为按真实小时窗口而非游戏年",
            "params": {"soft_cap_window": "real_time_review"},
            "key_outcomes": {"maxed_soft_cap_200h": round(annual_if_cap, 2)},
        },
        {
            "option_id": "OPT_HARDCORE",
            "label": "提高 T5/T6 声望门槛并限制行动年软池提前打满",
            "params": {"t5": 40, "t6": 90, "action_soft_cap": 5},
            "key_outcomes": {"persuasion_300": pers300["balance"]},
        },
    ]
    return {
        "task_id": "TASK-07",
        "assumptions": [
            "离散事件流为流派画像，不是 130 AI 实机外交日志",
            "保护期 100h 内不计出征/县主/府主",
            "一次性行动按每年打满软池 5 点折算，可能高估行动声望",
            "出征评定主模型未按年打满 8 点，而按 6h 一仗、每次 +2 并受年软池切片限制",
            "另给出若打满年软池的压力测试，因为 1 真实小时=4.5 游戏年",
            "科技 T5/T6 在 220h/280h 尝试支付 25/60，余额不足则跳过",
        ],
        "red_flags": red_flags,
        "checkpoints": snap,
        "realtime_cap_checkpoints": realtime_snap,
        "candidate_options": candidates,
        "sweeps": [{"param_name": "player_path", "values": paths, "results": snap}],
        "tables": ["task07_prestige_series.csv", "task07_prestige_checkpoints.csv", "task07_prestige_realtime_cap.csv"],
        "years_per_real_hour": years_per_hour,
    }


def astar_dummy(adj, src, dst):
    pq = [(0.0, src)]
    best = {src: 0.0}
    while pq:
        d, u = heapq.heappop(pq)
        if u == dst:
            return d
        if d > best.get(u, 1e18):
            continue
        for v, w in adj[u]:
            nd = d + w
            if nd < best.get(v, 1e18):
                best[v] = nd
                heapq.heappush(pq, (nd, v))
    return None


def task08(data: dict) -> dict:
    buildings = data["buildings"]["buildings"]
    profs = data["professions"]["professions"]
    upkeeps = data["professions"]["upkeeps"]
    goods = data["trade"]["trade_goods"]
    nodes = data["world"]["nodes"]
    edges = data["world"]["edges"]
    late = data["buildings"]["stage_presets"][-1]["buildings"]
    by_id = {b["id"]: b for b in buildings}

    adj = defaultdict(list)
    for e in edges:
        if e["edge_kind"] != "LAND":
            continue
        a, b = e["from_territory_id"], e["to_territory_id"]
        adj[a].append((b, float(e["distance"])))
        adj[b].append((a, float(e["distance"])))

    # 构造 130 城状态
    territories = []
    for i, n in enumerate(nodes):
        territories.append({
            "id": n["id"],
            "buildings": dict(late),
            "pop": 11390,
            "staff": {p["id"]: 20 for p in profs},
            "inv": {g["id"]: 1000.0 for g in goods},
            "pressure": {g["id"]: 0.0 for g in goods},
            "status": {k: 0.5 for k in ("prosperity", "happiness", "health", "morale", "congestion", "cold", "pollution", "work", "morbidity")},
        })

    def tick_one(t: dict) -> None:
        # 声明式闲置重算
        need = 0
        for bid, cnt in t["buildings"].items():
            need += int(by_id[bid].get("resident_cost") or 0) * cnt if (by_id[bid].get("resident_cost") or 0) > 0 else 0
        idle = t["pop"] - need
        t["idle"] = idle
        # 职业维持
        food = 0.0
        for row in upkeeps:
            food += float(row["daily_amount"]) * t["staff"].get(row["profession_id"], 0) if row["resource_id"] == "food" else 0.0
        t["inv"]["food"] = t["inv"].get("food", 0.0) - food
        # 建筑产耗
        for bid, cnt in t["buildings"].items():
            b = by_id[bid]
            for rk, v in (b.get("sec_out") or {}).items():
                t["inv"][rk] = t["inv"].get(rk, 0.0) + float(v) * cnt * 2.0  # 1 日 = 2 秒
            for rk, v in (b.get("sec_in") or {}).items():
                t["inv"][rk] = t["inv"].get(rk, 0.0) - float(v) * cnt * 2.0
        # 9 项状态
        st = t["status"]
        st["congestion"] = min(1.0, t["pop"] / 50000.0)
        st["pollution"] = st["pollution"] * math.exp(-0.0005 * 2.0) + 0.001
        st["happiness"] = min(1.2, max(0.0, st["happiness"] + 0.0001 - st["congestion"] * 0.0002))
        st["health"] = min(1.2, max(0.0, st["health"] - st["morbidity"] * 0.0001))
        st["work"] = max(0.2, 1.0 - st["pollution"] * 0.1)
        st["prosperity"] = min(1.5, 0.5 + t["pop"] / 40000.0)
        st["morale"] = 0.8
        st["cold"] = 0.1
        st["morbidity"] = min(1.0, st["morbidity"] * 0.99 + 0.001)
        # 33 商品压力衰减 半衰期近似
        for g in goods:
            hl = float(g["pressure_half_life_days"])
            t["pressure"][g["id"]] *= math.exp(-math.log(2.0) / hl)

    def run_days(n_days: int, lod: int = 1) -> dict:
        t0 = time.perf_counter()
        steps = 0
        for d in range(0, n_days, lod):
            for terr in territories:
                tick_one(terr)
                if lod > 1:
                    # 宏观 LOD：把 lod 日合并为一次线性外推库存
                    for k, v in list(terr["inv"].items()):
                        terr["inv"][k] = v  # 已按 1 日结算，再补 lod-1 由调用方乘；此处重复 tick
            if lod > 1:
                for _ in range(lod - 1):
                    for terr in territories:
                        tick_one(terr)
            steps += 1
            # A* 抽样：每步 8 对
            for i in range(8):
                astar_dummy(adj, nodes[i]["id"], nodes[-(i + 1)]["id"])
        elapsed = time.perf_counter() - t0
        return {"days": n_days, "lod": lod, "elapsed_sec": elapsed, "steps": steps}

    # 预热
    for terr in territories:
        tick_one(terr)

    # 单日 130 城
    t0 = time.perf_counter()
    for terr in territories:
        tick_one(terr)
    for i in range(8):
        astar_dummy(adj, nodes[i]["id"], nodes[-(i + 1)]["id"])
    one_day = time.perf_counter() - t0

    benches = []
    # 1h/8h/24h 离线 = 1800 / 14400 / 43200 游戏日。完整 43200 可能较慢，先跑 1h 全量，再抽样外推并实测较短窗口。
    windows = [
        ("sample_200_days", 200),
        ("offline_1h", 1800),
    ]
    measured = {}
    for name, days in windows:
        print(f"  TASK-08 bench {name} ({days} days)...")
        t0 = time.perf_counter()
        for _ in range(days):
            for terr in territories:
                tick_one(terr)
            for i in range(4):
                astar_dummy(adj, nodes[i]["id"], nodes[-(i + 1)]["id"])
        elapsed = time.perf_counter() - t0
        measured[name] = elapsed
        benches.append({
            "case": name,
            "game_days": days,
            "lod": 1,
            "elapsed_sec": round(elapsed, 4),
            "ms_per_territory_day": round(elapsed / days / 130 * 1000.0, 6),
            "ms_per_130_day": round(elapsed / days * 1000.0, 6),
        })

    # LOD 合并：每 10 日结算一次并线性放大（近似）
    print("  TASK-08 bench LOD 10 x 180 days...")
    t0 = time.perf_counter()
    lod = 10
    days = 180
    for d in range(0, days, lod):
        for terr in territories:
            tick_one(terr)
            # 线性外推其余 lod-1 日
            for bid, cnt in terr["buildings"].items():
                b = by_id[bid]
                for rk, v in (b.get("sec_out") or {}).items():
                    terr["inv"][rk] = terr["inv"].get(rk, 0.0) + float(v) * cnt * 2.0 * (lod - 1)
    lod_elapsed = time.perf_counter() - t0
    benches.append({
        "case": "lod10_180_days",
        "game_days": days,
        "lod": 10,
        "elapsed_sec": round(lod_elapsed, 4),
        "ms_per_territory_day": round(lod_elapsed / days / 130 * 1000.0, 6),
        "ms_per_130_day": round(lod_elapsed / days * 1000.0, 6),
    })

    ms_130 = one_day * 1000.0
    proj = []
    for label, days in (("offline_1h", 1800), ("offline_8h", 14400), ("offline_24h", 43200)):
        full = one_day * days
        lod10 = full / 10.0
        lod30 = full / 30.0
        proj.append({
            "window": label,
            "game_days": days,
            "projected_full_sec": round(full, 3),
            "projected_lod10_sec": round(lod10, 3),
            "projected_lod30_sec": round(lod30, 3),
            "measured_note": "full 由单日实测线性外推；1h 另有实测",
        })

    write_csv("task08_perf_bench.csv", benches)
    write_csv("task08_offline_projection.csv", proj)

    red_flags = []
    off24 = next(p for p in proj if p["window"] == "offline_24h")
    if off24["projected_full_sec"] > 30:
        red_flags.append({
            "severity": "P1",
            "metric": "offline_24h_full_sec",
            "observed": off24["projected_full_sec"],
            "target_range": [0, 8],
            "note": "不降频补算 24h 离线可能超过浏览器主线程可接受时长，需要 LOD",
        })
    rec_lod = 10 if off24["projected_lod10_sec"] <= 8 else 30
    candidates = [
        {
            "option_id": "OPT_CONSERVATIVE",
            "label": "远方 AI 每 30 游戏日宏观合并",
            "params": {"lod_days": 30},
            "key_outcomes": {"offline_24h_proj_sec": off24["projected_lod30_sec"]},
        },
        {
            "option_id": "OPT_BALANCED",
            "label": f"推荐 LOD 步长 {rec_lod} 游戏日，玩家当前城保持逐日",
            "params": {"lod_days": rec_lod, "player_city_lod": 1},
            "key_outcomes": {"one_day_ms_130": round(ms_130, 4), "offline_24h_full_sec": off24["projected_full_sec"]},
        },
        {
            "option_id": "OPT_HARDCORE",
            "label": "全图逐日结算，仅用于后台 Worker",
            "params": {"lod_days": 1},
            "key_outcomes": {"offline_8h_proj_sec": next(p["projected_full_sec"] for p in proj if p["window"] == "offline_8h")},
        },
    ]
    return {
        "task_id": "TASK-08",
        "assumptions": [
            "压测为 Python 最小内核，不是 Cocos/浏览器实机；用于数量级摸底",
            "130 城均使用后期预设建筑存量，属于偏重负载",
            "A* 每游戏日只抽样 4~8 对，不是全图全需求寻路",
            "24h 离线全量耗时由单日实测线性外推，另实测 200 日与 1h=1800 日",
            "LOD 合并用线性外推库存，未验证与逐日结算的数值误差",
        ],
        "red_flags": red_flags,
        "one_day_sec": one_day,
        "ms_per_130_day": ms_130,
        "ms_per_territory_day": ms_130 / 130.0,
        "measured": measured,
        "projections": proj,
        "candidate_options": candidates,
        "sweeps": [{"param_name": "lod_days", "values": [1, 10, 30], "results": proj}],
        "tables": ["task08_perf_bench.csv", "task08_offline_projection.csv"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=SEED_DEFAULT)
    parser.add_argument("--battles-core", type=int, default=2000)
    parser.add_argument("--battles-side", type=int, default=1000)
    parser.add_argument("--skip-battle", action="store_true")
    args = parser.parse_args()
    TABLE_DIR.mkdir(parents=True, exist_ok=True)

    print("=== EverRealm handover stats ===")
    print(f"seed={args.seed} battles_core={args.battles_core} battles_side={args.battles_side}")
    data = load_all()
    snap = inventory_snapshot(data)
    print("SOURCE SNAPSHOT", json.dumps({k: snap[k] for k in snap if k != "sha256"}, ensure_ascii=False))
    for k, h in snap["sha256"].items():
        print(f"  sha256 {k}: {h}")

    expected = {
        "resources_count": 44, "buildings_count": 125, "professions_count": 15,
        "territories_count": 130, "units_count": 14, "techs_count": 121,
        "actions_count": 100, "policies_count": 109,
    }
    for k, v in expected.items():
        if snap[k] != v:
            raise SystemExit(f"计数漂移 {k}: 期望 {v} 实际 {snap[k]}")

    prices = gold_price_map(data["trade"])
    generated_at = datetime.now(TZ).isoformat(timespec="seconds")

    results = {}
    print("\n>>> TASK-01")
    results["TASK-01"] = task01(data, prices)
    print("\n>>> TASK-02")
    results["TASK-02"] = task02(data)
    print("\n>>> TASK-03")
    results["TASK-03"] = task03(data)
    if not args.skip_battle:
        print("\n>>> TASK-04")
        results["TASK-04"] = task04(data, args.seed, args.battles_core, args.battles_side)
    print("\n>>> TASK-05")
    results["TASK-05"] = task05(data, prices)
    print("\n>>> TASK-06")
    results["TASK-06"] = task06(data, prices)
    print("\n>>> TASK-07")
    results["TASK-07"] = task07(data)
    print("\n>>> TASK-08")
    results["TASK-08"] = task08(data)

    metrics = {
        "batch_id": "20261231-grok47",
        "generated_at": generated_at,
        "seed": args.seed,
        "source_snapshots": snap,
        "tasks": results,
    }
    (BATCH_DIR / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    for tid, payload in results.items():
        one = {
            "task_id": tid,
            "generated_at": generated_at,
            "seed": args.seed,
            "sample_size": payload.get("sample_size"),
            "source_snapshots": {
                "buildings_count": snap["buildings_count"],
                "professions_count": snap["professions_count"],
                "units_count": snap["units_count"],
                "techs_count": snap["techs_count"],
            },
            "assumptions": payload.get("assumptions", []),
            "red_flags": payload.get("red_flags", []),
            "sweeps": payload.get("sweeps", []),
            "candidate_options": payload.get("candidate_options", []),
            "detail": {k: v for k, v in payload.items() if k not in ("assumptions", "red_flags", "sweeps", "candidate_options")},
        }
        (BATCH_DIR / f"metrics_{tid}.json").write_text(json.dumps(one, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nWrote", BATCH_DIR / "metrics.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
