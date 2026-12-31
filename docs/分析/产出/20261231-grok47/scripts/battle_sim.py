#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
可复现离散轮次战斗仿真器（尚未接入 Battle Runtime）。

对齐《出征与战斗系统技术设计文档 v2.2》：
  - 同步快照攻击
  - 仇恨幂次分配 + 首选上限 85% / 非首选保底 10%
  - 最大余数法整数预算
  - 命中与落空分离（二项抽样）
  - 克制仅作用于命中
  - 军阶攻/血倍率、高地承伤 ×0.8、战壕 30% 转移、军官被动、援军疲惫 -15% 士气
  - 伤员按生存率转化；弹药按实际攻击人数扣除
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

HIT_RATE = 0.90
PREFERRED_SHARE_CAP = 0.85
MIN_NON_PREFERRED_SHARE = 0.10
MAX_ROUNDS = 240
HIGHLAND_TAKEN = 0.80
TRENCH_TRANSFER = 0.30
TRENCH_SELF_REDUCE = 0.40
FATIGUE_MORALE = 0.85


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


def hate_shares(
    attacker: str,
    targets: dict[str, int],
    hate_map: dict,
    unit_cat: dict,
    hate_exponent: float,
) -> dict[str, float]:
    eligible = {k: v for k, v in targets.items() if v > 0}
    if not eligible:
        return {}
    raw = {}
    row = hate_map.get(attacker, {})
    for tid, cnt in eligible.items():
        key = tid if tid in row else ("auxiliary" if unit_cat.get(tid) == "AUXILIARY" else tid)
        hw = float(row.get(key, 1.0))
        raw[tid] = cnt * (hw ** hate_exponent)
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


def _make_side(comp: dict[str, int], units: dict, ranks: dict, rank_tier: int) -> dict[str, dict]:
    side = {}
    for uid, n in comp.items():
        if n <= 0:
            continue
        u = units[uid]
        can_rank = bool(u.get("can_rank_up"))
        tier = rank_tier if can_rank else 0
        rk = ranks[tier]
        hp_each = float(u["max_hp"]) * float(rk["hp_mult"])
        side[uid] = {
            "count": int(n),
            "hp": float(n) * hp_each,
            "hp_each": hp_each,
            "rank_tier": tier,
            "attack_mult": float(rk["attack_mult"]) if can_rank else 1.0,
            "survival": min(0.95, float(u.get("survival_rate") or 0.5) + float(rk.get("survival_bonus") or 0.0)),
        }
    return side


def simulate_battle(
    army_a: dict[str, int],
    army_b: dict[str, int],
    units: dict,
    hate_map: dict,
    counters: dict,
    ranks: dict,
    rng: np.random.Generator,
    *,
    hate_exponent: float = 2.0,
    rank_a: int = 0,
    rank_b: int = 0,
    highland_b: bool = False,
    trench_b: bool = False,
    engineers_b: int = 0,
    officer_a: dict | None = None,
    officer_b: dict | None = None,
    fatigue_b: bool = False,
    ammo_unlimited: bool = True,
) -> dict[str, Any]:
    """单场离散战斗。A 为进攻方，B 为防守方。"""
    unit_cat = {uid: u["category"] for uid, u in units.items()}
    side = {
        "A": _make_side(army_a, units, ranks, rank_a),
        "B": _make_side(army_b, units, ranks, rank_b),
    }
    start_count = {
        "A": {uid: st["count"] for uid, st in side["A"].items()},
        "B": {uid: st["count"] for uid, st in side["B"].items()},
    }
    ammo = {"A": 10**9, "B": 10**9}
    if not ammo_unlimited:
        ammo = {"A": 4000, "B": 4000}

    trench_hp = 0.0
    if trench_b:
        trench_hp = float(min(3000, 500 + 100 * max(0, engineers_b)))

    hits = misses = 0
    ammo_used = {"A": 0, "B": 0}
    dmg_dealt = {"A": 0.0, "B": 0.0}
    first_alloc = []

    def living_counts(s: dict) -> dict[str, int]:
        return {uid: st["count"] for uid, st in s.items() if st["count"] > 0}

    def total_hp(s: dict) -> float:
        return sum(st["hp"] for st in s.values())

    def morale_mult(side_key: str, uid: str) -> float:
        u = units[uid]
        if u.get("morale_immune"):
            return 1.0
        m = 1.0
        officer = officer_a if side_key == "A" else officer_b
        if officer:
            m *= 1.0 + float(officer.get("morale_bonus") or 0.0)
        if fatigue_b and side_key == "B":
            m *= FATIGUE_MORALE
        return m

    def hit_rate(side_key: str) -> float:
        officer = officer_a if side_key == "A" else officer_b
        bonus = float(officer.get("hit_bonus") or 0.0) if officer else 0.0
        return min(1.0, max(0.0, HIT_RATE + bonus))

    winner = "draw"
    rounds_done = 0
    for rnd in range(1, MAX_ROUNDS + 1):
        rounds_done = rnd
        plans = []
        pending_trench = 0.0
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
                ammo_each = int(u.get("ammo_per_round") or 0)
                if ammo_each > 0:
                    affordable = ammo[atk_key] // ammo_each
                    budget = min(budget, affordable)
                if budget <= 0:
                    continue
                shares = hate_shares(uid, targets, hate_map, unit_cat, hate_exponent)
                keys = list(shares.keys())
                alloc = largest_remainder([shares[k] for k in keys], budget)
                if rnd == 1:
                    first_alloc.append({
                        "side": atk_key,
                        "attacker": uid,
                        "alloc": {keys[i]: alloc[i] for i in range(len(keys))},
                    })
                hr = hit_rate(atk_key)
                atk_mult = st["attack_mult"] * morale_mult(atk_key, uid)
                for i, tid in enumerate(keys):
                    n_atk = alloc[i]
                    if n_atk <= 0:
                        continue
                    n_hit = int(rng.binomial(n_atk, hr))
                    n_miss = n_atk - n_hit
                    hits += n_hit
                    misses += n_miss
                    if ammo_each > 0:
                        spent = n_atk * ammo_each
                        ammo[atk_key] -= spent
                        ammo_used[atk_key] += spent
                    if n_hit <= 0:
                        continue
                    mult = float(counters.get((uid, tid), 1.0))
                    taken = float(units[tid]["damage_taken_mult"])
                    if highland_b and def_key == "B":
                        taken *= HIGHLAND_TAKEN
                    dmg_each = float(u["attack"]) * atk_mult * mult * taken
                    raw = n_hit * dmg_each
                    # 战壕只拦截打向防守方的伤害
                    if trench_b and def_key == "B" and trench_hp > 0:
                        transfer = raw * TRENCH_TRANSFER
                        pending_trench += transfer
                        raw -= transfer
                    plans.append((def_key, tid, raw))
        if pending_trench > 0 and trench_hp > 0:
            trench_hp = max(0.0, trench_hp - pending_trench * (1.0 - TRENCH_SELF_REDUCE))
        for def_key, tid, dmg in plans:
            st = side[def_key].get(tid)
            if not st or st["count"] <= 0 or dmg <= 0:
                continue
            st["hp"] = max(0.0, st["hp"] - dmg)
            dmg_dealt["A" if def_key == "B" else "B"] += dmg
            hp_each = st["hp_each"]
            new_count = int(math.ceil(st["hp"] / hp_each - 1e-12)) if st["hp"] > 0 else 0
            lost = max(0, st["count"] - new_count)
            # 阵亡候选按生存率转为伤员：伤员退出本场攻击，但不计入永久阵亡。
            # 本模型不模拟医疗兵回补，伤员不再回到前线。
            if lost > 0:
                injured_add = int(round(lost * st["survival"]))
                st["injured"] = int(st.get("injured") or 0) + injured_add
                st["dead"] = int(st.get("dead") or 0) + (lost - injured_add)
            st["count"] = new_count
            st["healthy"] = new_count

        hp_a = total_hp(side["A"])
        hp_b = total_hp(side["B"])
        alive_a = sum(st["count"] for st in side["A"].values())
        alive_b = sum(st["count"] for st in side["B"].values())
        if alive_a <= 0 and alive_b <= 0:
            winner = "draw"
            break
        if alive_b <= 0 or hp_b <= 0:
            winner = "A"
            break
        if alive_a <= 0 or hp_a <= 0:
            winner = "B"
            break

    def remain(sk: str) -> dict[str, int]:
        return {uid: int(st["count"]) for uid, st in side[sk].items()}

    def loss_ratio(sk: str) -> float:
        start = sum(start_count[sk].values()) or 1
        left = sum(remain(sk).values())
        return max(0.0, 1.0 - left / start)

    food_days = 0.0
    # 战斗按轮，近似 1 轮 = 1 游戏日人日消耗（假设，便于对照口粮量级）
    for sk, army in (("A", army_a), ("B", army_b)):
        for uid, n in army.items():
            food_days += n * float((units[uid].get("daily_upkeep") or {}).get("food") or 0.0) * rounds_done

    return {
        "winner": winner,
        "rounds": rounds_done,
        "hits": hits,
        "misses": misses,
        "ammo_a": ammo_used["A"],
        "ammo_b": ammo_used["B"],
        "food_person_days": food_days,
        "remain_a": remain("A"),
        "remain_b": remain("B"),
        "loss_a": loss_ratio("A"),
        "loss_b": loss_ratio("B"),
        "first_round_alloc": first_alloc,
        "hp_a": total_hp(side["A"]),
        "hp_b": total_hp(side["B"]),
        "trench_hp_left": trench_hp,
    }


def wilson_ci(wins: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 0.0)
    p = wins / n
    den = 1.0 + z * z / n
    centre = p + z * z / (2.0 * n)
    margin = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)
    return ((centre - margin) / den, (centre + margin) / den)


def percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(math.ceil(q * len(sorted_vals)) - 1)))
    return float(sorted_vals[idx])


def run_scenario(
    name: str,
    army_a: dict,
    army_b: dict,
    units: dict,
    hate_map: dict,
    counters: dict,
    ranks: dict,
    seed: int,
    n: int,
    **kwargs,
) -> dict:
    rounds = []
    wins_a = wins_b = draws = 0
    hits = misses = 0
    ammo_a = ammo_b = 0.0
    food = 0.0
    loss_a = loss_b = 0.0
    first_alloc = None
    for i in range(n):
        rng = np.random.default_rng(seed + i)
        r = simulate_battle(army_a, army_b, units, hate_map, counters, ranks, rng, **kwargs)
        if first_alloc is None:
            first_alloc = r["first_round_alloc"]
        rounds.append(r["rounds"])
        if r["winner"] == "A":
            wins_a += 1
        elif r["winner"] == "B":
            wins_b += 1
        else:
            draws += 1
        hits += r["hits"]
        misses += r["misses"]
        ammo_a += r["ammo_a"]
        ammo_b += r["ammo_b"]
        food += r["food_person_days"]
        loss_a += r["loss_a"]
        loss_b += r["loss_b"]
    rounds_sorted = sorted(rounds)
    lo, hi = wilson_ci(wins_a, n)
    return {
        "name": name,
        "n": n,
        "seed_start": seed,
        "army_a": army_a,
        "army_b": army_b,
        "win_rate_a": wins_a / n,
        "win_rate_b": wins_b / n,
        "draw_rate": draws / n,
        "win_rate_a_ci95": [lo, hi],
        "rounds_mean": float(sum(rounds) / n),
        "rounds_p10": percentile(rounds_sorted, 0.10),
        "rounds_p50": percentile(rounds_sorted, 0.50),
        "rounds_p90": percentile(rounds_sorted, 0.90),
        "hit_rate": hits / max(1, hits + misses),
        "ammo_a_mean": ammo_a / n,
        "ammo_b_mean": ammo_b / n,
        "food_person_days_mean": food / n,
        "loss_a_mean": loss_a / n,
        "loss_b_mean": loss_b / n,
        "first_round_alloc_seed0": first_alloc,
        "kwargs": {k: v for k, v in kwargs.items() if k != "officer_a" and k != "officer_b"},
    }
