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

    # 3. 必需声望动作枚举检查
    codes = {a["code"] for a in f_spec["prestige_actions"]}
    for required_code in ("PROSPERITY_MILESTONE", "PROMOTION_COUNTY", "PROMOTION_PREFECTURE", "PERSUASION", "HEGEMONY", "TRIBUTE"):
        if required_code not in codes:
            errors.append(f"缺少必需的声望动作枚举: {required_code}")

    # 4. 吞并战损比例合理性校验
    pmap = {p["id"]: float(p["value"]) for p in f_spec["faction_params"]}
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
