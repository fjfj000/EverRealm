#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EverRealm 全项目策划数据跨模块运作模拟。

读取现行输入 JSON 与政策策划文档摘录，在既有模块自检脚本之外补做：
  1. 数据规模、导表接入与文档计数漂移盘点
  2. 三阶段领地文化 / 科学 / 战斗知识 / 信仰产速
  3. 政策可见门槛、科技时代锚点与多领地扩张对照
  4. 声望量纲与信仰科技门槛对照
  5. 尚未接入 Battle Runtime 的离散战斗 Monte Carlo

用法：
  python3 docs/分析/工具/simulate_project_ops.py --seed 20261225 --battles 1000
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT_PATH = Path(__file__).resolve().parent.parent / "全项目策划数据_模拟结果_v1.0.json"

HIT_RATE = 0.90
HATE_EXPONENT = 2.0
PREFERRED_SHARE_CAP = 0.85
MIN_NON_PREFERRED_SHARE = 0.10
MAX_ROUNDS = 240
POLICY_CULTURE_GATES = {1: 100, 2: 1_000, 3: 10_000, 4: 100_000, 5: 1_000_000, 6: 10_000_000}
CK_UNLOCKS = {
    "ammo_shop": 60,
    "tactical_camp": 150,
    "war_college": 200,
    "ordnance_factory": 500,
}


def load_json(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def hours_for(amount: float, per_sec: float) -> float | None:
    if per_sec <= 0:
        return None
    return amount / per_sec / 3600.0


def stage_rates(buildings_spec: dict, preset: dict) -> dict:
    by_id = {b["id"]: b for b in buildings_spec["buildings"]}
    rates = defaultdict(float)
    pop_cap = 0.0
    pop_used = 0.0
    for bid, cnt in preset["buildings"].items():
        b = by_id[bid]
        pop = float(b.get("pop") or 0)
        if pop < 0:
            pop_cap += -pop * cnt
        else:
            pop_used += pop * cnt
        for rk, v in (b.get("sec_out") or {}).items():
            rates[rk] += float(v) * cnt
    return {
        "name": preset["name"],
        "building_count": int(sum(preset["buildings"].values())),
        "pop_cap": pop_cap,
        "pop_used": pop_used,
        "culture_per_sec": rates["culture"],
        "science_per_sec": rates["science"],
        "faith_per_sec": rates["faith"],
        "combat_knowledge_per_sec": rates["combat_knowledge"],
        "food_per_sec": rates["food"],
        "temple_count": int(preset["buildings"].get("temple", 0)),
        "barracks_count": int(preset["buildings"].get("barracks", 0)),
        "has_supercomputer": int(preset["buildings"].get("supercomputer_center", 0)),
        "has_collider": int(preset["buildings"].get("particle_collider", 0)),
        "has_tech_arsenal": int(preset["buildings"].get("tech_arsenal", 0)),
        "science_if_add_supercomputer": rates["science"] + 8.0,
        "science_if_add_supercomputer_and_collider": rates["science"] + 8.0 + 25.0,
    }


def parse_policies(md_text: str) -> list[dict]:
    rows = []
    for line in md_text.splitlines():
        if not (line.startswith("| `") or line.startswith("| **")):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) < 6:
            continue
        # 通用政策首列为 ID；一级府特色政策首列为府名、第二列为 ID
        if cols[0].startswith("`"):
            pid = cols[0].strip("`")
            name = cols[1]
            level_raw = cols[2]
            cost = cols[5] if len(cols) > 5 else ""
        else:
            pid = cols[1].strip("`")
            name = cols[2]
            level_raw = cols[3]
            cost = cols[5] if len(cols) > 5 else ""
        if not re.match(r"^[A-Z][A-Z0-9_]+$", pid):
            continue
        level = int(level_raw) if level_raw.isdigit() else None
        rows.append({"id": pid, "name": name, "level": level, "cost": cost})
    # 去重，保留首次出现
    seen = set()
    uniq = []
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        uniq.append(r)
    return uniq


def largest_remainder(weights: list[float], total: int) -> list[int]:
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


def hate_shares(attacker: str, targets: dict[str, int], hate_map: dict, unit_cat: dict) -> dict[str, float]:
    eligible = {k: v for k, v in targets.items() if v > 0}
    if not eligible:
        return {}
    raw = {}
    row = hate_map.get(attacker, {})
    for tid, cnt in eligible.items():
        key = tid if tid in row else ("auxiliary" if unit_cat.get(tid) == "AUXILIARY" else tid)
        hw = float(row.get(key, 1.0))
        raw[tid] = cnt * (hw ** HATE_EXPONENT)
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
    non_pref = 1.0 - shares[preferred]
    if non_pref < MIN_NON_PREFERRED_SHARE:
        shares[preferred] = 1.0 - MIN_NON_PREFERRED_SHARE
        others = [k for k in shares if k != preferred]
        other_sum = sum(shares[k] for k in others) or 1.0
        for k in others:
            shares[k] = MIN_NON_PREFERRED_SHARE * (shares[k] / other_sum)
    return shares


def simulate_battle(army_a: dict[str, int], army_b: dict[str, int], units: dict, hate_map: dict,
                    counters: dict, rng: random.Random) -> dict:
    """简化离散战斗：同步快照攻击、90% 命中、克制倍率与承伤倍率。不含弹药库存、战壕、军官与士气。"""
    unit_cat = {uid: u["category"] for uid, u in units.items()}

    def make_side(comp: dict[str, int]) -> dict:
        side = {}
        for uid, n in comp.items():
            if n <= 0:
                continue
            u = units[uid]
            side[uid] = {"count": n, "hp": n * float(u["max_hp"])}
        return side

    side = {"A": make_side(army_a), "B": make_side(army_b)}
    hits = misses = 0
    dmg_dealt = {"A": 0.0, "B": 0.0}
    alloc_log = []

    def living_counts(s: dict) -> dict[str, int]:
        return {uid: st["count"] for uid, st in s.items() if st["count"] > 0}

    def total_hp(s: dict) -> float:
        return sum(st["hp"] for st in s.values())

    winner = "draw"
    rounds_done = 0
    for rnd in range(1, MAX_ROUNDS + 1):
        rounds_done = rnd
        plans = []  # (side_key, target_side, attacker_id, target_id, hits, damage_each)
        for atk_key, def_key in (("A", "B"), ("B", "A")):
            targets = living_counts(side[def_key])
            if not targets:
                continue
            for uid, st in side[atk_key].items():
                u = units[uid]
                interval = int(u["attack_interval_rounds"])
                if st["count"] <= 0 or interval <= 0 or float(u["attack"]) <= 0:
                    continue
                if (rnd - 1) % interval != 0:
                    continue
                budget = st["count"]
                shares = hate_shares(uid, targets, hate_map, unit_cat)
                keys = list(shares.keys())
                alloc = largest_remainder([shares[k] for k in keys], budget)
                if rnd == 1:
                    alloc_log.append({
                        "side": atk_key,
                        "attacker": uid,
                        "alloc": {keys[i]: alloc[i] for i in range(len(keys))},
                    })
                for i, tid in enumerate(keys):
                    n_atk = alloc[i]
                    if n_atk <= 0:
                        continue
                    n_hit = sum(1 for _ in range(n_atk) if rng.random() < HIT_RATE)
                    n_miss = n_atk - n_hit
                    hits += n_hit
                    misses += n_miss
                    if n_hit <= 0:
                        continue
                    mult = float(counters.get((uid, tid), 1.0))
                    dmg_each = float(u["attack"]) * mult * float(units[tid]["damage_taken_mult"])
                    plans.append((atk_key, def_key, tid, n_hit, dmg_each))
        # 同步应用伤害
        for atk_key, def_key, tid, n_hit, dmg_each in plans:
            st = side[def_key].get(tid)
            if not st or st["count"] <= 0:
                continue
            dmg = n_hit * dmg_each
            st["hp"] = max(0.0, st["hp"] - dmg)
            dmg_dealt[atk_key] += dmg
            max_hp = float(units[tid]["max_hp"])
            st["count"] = int(math.ceil(st["hp"] / max_hp - 1e-12)) if st["hp"] > 0 else 0
        hp_a = total_hp(side["A"])
        hp_b = total_hp(side["B"])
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
        "winner": winner,
        "rounds": rounds_done,
        "hits": hits,
        "misses": misses,
        "remain_a": {uid: st["count"] for uid, st in side["A"].items()},
        "remain_b": {uid: st["count"] for uid, st in side["B"].items()},
        "first_round_alloc": alloc_log,
        "hp_a": total_hp(side["A"]),
        "hp_b": total_hp(side["B"]),
    }


def summarize_battles(results: list[dict]) -> dict:
    n = len(results)
    wins_a = sum(1 for r in results if r["winner"] == "A")
    wins_b = sum(1 for r in results if r["winner"] == "B")
    draws = n - wins_a - wins_b
    rounds = [r["rounds"] for r in results]
    hit_rate = (
        sum(r["hits"] for r in results) / max(1, sum(r["hits"] + r["misses"] for r in results))
    )
    rounds_sorted = sorted(rounds)
    p90 = rounds_sorted[min(n - 1, int(math.ceil(0.9 * n) - 1))]
    return {
        "n": n,
        "win_rate_a": wins_a / n,
        "win_rate_b": wins_b / n,
        "draw_rate": draws / n,
        "rounds_mean": statistics.mean(rounds),
        "rounds_median": statistics.median(rounds),
        "rounds_p90": p90,
        "hit_rate": hit_rate,
        "remain_a_mean": dict(Counter()),
    }


def run_scenario(name: str, army_a: dict, army_b: dict, units: dict, hate_map: dict,
                 counters: dict, seed: int, n: int) -> dict:
    results = []
    first_alloc = None
    remain_a = defaultdict(float)
    remain_b = defaultdict(float)
    for i in range(n):
        rng = random.Random(seed + i)
        r = simulate_battle(army_a, army_b, units, hate_map, counters, rng)
        results.append(r)
        if first_alloc is None:
            first_alloc = r["first_round_alloc"]
        for uid, c in r["remain_a"].items():
            remain_a[uid] += c
        for uid, c in r["remain_b"].items():
            remain_b[uid] += c
    summary = summarize_battles(results)
    summary["name"] = name
    summary["army_a"] = army_a
    summary["army_b"] = army_b
    summary["seed_start"] = seed
    summary["first_round_alloc_seed0"] = first_alloc
    summary["remain_a_mean"] = {k: v / n for k, v in remain_a.items()}
    summary["remain_b_mean"] = {k: v / n for k, v in remain_b.items()}
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=20261225)
    parser.add_argument("--battles", type=int, default=1000)
    args = parser.parse_args()
    print(f"seed={args.seed} battles_per_scenario={args.battles}")

    resources = load_json("docs/设定/资源/输入/resources.json")
    buildings = load_json("docs/设定/建筑/输入/buildings.json")
    territory_h = load_json("docs/设定/领地/输入/territory_hierarchy.json")
    faction = load_json("docs/设定/势力/输入/faction_status.json")
    units_spec = load_json("docs/设定/兵种/输入/units.json")
    tech = load_json("docs/科技/输入/tech_tree.json")
    actions = load_json("docs/一次性行动/输入/one_time_actions.json")
    policy_md = (ROOT / "docs/政策/政策模块策划设计文档_v2.0.md").read_text(encoding="utf-8")

    units = {u["id"]: u for u in units_spec["units"]}
    hate_map = {row["attacker"]: row["weights"] for row in units_spec["hate_matrix"]}
    counters = {(c["attacker_id"], c["target_id"]): c["multiplier"] for c in units_spec["counter_matrix"]}

    inventory = {
        "resources": len(resources["resources"]),
        "buildings": len(buildings["buildings"]),
        "prefectures": len(territory_h["prefectures"]),
        "counties": len(territory_h["counties"]),
        "territories": len(territory_h["territories"]),
        "units": len(units_spec["units"]),
        "combat_units": sum(1 for u in units_spec["units"] if u["category"] == "COMBAT"),
        "aux_units": sum(1 for u in units_spec["units"] if u["category"] == "AUXILIARY"),
        "techs": len(tech["techs"]),
        "actions": len(actions["actions"]),
        "policies_parsed": 0,
    }

    policies = parse_policies(policy_md)
    inventory["policies_parsed"] = len(policies)
    policy_by_level = Counter(p["level"] for p in policies if p["level"] is not None)

    stages = [stage_rates(buildings, p) for p in buildings["stage_presets"]]
    tech_eras = []
    for era in tech["eras"]:
        techs = [t for t in tech["techs"] if t["era"] == era["id"]]
        sci = sum(float((t.get("cost") or {}).get("science") or 0) for t in techs)
        tech_eras.append({
            "id": era["id"],
            "name": era["name"],
            "hours_anchor": era.get("hours_anchor"),
            "typical_science_per_sec": era.get("typical_science_per_sec"),
            "count": len(techs),
            "science_sum": sci,
            "hours_at_typical": hours_for(sci, float(era.get("typical_science_per_sec") or 0)),
        })

    progression = []
    for st in stages:
        row = {
            "stage": st["name"],
            "culture_per_sec": st["culture_per_sec"],
            "science_per_sec": st["science_per_sec"],
            "faith_per_sec": st["faith_per_sec"],
            "ck_per_sec": st["combat_knowledge_per_sec"],
            "policy_hours": {str(lv): hours_for(gate, st["culture_per_sec"]) for lv, gate in POLICY_CULTURE_GATES.items()},
            "ck_hours": {k: hours_for(v, st["combat_knowledge_per_sec"]) for k, v in CK_UNLOCKS.items()},
            "faith_hours_t2_30": hours_for(30, st["faith_per_sec"]),
            "science_vs_tech_typical": {},
        }
        for era in tech_eras:
            typical = float(era["typical_science_per_sec"] or 0)
            row["science_vs_tech_typical"][era["id"]] = {
                "stage_science": st["science_per_sec"],
                "typical": typical,
                "ratio": (st["science_per_sec"] / typical) if typical else None,
                "territories_to_match_typical": (typical / st["science_per_sec"]) if st["science_per_sec"] else None,
            }
        progression.append(row)

    multi = []
    late = stages[-1]
    for n_city, label in ((1, "单城后期"), (5, "5城中后期"), (15, "15城后期"), (25, "25城终局")):
        sci = late["science_per_sec"] * n_city
        cul = late["culture_per_sec"] * n_city
        multi.append({
            "label": label,
            "cities": n_city,
            "science_per_sec": sci,
            "culture_per_sec": cul,
            "hours_policy_lv4": hours_for(100_000, cul),
            "hours_policy_lv5": hours_for(1_000_000, cul),
            "hours_policy_lv6": hours_for(10_000_000, cul),
            "t4_typical": 180.0,
            "t5_typical": 1000.0,
            "t6_typical": 2200.0,
            "t4_ratio": sci / 180.0,
            "t5_ratio": sci / 1000.0,
            "t6_ratio": sci / 2200.0,
        })

    prestige_actions = {a["id"]: a["base_amount"] for a in faction["prestige_actions"]}
    prestige_techs = []
    faith_techs = []
    for t in tech["techs"]:
        cost = t.get("cost") or {}
        if cost.get("prestige"):
            prestige_techs.append({"id": t["id"], "era": t["era"], "prestige": cost["prestige"]})
        if cost.get("faith"):
            faith_techs.append({"id": t["id"], "era": t["era"], "faith": cost["faith"]})

    faith_curve = []
    temple_rate = 0.0002
    for n_temple in (1, 3, 10):
        faith_curve.append({
            "temples": n_temple,
            "faith_per_sec": temple_rate * n_temple,
            "hours_for_30": hours_for(30, temple_rate * n_temple),
            "hours_for_200": hours_for(200, temple_rate * n_temple),
            "hours_for_800": hours_for(800, temple_rate * n_temple),
        })

    missing_policy_buildings = []
    bld_ids = {b["id"] for b in buildings["buildings"]}
    for bid in ("prison", "dbc_media", "shrine", "tai_miao", "marx_institute"):
        if bid not in bld_ids:
            missing_policy_buildings.append(bid)

    runtime_counts = {}
    for rel, key in (
        ("assets/resources/config/resource/Resource.json", "Resource"),
        ("assets/resources/config/building/Building.json", "Building"),
        ("assets/resources/config/unit/Unit.json", "Unit"),
        ("assets/resources/config/territory/Territory.json", "Territory"),
    ):
        runtime_counts[key] = len(load_json(rel)[key])

    scenarios = [
        ("hate_A", {"machine_gunner": 10, "infantry": 100}, {"sniper": 10, "infantry": 100}),
        ("hate_B", {"machine_gunner": 10, "sniper": 10}, {"sniper": 20}),
        ("counter_sniper_mg", {"sniper": 10}, {"machine_gunner": 10}),
        ("counter_aa_wm_5v1", {"anti_armor": 5}, {"war_machine": 1}),
        ("counter_aa_wm_10v2", {"anti_armor": 10}, {"war_machine": 2}),
        ("scale_inf_50", {"infantry": 50}, {"infantry": 50}),
        ("scale_inf_100", {"infantry": 100}, {"infantry": 100}),
        ("scale_inf_200", {"infantry": 200}, {"infantry": 200}),
        ("militia_vs_inf_100", {"militia": 100}, {"infantry": 100}),
        ("mixed_aa_vs_wm", {"anti_armor": 10, "infantry": 90}, {"war_machine": 2, "infantry": 80}),
        ("mixed_few_aa_vs_wm", {"anti_armor": 5, "infantry": 95}, {"war_machine": 1, "infantry": 99}),
    ]
    battles = []
    for i, (name, a, b) in enumerate(scenarios):
        print(f"running {name} ...")
        battles.append(run_scenario(name, a, b, units, hate_map, counters, args.seed + i * 10_000, args.battles))

    # 仇恨场景：统计防守狙击对进攻机枪的首轮分配占比（多种子重跑首轮分配）
    hate_focus = []
    for i in range(args.battles):
        rng = random.Random(args.seed + 90_000 + i)
        r = simulate_battle({"machine_gunner": 10, "infantry": 100}, {"sniper": 10, "infantry": 100},
                            units, hate_map, counters, rng)
        for item in r["first_round_alloc"]:
            if item["side"] == "B" and item["attacker"] == "sniper":
                total = sum(item["alloc"].values()) or 1
                hate_focus.append(item["alloc"].get("machine_gunner", 0) / total)
    hate_float = hate_shares(
        "sniper",
        {"machine_gunner": 10, "infantry": 100},
        hate_map,
        {uid: u["category"] for uid, u in units.items()},
    )
    hate_focus_sorted = sorted(hate_focus)

    result = {
        "seed": args.seed,
        "battles_per_scenario": args.battles,
        "inventory": inventory,
        "runtime_counts": runtime_counts,
        "policy_by_level": dict(policy_by_level),
        "stages": stages,
        "tech_eras": tech_eras,
        "progression": progression,
        "multi_city_late": multi,
        "prestige_actions": prestige_actions,
        "prestige_techs": prestige_techs,
        "faith_techs": faith_techs,
        "faith_curve_temple": faith_curve,
        "missing_policy_buildings": missing_policy_buildings,
        "action_risk": dict(Counter(a["risk_tier"] for a in actions["actions"])),
        "battles": battles,
        "hate_A_defender_sniper_mg_share": {
            "mean": statistics.mean(hate_focus) if hate_focus else None,
            "median": statistics.median(hate_focus) if hate_focus else None,
            "p10": hate_focus_sorted[int(0.1 * (len(hate_focus_sorted) - 1))] if hate_focus_sorted else None,
            "p90": hate_focus_sorted[int(0.9 * (len(hate_focus_sorted) - 1))] if hate_focus_sorted else None,
            "cap": PREFERRED_SHARE_CAP,
            "float_share_after_cap": hate_float.get("machine_gunner"),
        },
        "assumptions": [
            "战斗模拟尚未接入 Battle Runtime，按技术文档公式做离散推演",
            "弹药库存视为充足，不模拟战壕、军官技能、士气与伤员转化",
            "多领地模型假设各城达到同一阶段预设且文化/科学线性加总",
            "政策条目从策划文档表格摘录，尚无独立输入 JSON",
        ],
    }
    OUT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {OUT_PATH}")

    print("\n=== 阶段产速 ===")
    for st in stages:
        print(
            f"{st['name']}: culture {st['culture_per_sec']:.4f}/s | science {st['science_per_sec']:.4f}/s | "
            f"faith {st['faith_per_sec']:.6f}/s | ck {st['combat_knowledge_per_sec']:.6f}/s | "
            f"temple {st['temple_count']} | supercomputer {st['has_supercomputer']}"
        )
    print("\n=== 战斗摘要 ===")
    for b in battles:
        print(
            f"{b['name']}: A胜 {b['win_rate_a']:.3f} | 时长均值 {b['rounds_mean']:.1f} / 中位 {b['rounds_median']:.1f} / "
            f"P90 {b['rounds_p90']} | 命中 {b['hit_rate']:.3f}"
        )
    print("hate_A sniper->MG share", result["hate_A_defender_sniper_mg_share"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
