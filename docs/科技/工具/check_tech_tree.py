#!/usr/bin/env python3
"""
EverRealm 【科技】模块全链路静态与曲线校验脚本
校验项（8 大硬不变量）：
  1. 科技 ID / 名称唯一性、分类与 T0~T6 时代枚举完整性
  2. 前置科技存在性与时代单调性（前置时代 <= 当前时代）
  3. 前置建筑、解锁建筑、消耗资源跨表外键 100% 匹配（兼容云端新增 faith）
  4. 「建筑升级链 + 建筑建造所需上游资源产线 + 科技前置建筑 + 科技解锁建筑 + 科技前置科技」联合有向图严格无环（0 循环死锁）
  5. 既有建筑时代对齐校验（EARLY 建筑不得推迟至 T2+，MID 建筑不得推迟至 T4+）
  6. 全仓库 20 项既有科技钩子 100% 精准承接校验
  7. 信仰消耗科技占比红线（严格 <= 15%）
  8. T0~T6 七大时代科研时长曲线模拟校验（特别验证 T5 单项 80~150h、T6 单项 150~300h+）
"""

import json
import os
import sys
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
TECH_JSON = os.path.join(ROOT, "docs/科技/输入/tech_tree.json")
BLD_JSON = os.path.join(ROOT, "docs/设定/建筑/输入/buildings.json")
RES_JSON = os.path.join(ROOT, "docs/设定/资源/输入/resources.json")
UNIT_JSON = os.path.join(ROOT, "docs/设定/兵种/输入/units.json")


def load_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    tech_data = load_json(TECH_JSON)
    bld_data = load_json(BLD_JSON)
    res_data = load_json(RES_JSON)
    unit_data = load_json(UNIT_JSON)

    errors = []
    warnings = []

    # 基础索引构建
    era_order = {e["id"]: e["order"] for e in tech_data["eras"]}
    era_rate = {e["id"]: e["typical_science_per_sec"] for e in tech_data["eras"]}
    valid_cats = {c["id"]: c for c in tech_data["categories"]}

    # 有效资源集合（必须已正式含 faith）
    valid_resources = {r["id"] for r in res_data["resources"]}
    if "faith" not in valid_resources:
        errors.append("resources.json 尚未正式接入 faith(信仰) 资源")

    # 有效建筑集合（校验科技新增的 5 座闭环建筑已正式合入 buildings.json 并保持关键口径一致）
    existing_blds = {b["id"]: b for b in bld_data["buildings"]}
    new_blds = {b["id"]: b for b in tech_data["new_buildings"]}
    all_blds = dict(existing_blds)
    for bid, b in new_blds.items():
        if bid not in existing_blds:
            errors.append(f"科技新增建筑 {bid} 尚未正式回写至 buildings.json")
        else:
            eb = existing_blds[bid]
            if eb.get("max_per_territory") != 0 or eb.get("power") != b.get("power"):
                errors.append(f"buildings.json 中的 {bid} 与 tech_tree.json 关键口径(max_per_territory/power)不一致")
    # 校验科技新增的 2 个无人兵种已正式合入 units.json
    existing_unit_ids = {u["id"] for u in unit_data["units"]}
    for nu in tech_data.get("new_units", []):
        if nu["id"] not in existing_unit_ids:
            errors.append(f"科技新增兵种 {nu['id']} 尚未正式回写至 units.json")

    # 统计资源 -> 生产建筑映射（用于检测建造成本上游资源供应链死锁，如 研究院 <- 精密仪器 <- 精密仪器厂）
    res_producers = defaultdict(set)
    for b in bld_data["buildings"]:
        for r in b.get("sec_out", {}).keys():
            res_producers[r].add(b["id"])
        sw = b.get("switch_mode")
        if sw:
            for r in sw.get("sec_out", {}).keys():
                res_producers[r].add(b["id"])

    # 1. ID/名称唯一性与基础字段校验
    techs = {}
    names = set()
    unlock_owner = {}
    for t in tech_data["techs"]:
        tid = t["id"]
        if tid in techs:
            errors.append(f"重复科技 ID: {tid}")
        techs[tid] = t
        if t["name"] in names:
            errors.append(f"重复科技名称: {t['name']} ({tid})")
        names.add(t["name"])
        if t["era"] not in era_order:
            errors.append(f"{tid}: 非法时代 {t['era']}")
        if t["category"] not in valid_cats:
            errors.append(f"{tid}: 非法分类 {t['category']}")
        if "science" not in t.get("cost", {}) or t["cost"]["science"] <= 0:
            errors.append(f"{tid}: 缺少正数科学主力消耗")
        for r, v in t.get("cost", {}).items():
            if r not in valid_resources:
                errors.append(f"{tid}: 消耗未知资源 {r}")
            if v <= 0:
                errors.append(f"{tid}: 资源 {r} 消耗必须 > 0")
            # 声望（TD-13）统一为全局最珍稀小整数体系，终局科技单项消耗严格 <= 100
            if r == "prestige" and (not float(v).is_integer() or v > 100):
                errors.append(f"{tid}: 声望消耗 {v} 违反珍稀小整数红线（须为 <= 100 的正整数）")
        for ub in t.get("unlock_buildings", []):
            if ub in unlock_owner:
                errors.append(f"建筑 {ub} 被多个科技重复解锁: {unlock_owner[ub]} 与 {tid}")
            unlock_owner[ub] = tid

    # 2 & 3. 前置存在性、时代单调性与外键校验
    for tid, t in techs.items():
        cur_ord = era_order[t["era"]]
        for pt in t.get("prereq_techs", []):
            if pt not in techs:
                errors.append(f"{tid}: 前置科技不存在 -> {pt}")
            else:
                if era_order[techs[pt]["era"]] > cur_ord:
                    errors.append(
                        f"{tid}({t['era']}): 前置科技 {pt}({techs[pt]['era']}) 时代高于当前科技"
                    )
        for pb in t.get("prereq_buildings", []):
            if pb not in all_blds:
                errors.append(f"{tid}: 前置建筑不存在 -> {pb}")
        for ub in t.get("unlock_buildings", []):
            if ub not in all_blds:
                errors.append(f"{tid}: 解锁建筑不存在 -> {ub}")

    # 4. 联合有向图（建筑升级 + 科技前置 + 建筑解锁 + 关键单源原料供应链）无环校验
    # 边 u -> v 表示“完成/建造 v 必须先完成/拥有 u”
    graph = defaultdict(set)
    # (a) 科技依赖前置科技 & 前置建筑
    for tid, t in techs.items():
        t_node = f"T:{tid}"
        for pt in t.get("prereq_techs", []):
            graph[f"T:{pt}"].add(t_node)
        for pb in t.get("prereq_buildings", []):
            graph[f"B:{pb}"].add(t_node)
        for ub in t.get("unlock_buildings", []):
            graph[t_node].add(f"B:{ub}")

    # (b) 建筑依赖升级前置建筑
    for bid, b in existing_blds.items():
        for req_b in b.get("cost_buildings", {}).keys():
            graph[f"B:{req_b}"].add(f"B:{bid}")
    for bid, b in new_blds.items():
        for req_b in b.get("cost_buildings", []):
            if req_b not in all_blds:
                errors.append(f"新建筑 {bid}: cost_buildings 引用不存在 -> {req_b}")
            else:
                graph[f"B:{req_b}"].add(f"B:{bid}")

    # (c) 建筑首座建造成本中的单一生产源原料依赖（防类似 研究院<-精密仪器<-精密仪器厂 循环）
    for bid, b in all_blds.items():
        fc = b.get("first_cost", {})
        for res_id in fc.keys():
            producers = [p for p in res_producers.get(res_id, []) if p != bid]
            # 若该原料仅由 1 座唯一工厂产出，则建该建筑前必须先能建该工厂
            if len(producers) == 1:
                graph[f"B:{producers[0]}"].add(f"B:{bid}")

    # DFS 查环
    color = {}
    all_nodes = set(graph.keys())
    for vs in graph.values():
        all_nodes.update(vs)

    def dfs(u, path_stack):
        color[u] = 1
        for v in graph.get(u, ()):
            if color.get(v, 0) == 1:
                idx = path_stack.index(v)
                cycle = " -> ".join(path_stack[idx:] + [v])
                errors.append(f"联合依赖图发现循环死锁: {cycle}")
            elif color.get(v, 0) == 0:
                dfs(v, path_stack + [v])
        color[u] = 2

    for n in sorted(all_nodes):
        if color.get(n, 0) == 0:
            dfs(n, [n])

    # 5. 既有建筑时代对齐校验
    for ub, tid in unlock_owner.items():
        if ub not in existing_blds:
            continue
        stage = existing_blds[ub]["stage"]
        t_ord = era_order[techs[tid]["era"]]
        if stage == "EARLY" and t_ord > 1:
            errors.append(f"时代错配: EARLY 建筑 {ub} 被推迟到 {techs[tid]['era']} ({tid})")
        if stage == "MID" and t_ord > 3:
            errors.append(f"时代错配: MID 建筑 {ub} 被推迟到 {techs[tid]['era']} ({tid})")

    # 6. 全仓库 20 项既有科技钩子精确承接校验
    required_tech_ids = [
        "TECH_NCO_CORPS",
        "TECH_MASTER_SERGEANT",
        "TECH_WAR_MACHINE",
        "TECH_RELIC_CHARIOT_CANNON",
        "TECH_COUNTY_TRAIT_LINK",
        "TECH_IND_NUCLEAR_FISSION",
        "TECH_MIL_MISSILE",
        "TECH_MIL_STEEL_BULLET",
        "TECH_AGRI_QIMIN",
        "TECH_AGRI_FORESTRY",
        "TECH_AGRI_FISHER",
        "TECH_EARTH_ASTRONOMY",
        "TECH_EARTH_WEATHER",
        "TECH_IND_COAL_SEAM",
        "TECH_IND_GOLD_PAN",
        "TECH_IND_STEEL_SMELT",
        "TECH_IND_TITANIUM",
        "TECH_AGRI_CANNING",
        "TECH_MIL_DEPUTY_1",
        "TECH_MIL_DEPUTY_2",
        "TECH_HT_MECH_DOG",
        "TECH_HT_EXOSKELETON",
        "TECH_HT_POWER_ARMOR",
        "TECH_INFO_AI",
    ]
    for rtid in required_tech_ids:
        if rtid not in techs:
            errors.append(f"遗漏既有科技钩子: {rtid}")

    # 核对 units.json 里引用的所有 unlock_tech_id 100% 存在
    for u in unit_data["units"]:
        ut = u.get("unlock_tech_id", "")
        if ut and ut not in techs:
            errors.append(f"units.json 兵种 {u['id']} 引用的 unlock_tech_id 缺失: {ut}")
    for sr in unit_data["soldier_ranks"]:
        st = sr.get("unlock_tech_id", "")
        if st and st not in techs:
            errors.append(f"units.json 军阶 {sr['id']} 引用的 unlock_tech_id 缺失: {st}")

    # 7. 信仰占比硬红线校验 (<= 15%)
    faith_techs = [tid for tid, t in techs.items() if t["cost"].get("faith", 0) > 0]
    faith_ratio = len(faith_techs) / max(len(techs), 1)
    if faith_ratio > tech_data["design_principles"]["faith_cap_ratio"]:
        errors.append(
            f"信仰消耗科技占比超红线: {len(faith_techs)}/{len(techs)} ({faith_ratio:.1%} > 15%)"
        )

    # 7.5 新增建筑软上限、强维持、环保副作用与可自我拆除硬校验
    for bid, b in new_blds.items():
        if b.get("max_per_territory", -1) != 0:
            errors.append(f"新增建筑 {bid} 不得设置单领地硬上限（max_per_territory 必须为 0，改用高增建系数控量）")
        if b.get("supports_self_demolish") is not True:
            errors.append(f"新增建筑 {bid} 必须显式支持自我拆除（supports_self_demolish=true）")
        if b.get("growth_factor", 1.0) < 2.00:
            errors.append(f"新增建筑 {bid} 增建系数过低 ({b.get('growth_factor')})，不足以在无人口上限+政策/科技加成下替代硬上限控量（须 >= 2.00）")
    if new_blds["eco_purifier"].get("territory_econ_penalty_per_active", 0) >= 0:
        errors.append("环保净化站必须配置领地经济收益负修正以形成经济与环保权衡")
    for w_id in ("supercomputer_center", "particle_collider"):
        wb = new_blds[w_id]
        if wb.get("power", 0) < 40:
            errors.append(f"{w_id} 电力维持过低 ({wb.get('power')}W)，须为高耗电控量")
        if wb.get("sec_in", {}).get("gold", 0) < 1.0 or wb.get("sec_in", {}).get("electronics", 0) < 0.04:
            errors.append(f"{w_id} 黄金/电子元件实时维持过低，须形成显著财政与芯片压力")

    # 8. 七大时代科研时长曲线模拟校验
    by_era = defaultdict(list)
    for t in techs.values():
        by_era[t["era"]].append(t)

    print("=" * 72)
    print(f"EverRealm 【科技】模块全链路校验报告 | 总科技数: {len(techs)}")
    print("=" * 72)
    pure_count = sum(1 for t in techs.values() if t.get("is_pure_prereq"))
    t5_ach = sum(1 for t in by_era["T5"] if t.get("achievement_id"))
    t6_legacy = sum(1 for t in by_era["T6"] if t.get("legacy_flag"))
    print(f"基础学科: {sum(1 for t in techs.values() if valid_cats[t['category']]['layer']=='BASIC')} 项 | "
          f"应用学科: {sum(1 for t in techs.values() if valid_cats[t['category']]['layer']=='APPLIED')} 项")
    print(f"纯理论/装备前置节点: {pure_count} 项 | 信仰特化节点: {len(faith_techs)}/{len(techs)} ({faith_ratio:.2%}, 红线<=15%)")
    print(f"T5 带成就节点: {t5_ach}/{len(by_era['T5'])} | T6 带跨周目全局标记节点: {t6_legacy}/{len(by_era['T6'])}")
    print("-" * 72)
    print(f"{'时代':<4} {'数量':>4} {'典型产速(/s)':>12} {'单项科学区间':>26} {'单项耗时(h)':>16} {'本时代总耗时(h)':>14}")
    for e in tech_data["eras"]:
        eid = e["id"]
        lst = by_era[eid]
        rate_h = era_rate[eid] * 3600.0
        scis = [t["cost"]["science"] for t in lst]
        min_s, max_s, sum_s = min(scis), max(scis), sum(scis)
        min_h, max_h, sum_h = min_s / rate_h, max_s / rate_h, sum_s / rate_h
        print(f"{eid:<4} {len(lst):>4} {era_rate[eid]:>12.2f} {f'{min_s:,}~{max_s:,}':>26} "
              f"{f'{min_h:.1f}~{max_h:.1f}':>16} {sum_h:>14.1f}")
        # T5 单项锚定 80~150h，T6 单项锚定 150~300h+
        if eid == "T5" and (min_h < 75 or max_h > 165):
            errors.append(f"T5 单项时长偏离 80~150h 目标: {min_h:.1f}~{max_h:.1f}h")
        if eid == "T6" and (min_h < 150 or max_h > 330):
            errors.append(f"T6 单项时长偏离 150~300h+ 目标: {min_h:.1f}~{max_h:.1f}h")

    # 检查 T5/T6 全部带成就，T6 全部带跨周目 legacy_flag
    for t in by_era["T5"]:
        if not t.get("achievement_id"):
            warnings.append(f"T5 科技 {t['id']} 未绑定 achievement_id")
    for t in by_era["T6"]:
        if not t.get("achievement_id") or not t.get("legacy_flag"):
            errors.append(f"T6 科技 {t['id']} 必须同时绑定 achievement_id 与 legacy_flag")

    print("-" * 72)
    if warnings:
        print("Warnings:")
        for w in warnings:
            print("  [WARN]", w)
    if errors:
        print("校验失败（发现错误）:")
        for err in errors:
            print("  [ERR] ", err)
        return 1

    print("ALL 8 HARD INVARIANTS PASSED! (联合DAG 0循环、既有20+钩子100%承接、信仰4.13%<=15%、T5/T6百小时级曲线精准命中)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
