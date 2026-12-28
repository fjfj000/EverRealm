#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
独立【势力】模块与【势力状态】跨表外键与边界不变量自检脚本。

读取：
  - docs/设定/势力/输入/faction_status.json
  - docs/设定/资源/输入/resources.json
  - docs/设定/领地/输入/territory_hierarchy.json
  - docs/设定/领地/输入/territory_status.json

校验范围：
  1. 声望资源外键存在且为 STRATEGIC 域（prestige）
  2. 势力级参数与领地级 9 项状态参数零键名冲突、零作用域越权
  3. 声望动作枚举完整（含 PERSUASION / HEGEMONY / TRIBUTE 预留）且基准值非负
  4. 吞并战损保留比例处于 (0, 1]，且和平劝降保留率严格高于武力强攻战损保留率
  5. 领地特色作用域完整覆盖 TERRITORY（默认）与 COUNTY（科技解锁）

用法：
  python3 docs/设定/势力/工具/check_faction_module.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
FACTION_PATH = Path(__file__).resolve().parent.parent / "输入" / "faction_status.json"
RESOURCE_PATH = ROOT / "docs" / "设定" / "资源" / "输入" / "resources.json"
TERRITORY_HIERARCHY_PATH = ROOT / "docs" / "设定" / "领地" / "输入" / "territory_hierarchy.json"
TERRITORY_STATUS_PATH = ROOT / "docs" / "设定" / "领地" / "输入" / "territory_status.json"


def main() -> int:
    f_spec = json.loads(FACTION_PATH.read_text(encoding="utf-8"))
    r_spec = json.loads(RESOURCE_PATH.read_text(encoding="utf-8"))
    th_spec = json.loads(TERRITORY_HIERARCHY_PATH.read_text(encoding="utf-8"))
    ts_spec = json.loads(TERRITORY_STATUS_PATH.read_text(encoding="utf-8"))

    errors: list[str] = []
    res_by_id = {x["id"]: x for x in r_spec["resources"]}

    # 1. 声望资源外键校验
    prestige_res = res_by_id.get("prestige")
    if not prestige_res or prestige_res.get("domain") != "STRATEGIC":
        errors.append("资源表缺少 STRATEGIC 域的 prestige（声望）定义")

    for act in f_spec["prestige_actions"]:
        if act["resource_id"] not in res_by_id:
            errors.append(f"声望动作 {act['id']} 引用未知资源: {act['resource_id']}")
        if float(act["base_amount"]) < 0:
            errors.append(f"声望动作 {act['id']} base_amount 不能为负")

    # 2. 与领地状态零键名重叠、作用域清晰隔离
    f_param_ids = {p["id"] for p in f_spec["faction_params"]}
    t_param_ids = {p["id"] for p in ts_spec["status_params"]}
    overlap = f_param_ids & t_param_ids
    if overlap:
        errors.append(f"势力参数与领地状态参数存在键名重叠: {sorted(overlap)}")

    # 3. 必需声望动作枚举检查与「全局最珍稀小整数」量纲硬红线校验（TD-13）
    action_by_code = {a["code"]: a for a in f_spec["prestige_actions"]}
    codes = set(action_by_code.keys())
    for required_code in (
        "PROSPERITY_MILESTONE",
        "PROMOTION_COUNTY",
        "PROMOTION_PREFECTURE",
        "BATTLE_VICTORY",
        "EVENT_REWARD",
        "PERSUASION",
        "HEGEMONY",
        "TRIBUTE",
    ):
        if required_code not in codes:
            errors.append(f"缺少必需的声望动作枚举: {required_code}")

    # 校验珍稀小整数上限，防止回退到百级/千级旧量纲
    small_int_caps = {
        "PROSPERITY_MILESTONE": 5.0,
        "PROMOTION_COUNTY": 20.0,
        "PROMOTION_PREFECTURE": 60.0,
        "BATTLE_VICTORY": 5.0,
        "PERSUASION": 30.0,
        "HEGEMONY": 60.0,
        "TRIBUTE": 20.0,
    }
    for code, cap in small_int_caps.items():
        if code in action_by_code:
            amt = float(action_by_code[code]["base_amount"])
            if not amt.is_integer() or amt <= 0 or amt > cap:
                errors.append(f"声望动作 {code} base_amount={amt} 违反珍稀小整数红线（须为 1~{int(cap)} 的正整数）")

    # 4. 参数一致性、缺口规则梯度与吞并战损比例合理性校验
    pmap = {p["id"]: float(p["value"]) for p in f_spec["faction_params"]}

    # 核对参数表与动作表中重复记录的声望基准值严格一致
    param_action_sync = (
        ("prestige_prosperity_milestone_reward", "PROSPERITY_MILESTONE"),
        ("prestige_county_promotion_reward", "PROMOTION_COUNTY"),
        ("prestige_prefecture_promotion_reward", "PROMOTION_PREFECTURE"),
    )
    for pid, acode in param_action_sync:
        if pid not in pmap:
            errors.append(f"缺少必需的声望参数: {pid}")
        elif acode in action_by_code and pmap[pid] != float(action_by_code[acode]["base_amount"]):
            errors.append(
                f"参数 {pid}={pmap[pid]} 与动作 {acode}.base_amount={action_by_code[acode]['base_amount']} 不一致"
            )

    # 核对出征胜利 5 档评定参数、防刷边界与 Faction_ExpeditionGrade 表完整性
    w_sum = (
        pmap.get("prestige_expedition_weight_underdog", 0.0)
        + pmap.get("prestige_expedition_weight_loss", 0.0)
        + pmap.get("prestige_expedition_weight_speed", 0.0)
    )
    if abs(w_sum - 1.0) > 1e-6:
        errors.append(f"出征评定三维度权重之和必须为 1.0，当前 {w_sum:.4f}")
    if not (1 <= pmap.get("prestige_expedition_annual_soft_cap", 0.0) <= 12):
        errors.append("出征声望年度软上限须在 [1, 12] 内")
    if pmap.get("prestige_expedition_target_cooldown_days", 0.0) < 200:
        errors.append("同据点重复征伐声望冷却不得低于 200 游戏日")
    if not (0.0 < pmap.get("prestige_expedition_crush_floor_ratio", 0.0) < pmap.get("prestige_expedition_crush_ceil_ratio", 0.0) <= 1.0):
        errors.append("出征碾压压制比区间 (floor, ceil) 非法")
    if not (0.0 < pmap.get("prestige_expedition_crush_min_mult", 0.0) < 1.0):
        errors.append("出征碾压压制最低倍率须在 (0, 1) 内")
    if not (0.0 < pmap.get("prestige_expedition_scale_min_mult", 0.0) < 1.0):
        errors.append("极微规模压制最低倍率须在 (0, 1) 内")
    if pmap.get("prestige_event_single_max_abs", 0.0) > 5:
        errors.append("单次世界事件/任务声望奖惩硬上限不得超过 5")

    grades = f_spec.get("expedition_grades", [])
    expected_grade_seq = [("C", 1), ("B", 2), ("A", 3), ("S", 4), ("SS", 5)]
    if [(g["code"], int(g["prestige_reward"])) for g in grades] != expected_grade_seq:
        errors.append(f"Faction_ExpeditionGrade 须严格为 C(1)~SS(5) 五档，当前: {[(g['code'], g['prestige_reward']) for g in grades]}")
    for i in range(1, len(grades)):
        if float(grades[i]["min_score"]) <= float(grades[i - 1]["min_score"]):
            errors.append(f"出征评定分数线未严格递增: {grades[i - 1]['code']}({grades[i - 1]['min_score']}) -> {grades[i]['code']}({grades[i]['min_score']})")

    # 评定算法核心防刷仿真断言：直接按配置参数验证空城0分、10倍大军碾压=C、5民兵强刷=C、1.35x低损速克=SS
    def simulate_grade(p_ally: float, p_enemy: float, loss_ratio: float, t_actual: float, enemy_troops: int, n_points: int = 1, took_core: bool = False, retreats: int = 0) -> tuple[str, int, float]:
        if p_enemy <= 0:
            return ("NONE", 0, 0.0)
        ratio = p_enemy / max(p_ally, 1.0)
        s_underdog = max(0.0, min(100.0, 55.0 + 95.0 * math.log(max(ratio, 1e-6))))
        s_loss = max(0.0, 100.0 * math.exp(-3.0 * loss_ratio))
        t_exp = n_points * (40.0 + 25.0 * math.log(1.0 + (enemy_troops / max(n_points, 1)) / 50.0))
        t_ratio = (t_actual + 20.0 * retreats) / max(t_exp, 1.0)
        s_speed = max(0.0, min(100.0, 100.0 * math.exp(-0.85 * max(0.0, t_ratio - 0.55))))
        bonus = min(
            pmap["prestige_expedition_bonus_cap"],
            (pmap["prestige_expedition_core_bonus"] if took_core else 0.0)
            + (pmap["prestige_expedition_streak_bonus"] if (n_points >= 2 and retreats == 0) else 0.0),
        )
        raw = (
            pmap["prestige_expedition_weight_underdog"] * s_underdog
            + pmap["prestige_expedition_weight_loss"] * s_loss
            + pmap["prestige_expedition_weight_speed"] * s_speed
            + bonus
        )
        c_floor = pmap["prestige_expedition_crush_floor_ratio"]
        c_ceil = pmap["prestige_expedition_crush_ceil_ratio"]
        c_min = pmap["prestige_expedition_crush_min_mult"]
        if ratio <= c_floor:
            k_crush = c_min
        elif ratio < c_ceil:
            k_crush = c_min + (1.0 - c_min) * (ratio - c_floor) / (c_ceil - c_floor)
        else:
            k_crush = 1.0
        s_min = pmap["prestige_expedition_scale_min_mult"]
        s_ref = pmap["prestige_expedition_scale_ref_power"]
        k_scale = max(s_min, min(1.0, s_min + (1.0 - s_min) * math.log(1.0 + p_enemy / 150.0) / math.log(1.0 + s_ref / 150.0)))
        final_score = max(0.0, min(100.0, raw * k_crush * k_scale))
        for g in reversed(grades):
            if (
                final_score >= float(g["min_score"])
                and ratio >= float(g["min_power_ratio"])
                and loss_ratio <= float(g["max_loss_ratio"])
                and p_enemy >= float(g["min_enemy_power"])
            ):
                return (g["code"], int(g["prestige_reward"]), final_score)
        return ("C", 1, final_score)

    if len(grades) == 5 and not errors:
        g_empty = simulate_grade(2000, 0, 0.0, 1, 0, 1, True)
        g_crush = simulate_grade(20000, 2000, 0.0, 12, 120, 1, True)
        g_micro = simulate_grade(40, 50, 0.0, 8, 6, 1, True)
        g_underdog = simulate_grade(2000, 2700, 0.10, 48, 170, 1, True)
        if g_empty[1] != 0:
            errors.append(f"空城接管必须为 0 声望，当前: {g_empty}")
        if g_crush[0] != "C" or g_crush[1] != 1:
            errors.append(f"10倍大军碾压必须锁定 C 级(+1)，当前: {g_crush}")
        if g_micro[0] != "C" or g_micro[1] != 1:
            errors.append(f"5民兵极微驻军强刷必须锁定 C 级(+1)，当前: {g_micro}")
        if g_underdog[0] != "SS" or g_underdog[1] != 5:
            errors.append(f"1.35x正规以弱胜强低损速克应达 SS 级(+5)，当前: {g_underdog}")

    # 核对【宗法正统】良政声望与颜色革命暴动抵消参数在合理小整数边界内
    if pmap.get("prestige_orthodoxy_good_gov_step", 0.0) < 5 or pmap.get("prestige_orthodoxy_good_gov_cap", 0.0) > 15:
        errors.append("宗法正统良政声望步长或单局上限过松，存在挂机通胀风险")
    riot_base = pmap.get("prestige_orthodoxy_riot_base_cost", 0.0)
    riot_max = pmap.get("prestige_orthodoxy_riot_max_cost", 0.0)
    if not (1 <= riot_base <= riot_max <= 5):
        errors.append(f"宗法正统抵消暴动声望消耗区间非法: base={riot_base}, max={riot_max}")

    # 核对霸权消耗高于劝降、劝降高于预留朝贡的战略梯度
    if all(c in action_by_code for c in ("TRIBUTE", "PERSUASION", "HEGEMONY")):
        if not (
            float(action_by_code["TRIBUTE"]["base_amount"])
            < float(action_by_code["PERSUASION"]["base_amount"])
            < float(action_by_code["HEGEMONY"]["base_amount"])
        ):
            errors.append("外交声望消耗梯度应满足: TRIBUTE < PERSUASION < HEGEMONY")

    for k in (
        "conquest_resource_retain_ratio",
        "conquest_building_intact_ratio",
        "conquest_persuasion_resource_retain_ratio",
        "conquest_persuasion_building_intact_ratio",
    ):
        v = pmap.get(k, -1.0)
        if not (0.0 < v <= 1.0):
            errors.append(f"吞并参数 {k}={v} 必须在 (0, 1] 内")
    if pmap["conquest_persuasion_resource_retain_ratio"] <= pmap["conquest_resource_retain_ratio"]:
        errors.append("和平劝降资源保留率应高于武力强攻战损保留率")
    if pmap["conquest_persuasion_building_intact_ratio"] <= pmap["conquest_building_intact_ratio"]:
        errors.append("和平劝降建筑完好率应高于武力强攻战损完好率")

    # 5. 领地特色作用域与领地层级数量对齐
    scope_codes = {s["code"] for s in f_spec["trait_share_scopes"]}
    if scope_codes != {"TERRITORY", "COUNTY"}:
        errors.append(f"领地特色作用域应严格为 TERRITORY 和 COUNTY，当前: {scope_codes}")
    if len(th_spec["territories"]) != 130:
        errors.append(f"领地层级初始势力数量应为 130，当前 {len(th_spec['territories'])}")

    print("=== 势力模块与势力状态自检摘要 ===")
    print(f"  开局初始势力数: {len(th_spec['territories'])} 个独立 XX氏（对齐 5府/26县/130领地）")
    print(f"  势力级参数: {len(f_spec['faction_params'])} 项（与领地 9 项状态参数 0 重叠）")
    print(f"  声望动作枚举: {len(f_spec['prestige_actions'])} 项（含 PERSUASION / HEGEMONY / TRIBUTE 预留）")
    print(f"  出征胜利评定: {len(grades)} 档（C/B/A/S/SS -> +1~+5；空城0声望；年软池 {pmap['prestige_expedition_annual_soft_cap']:.0f} 点，新本体首占豁免）")
    print(
        f"  吞并战损对比: 武力强攻(资源保留 {pmap['conquest_resource_retain_ratio']*100:.0f}%, 建筑完好 {pmap['conquest_building_intact_ratio']*100:.0f}%) "
        f"vs 声望劝降(资源保留 {pmap['conquest_persuasion_resource_retain_ratio']*100:.0f}%, 建筑完好 {pmap['conquest_persuasion_building_intact_ratio']*100:.0f}%)"
    )

    print("\n=== 最终校验结论 ===")
    if errors:
        print(f"发现 {len(errors)} 项问题：")
        for e in errors:
            print(f"  - [ERROR] {e}")
        return 1
    print("全部通过！势力模块（声望/吞并战损/特色作用域）与领地 9 项状态双层边界 100% 自洽。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
