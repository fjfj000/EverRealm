#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
兵种与军官培养体系跨模块外键与战斗引擎闭环自检脚本。

读取单一事实源：
  - docs/设定/兵种/输入/units.json
  - docs/设定/资源/输入/resources.json
  - docs/设定/建筑/输入/buildings.json
  - docs/设定/领地/输入/territory_hierarchy.json

执行 6 项强制校验：
  1. 跨模块外键零断链：培养建筑、训练资源、日常维持资源、潘洲府遗迹特色 ID 全部真实存在
  2. 4 座培养建筑梯度完整性（barracks / tactical_camp / ordnance_factory / war_college）
  3. 12 兵种（含零弹药民兵与潘洲车大炮）、仇恨矩阵与克制矩阵完整性
  4. 4 档士兵军阶单调递增性 + 民兵/战争机器锁定 0 阶校验 + 3 策略整数抽取守恒测试（100列/20上/5长抽50）
  5. 10 级军官编制硬上限（每三级领地顶级将官<=1、次顶级校官<=5）+ 全歼伤亡率=1.0 + 技能 CD/持续合法性
  6. 前期战斗知识冷启动节奏核算（兵营产出 vs 弹药车间/战术营/战争学院/重装厂门槛）

用法：
  python3 docs/设定/兵种/工具/check_unit_system.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
UNIT_PATH = Path(__file__).resolve().parent.parent / "输入" / "units.json"
RESOURCE_PATH = ROOT / "docs" / "设定" / "资源" / "输入" / "resources.json"
BUILDING_PATH = ROOT / "docs" / "设定" / "建筑" / "输入" / "buildings.json"
TERRITORY_PATH = ROOT / "docs" / "设定" / "领地" / "输入" / "territory_hierarchy.json"


def select_troops_by_policy(buckets: dict[int, int], target: int, policy: str) -> dict[int, int]:
    """三策略确定性整数取兵算法：ELITE_FIRST / BALANCED / ROOKIE_FIRST，保证总和严格等于 target。"""
    total = sum(buckets.values())
    assert 0 <= target <= total
    ranks_desc = sorted(buckets.keys(), reverse=True)
    ranks_asc = sorted(buckets.keys())
    picked = {r: 0 for r in buckets}

    if policy == "ELITE_FIRST":
        rem = target
        for r in ranks_desc:
            take = min(buckets[r], rem)
            picked[r] = take
            rem -= take
    elif policy == "ROOKIE_FIRST":
        rem = target
        for r in ranks_asc:
            take = min(buckets[r], rem)
            picked[r] = take
            rem -= take
    elif policy == "BALANCED":
        # 最大余数法：余数相同时高阶优先，100% 确定性且严格守恒
        exact = {r: (buckets[r] * target / total) if total > 0 else 0.0 for r in buckets}
        for r in buckets:
            picked[r] = min(buckets[r], math.floor(exact[r]))
        rem = target - sum(picked.values())
        order = sorted(buckets.keys(), key=lambda r: (exact[r] - picked[r], r), reverse=True)
        for r in order:
            if rem <= 0:
                break
            if picked[r] < buckets[r]:
                picked[r] += 1
                rem -= 1
    else:
        raise ValueError(f"未知取兵策略: {policy}")

    assert sum(picked.values()) == target
    assert all(0 <= picked[r] <= buckets[r] for r in buckets)
    return picked


def main() -> int:
    u_spec = json.loads(UNIT_PATH.read_text(encoding="utf-8"))
    r_spec = json.loads(RESOURCE_PATH.read_text(encoding="utf-8"))
    b_spec = json.loads(BUILDING_PATH.read_text(encoding="utf-8"))
    t_spec = json.loads(TERRITORY_PATH.read_text(encoding="utf-8"))

    res_ids = {x["id"] for x in r_spec["resources"]}
    bld_by_id = {x["id"]: x for x in b_spec["buildings"]}
    trait_ids = {
        tr["id"]
        for owner in (t_spec["prefectures"] + t_spec["counties"])
        for tr in owner["traits"]
    }

    errors: list[str] = []
    units = u_spec["units"]
    unit_by_id = {u["id"]: u for u in units}

    # 1. 5 座培养建筑检查（含 T5 科技兵工厂）
    required_blds = ("barracks", "tactical_camp", "ordnance_factory", "war_college", "tech_arsenal")
    for bid in required_blds:
        if bid not in bld_by_id:
            errors.append(f"buildings.json 缺少培养建筑: {bid}")

    # 2. 14 兵种外键与基础数值不变量（9战斗+5辅助，含科技机械狗与侦察无人机；僧侣兵待TD-01联调后入表）
    if len(units) != 14:
        errors.append(f"兵种数量应为 14（9战斗+5辅助），当前 {len(units)}")
    for u in units:
        uid = u["id"]
        if u["training_building_id"] not in bld_by_id:
            errors.append(f"兵种 {uid} 引用未知培养建筑: {u['training_building_id']}")
        if u["prerequisite_unit_id"] and u["prerequisite_unit_id"] not in unit_by_id:
            errors.append(f"兵种 {uid} 引用未知前置兵种: {u['prerequisite_unit_id']}")
        if u["unlock_trait_id"] and u["unlock_trait_id"] not in trait_ids:
            errors.append(f"兵种 {uid} 引用未知领地特色: {u['unlock_trait_id']}")
        if u["max_hp"] <= 0 or u["battlefield_capacity"] <= 0 or u["damage_taken_mult"] <= 0:
            errors.append(f"兵种 {uid} 的 HP/容量/承伤倍率必须 > 0")
        # 校验出征评定静态基准战力分 power_score 必须为正数
        if float(u.get("power_score", 0.0)) <= 0:
            errors.append(f"兵种 {uid} 缺少合法的基准战力分 power_score (>0)")
        if not (0.0 <= u["survival_rate"] <= 1.0):
            errors.append(f"兵种 {uid} 生存率越界: {u['survival_rate']}")
        if u["category"] == "AUXILIARY" and u["attack"] != 0:
            errors.append(f"辅助兵种 {uid} 攻击力应为 0")
        for rk, v in u["train_cost"].items():
            if rk not in res_ids or v <= 0:
                errors.append(f"兵种 {uid} train_cost 资源非法: {rk}={v}")
        for rk, v in u["daily_upkeep"].items():
            if rk not in res_ids or v <= 0:
                errors.append(f"兵种 {uid} daily_upkeep 资源非法: {rk}={v}")

    # 民兵零弹药与战争机器锁定 0 阶校验，并校验基准战力梯度 militia < infantry < war_machine
    if not (unit_by_id["militia"]["power_score"] < unit_by_id["infantry"]["power_score"] < unit_by_id["war_machine"]["power_score"]):
        errors.append("基准战力分梯度异常：应满足 militia < infantry < war_machine")
    if unit_by_id["militia"]["ammo_per_round"] != 0 or unit_by_id["militia"]["can_rank_up"]:
        errors.append("民兵必须为 0 弹药且不可升军阶")
    if unit_by_id["war_machine"]["can_rank_up"] or not unit_by_id["war_machine"]["morale_immune"]:
        errors.append("战争机器必须锁定 0 阶且免疫士气")
    for drone_id in ("mech_dog", "recon_drone"):
        du = unit_by_id[drone_id]
        if du["can_rank_up"] or not du["morale_immune"] or du["daily_upkeep"] or du["train_pop"] != 0:
            errors.append(f"无人科技兵种 {drone_id} 必须为 0 人口、0 日常维持、锁 0 阶且免疫士气")
    if unit_by_id["chariot_cannon"]["unlock_trait_id"] != "TR_P_PZ_3":
        errors.append("车大炮必须绑定潘洲府遗迹特色 TR_P_PZ_3")

    # 3. 仇恨矩阵与克制矩阵完整性
    combat_ids = {u["id"] for u in units if u["category"] == "COMBAT"}
    hate_attackers = {h["attacker"] for h in u_spec["hate_matrix"]}
    if hate_attackers != combat_ids:
        errors.append(f"仇恨矩阵覆盖的战斗兵种不完整: 缺 {combat_ids - hate_attackers}")
    expected_targets = combat_ids | {"auxiliary"}
    for h in u_spec["hate_matrix"]:
        if set(h["weights"].keys()) != expected_targets:
            errors.append(f"仇恨行 {h['attacker']} 目标键不完整")
        if any(v < 0 for v in h["weights"].values()):
            errors.append(f"仇恨行 {h['attacker']} 含负权重")

    for c in u_spec["counter_matrix"]:
        if c["attacker_id"] not in unit_by_id:
            errors.append(f"克制项 {c['id']} 攻击兵种非法: {c['attacker_id']}")
        if c["target_id"] != "FIXED_DEFENSE" and c["target_id"] not in unit_by_id:
            errors.append(f"克制项 {c['id']} 目标非法: {c['target_id']}")

    # 4. 4 档士兵军阶单调递增 + 三策略整数抽取验证
    ranks = u_spec["soldier_ranks"]
    if len(ranks) != 4:
        errors.append(f"士兵军阶应为 4 档，当前 {len(ranks)}")
    for i, rk in enumerate(ranks):
        if rk["rank_tier"] != i:
            errors.append(f"士兵军阶序号不连续: {rk}")
        if i > 0:
            prev = ranks[i - 1]
            if not (rk["attack_mult"] > prev["attack_mult"] and rk["hp_mult"] > prev["hp_mult"] and rk["daily_upkeep_mult"] > prev["daily_upkeep_mult"]):
                errors.append(f"士兵军阶 {rk['name']} 倍率未严格递增")

    sample = {0: 100, 2: 20, 3: 5}
    p_elite = select_troops_by_policy(sample, 50, "ELITE_FIRST")
    p_bal = select_troops_by_policy(sample, 50, "BALANCED")
    p_rook = select_troops_by_policy(sample, 50, "ROOKIE_FIRST")
    assert p_elite == {0: 25, 2: 20, 3: 5}
    assert p_bal == {0: 40, 2: 8, 3: 2}
    assert p_rook == {0: 50, 2: 0, 3: 0}

    # 5. 10 级军官编制与技能校验
    officers = u_spec["officer_ranks"]
    if len(officers) != 10:
        errors.append(f"军官军衔应为 10 级（少尉~上将），当前 {len(officers)}")
    for o in officers:
        if o["quota_tier"] == "SUPREME" and o["territory_quota_limit"] != 1:
            errors.append(f"顶级将官 {o['name']} 领地限额应为 1")
        if o["quota_tier"] == "SENIOR" and o["territory_quota_limit"] != 5:
            errors.append(f"次顶级校官 {o['name']} 领地限额应为 5")
        if abs(o["annihilation_death_rate"] - 1.0) > 1e-9:
            errors.append(f"军官 {o['name']} 全歼阵亡率应遵循全败设计 (=1.0)")

    for sk in u_spec["officer_skills"]:
        if sk["skill_type"] == "ACTIVE" and sk["cooldown_ticks"] <= 0:
            errors.append(f"主动技能 {sk['name']} 必须配置 >0 的冷却 CD")
        if sk["skill_type"] == "PASSIVE" and sk["cooldown_ticks"] != 0:
            errors.append(f"被动技能 {sk['name']} 不应有冷却 CD")

    # 5.5 校核最新建筑与战斗知识口径（兵营1.8/h、重装厂无上限、战争学院耗科学、5大流派×15技能）
    ck_rate_h = bld_by_id["barracks"]["sec_out"].get("combat_knowledge", 0.0) * 3600.0
    if abs(ck_rate_h - 1.8) > 1e-6:
        errors.append(f"兵营战斗知识每真实小时产出应为 1.8，当前 {ck_rate_h:.4f}")
    if bld_by_id["ordnance_factory"].get("max_per_territory", -1) != 0:
        errors.append("重装军工厂不应设定领地上限（max_per_territory 应为 0）")
    if "science" not in bld_by_id["war_college"].get("first_cost", {}):
        errors.append("战争学院建造成本必须同时消耗科学（science）")
    trees = {s["tree"] for s in u_spec["officer_skills"]}
    if len(trees) != 5 or len(u_spec["officer_skills"]) != 15:
        errors.append(f"军官首版技能初稿应为 5 大流派 × 15 张卡，当前 {len(trees)} 流派 / {len(u_spec['officer_skills'])} 张")

    # 6. 打印关键校验摘要
    print(f"=== 一、4 座培养建筑战斗知识冷启动节奏（1座兵营 0.0005/s = {ck_rate_h:.1f}点/h；杀敌期望 0.1/人） ===")
    for bid in ("ammo_shop", "tactical_camp", "war_college", "ordnance_factory"):
        if bid in bld_by_id:
            ck = bld_by_id[bid]["first_cost"].get("combat_knowledge", 0)
            hrs = ck / ck_rate_h if ck_rate_h > 0 else float("inf")
            print(f"  {bld_by_id[bid]['name']:8s} ({bid:16s}) | 需战斗知识 {ck:4d} | 单兵营纯挂机约 {hrs:5.1f} 真实小时（实战打山贼/会战大幅提速）")

    print("\n=== 二、高阶士兵三策略取兵验证（库存：列兵100 / 上士20 / 军士长5，出征50人） ===")
    print(f"  精锐优先 (ELITE_FIRST) : 列兵={p_elite[0]}, 上士={p_elite[2]}, 军士长={p_elite[3]} (合计={sum(p_elite.values())})")
    print(f"  均衡混编 (BALANCED)    : 列兵={p_bal[0]}, 上士={p_bal[2]}, 军士长={p_bal[3]} (合计={sum(p_bal.values())})")
    print(f"  新兵优先 (ROOKIE_FIRST): 列兵={p_rook[0]}, 上士={p_rook[2]}, 军士长={p_rook[3]} (合计={sum(p_rook.values())})")

    print("\n=== 三、军官编制与首版技能初稿统计 ===")
    print(f"  军衔 10 级: 基层尉官(Lv1~3, 学院×3上限15) | 次顶级校官(Lv4~7, 领地硬限5名) | 顶级将官(Lv8~10, 领地硬限1名)")
    print(f"  军官技能卡: {len(trees)} 大流派共 {len(u_spec['officer_skills'])} 张（被动 {sum(1 for s in u_spec['officer_skills'] if s['skill_type']=='PASSIVE')} + 手动主动 {sum(1 for s in u_spec['officer_skills'] if s['skill_type']=='ACTIVE')}）")

    print("\n=== 最终校验结论 ===")
    if errors:
        print(f"发现 {len(errors)} 项问题：")
        for e in errors:
            print(f"  - [ERROR] {e}")
        return 1
    print("全部通过！14兵种(含机械狗/侦察无人机) / 5培养建筑 / 4档军阶 / 10级军官编制与技能卡 100% 跨表闭环自洽。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
