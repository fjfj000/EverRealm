#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
领地层级体系跨模块闭环、去重唯一性与平衡预算自检脚本。

校验范围：
  1. 层级规模：5 一级府 / 26 二级县（6+5+5+5+5）/ 130 三级领地（每县固定 5 个）
  2. 命名唯一性：130 个三级领地名互不重复，130 个初始势力名（XX氏）互不重复且均以「氏」结尾
  3. 跨表外键零断链：所有特色 target_ids 必须在 Resource / Building / 战斗五地形 / 系统指标内真实存在
  4. 二级县特色零重叠：严格校验 26 县之间无重复的 (effect_type, target_id) 组合
  5. 数值均衡与顶点预算：一级府 [95, 110]、常规 25 县 [92, 108]、高凉县(C_PZ_02)为全项目唯一最高预算后期最强县 [116, 128]

用法：
  python3 docs/设定/领地/工具/check_territory_hierarchy.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HIERARCHY_PATH = Path(__file__).resolve().parent.parent / "输入" / "territory_hierarchy.json"
RESOURCE_PATH = ROOT / "docs" / "设定" / "资源" / "输入" / "resources.json"
BUILDING_PATH = ROOT / "docs" / "设定" / "建筑" / "输入" / "buildings.json"

VALID_TERRAINS = {"PLAIN", "FOREST", "HIGHLAND", "RIVERBANK", "BASIN"}
VALID_SYSTEM_TARGETS = {
    "POP_GROWTH", "FOOD_UPKEEP", "TRADE_EFFICIENCY", "PROSPERITY_GROWTH",
    "HAPPINESS", "CONGESTION", "COLD_RATE", "TECH_COST",
    "FESTIVAL_COST", "FESTIVAL_DURATION", "COMBAT_ATTACK", "COMBAT_DEFENSE_REDUCE",
    "RELIC_UNIT_UNLOCK", "SAILOR_TRAIN_COST", "SAILOR_TRAIN_SPEED",
    "WOODWORKER_TRAIN_COST", "POLLUTION_REDUCE", "TRADE_BUY_PRICE_MOD",
}


def main() -> int:
    h = json.loads(HIERARCHY_PATH.read_text(encoding="utf-8"))
    r = json.loads(RESOURCE_PATH.read_text(encoding="utf-8"))
    b = json.loads(BUILDING_PATH.read_text(encoding="utf-8"))

    res_ids = {x["id"] for x in r["resources"]}
    bld_ids = {x["id"] for x in b["buildings"]}

    errors: list[str] = []
    prefs = h["prefectures"]
    counties = h["counties"]
    terrs = h["territories"]
    rules = h["design_rules"]

    # 1. 层级数量检查
    if len(prefs) != 5:
        errors.append(f"一级府数量应为 5，当前 {len(prefs)}")
    if len(counties) != 26:
        errors.append(f"二级县数量应为 26，当前 {len(counties)}")
    if len(terrs) != 130:
        errors.append(f"三级领地数量应为 130，当前 {len(terrs)}")

    pref_ids = {p["id"] for p in prefs}
    county_ids = {c["id"] for c in counties}
    county_to_pref = {c["id"]: c["prefecture_id"] for c in counties}

    by_county = Counter(t["county_id"] for t in terrs)
    for cid in county_ids:
        if by_county[cid] != 5:
            errors.append(f"二级县 {cid} 下属三级领地数量为 {by_county[cid]}（应为 5）")

    # 2. 名称与外键唯一性检查
    t_names = [t["name"] for t in terrs]
    f_names = [t["default_faction_name"] for t in terrs]
    f_ids = [t["faction_id"] for t in terrs]

    for dup in [k for k, v in Counter(t_names).items() if v > 1]:
        errors.append(f"三级领地名重复: {dup}")
    for dup in [k for k, v in Counter(f_names).items() if v > 1]:
        errors.append(f"初始势力名重复: {dup}")
    for dup in [k for k, v in Counter(f_ids).items() if v > 1]:
        errors.append(f"势力 ID 重复: {dup}")

    for t in terrs:
        if not t["default_faction_name"].endswith("氏"):
            errors.append(f"势力名未遵循 XX氏 模板: {t['default_faction_name']}")
        if t["terrain"] not in VALID_TERRAINS:
            errors.append(f"领地 {t['name']} 地形非法: {t['terrain']}")
        if t["county_id"] not in county_ids:
            errors.append(f"领地 {t['name']} 引用未知 county_id: {t['county_id']}")
        elif county_to_pref[t["county_id"]] != t["prefecture_id"]:
            errors.append(f"领地 {t['name']} prefecture_id 与所属县不一致")
        if t["init_normal_points"] != 0:
            errors.append(f"标准开局领地 {t['name']} init_normal_points={t['init_normal_points']}（普通军事点非出生自带，应为 0）")

    # 3. 特色跨表外键与预算区间校验
    def validate_traits(owner_label: str, traits: list[dict], budget_range: list[int]) -> int:
        total = 0
        for tr in traits:
            scope = tr["target_scope"]
            tids = tr["target_ids"]
            val = float(tr["value"])
            total += int(tr["budget"])
            if scope == "RESOURCE":
                for tid in tids:
                    if tid not in res_ids:
                        errors.append(f"{owner_label} 特色 {tr['name']} 引用了不存在的资源: {tid}")
            elif scope == "BUILDING":
                for tid in tids:
                    if tid not in bld_ids:
                        errors.append(f"{owner_label} 特色 {tr['name']} 引用了不存在的建筑: {tid}")
            elif scope == "TERRAIN":
                for tid in tids:
                    if tid not in VALID_TERRAINS:
                        errors.append(f"{owner_label} 特色 {tr['name']} 引用了不存在的地形: {tid}")
            elif scope == "SYSTEM":
                for tid in tids:
                    if tid not in VALID_SYSTEM_TARGETS:
                        errors.append(f"{owner_label} 特色 {tr['name']} 引用了未知系统指标: {tid}")
            else:
                errors.append(f"{owner_label} 特色 {tr['name']} 未知 target_scope: {scope}")

            if tr["effect_type"] == "COLD_RATE" and abs(val) > rules["max_cold_reduction_pct"] + 1e-9:
                errors.append(f"{owner_label} 特色 {tr['name']} 寒冷减免 {val} 超过上限 {rules['max_cold_reduction_pct']}")
            if tr["effect_type"] == "RESOURCE_OUTPUT_MOD" and set(tids) & {"food", "science"} and val > rules["max_generic_trait_pct"] + 1e-9:
                errors.append(f"{owner_label} 特色 {tr['name']} 核心资源加成 {val} 超过上限 {rules['max_generic_trait_pct']}")

        lo, hi = budget_range
        if not (lo <= total <= hi):
            errors.append(f"{owner_label} 特色总预算 {total} 超出允许区间 [{lo}, {hi}]")
        return total

    print("=== 一级府平衡预算 ===")
    for p in prefs:
        score = validate_traits(p["name"], p["traits"], rules["prefecture_budget_range"])
        c_cnt = sum(1 for c in counties if c["prefecture_id"] == p["id"])
        print(f"  {p['name']} ({p['prototype']}) | {c_cnt}县 {c_cnt*5}领地 | 预算={score}分 | 晋升:{p['promotion_title']}")

    # 4. 二级县预算与零重叠校验
    apex_id = rules.get("apex_county_id")
    apex_range = rules.get("apex_county_budget_range", rules["county_budget_range"])
    county_target_hits: dict[tuple[str, str], list[str]] = defaultdict(list)

    print("\n=== 二级县平衡预算与去重校验（26县） ===")
    normal_scores: list[tuple[str, int]] = []
    apex_score: tuple[str, int] | None = None

    for c in counties:
        if c["prefecture_id"] not in pref_ids:
            errors.append(f"二级县 {c['name']} 引用未知 prefecture_id: {c['prefecture_id']}")
        if not c["name"].endswith("县"):
            errors.append(f"二级县名未以「县」结尾: {c['name']}")

        b_range = apex_range if c["id"] == apex_id else rules["county_budget_range"]
        score = validate_traits(c["name"], c["traits"], b_range)
        if c["id"] == apex_id:
            apex_score = (c["name"], score)
        else:
            normal_scores.append((c["name"], score))

        for tr in c["traits"]:
            for tid in tr["target_ids"]:
                county_target_hits[(tr["effect_type"], tid)].append(f"{c['name']}:{tr['name']}")

    if rules.get("forbid_county_trait_target_overlap"):
        for (et, tid), owners in sorted(county_target_hits.items()):
            if len(owners) > 1:
                errors.append(f"二级县特色重叠 ({et}, {tid}): {' / '.join(owners)}")

    max_normal = max(s for _, s in normal_scores)
    min_normal = min(s for _, s in normal_scores)
    print(f"  常规 25 县预算范围: min={min_normal}分, max={max_normal}分")
    if apex_score:
        print(f"  后期最强县（最高预算）: {apex_score[0]} = {apex_score[1]}分（高于其余25县最高值 +{apex_score[1] - max_normal}分）")
        if apex_score[1] <= max_normal:
            errors.append(f"顶点县 {apex_score[0]} 预算({apex_score[1]})未严格高于其他县最高值({max_normal})")
    print(f"  二级县特色 (effect_type, target_id) 重叠数: {sum(1 for v in county_target_hits.values() if len(v) > 1)}")

    print("\n=== 最终校验结论 ===")
    if errors:
        print(f"发现 {len(errors)} 项问题：")
        for e in errors:
            print(f"  - [ERROR] {e}")
        return 1
    print("全部通过！5 一级府 / 26 二级县（0 重叠，高凉县最高预算）/ 130 三级领地与独立势力 100% 闭环自洽。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
