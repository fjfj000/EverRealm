#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EverRealm 资源与建筑跨模块闭环校验与平衡模拟脚本。

读取两个独立模块的单一事实源：
  - docs/设定/资源/输入/resources.json
  - docs/设定/建筑/输入/buildings.json

执行 5 项强制校验：
  1. 跨模块结构自洽、闭环产耗、正负号与递增倍率上限
  2. 食物链人均净产出单调递增梯度（1 游戏日 = 2 真实秒 → 每人 0.5 食物/s）
  3. 19 条核心上下游单厂配套比防死锁校验
  4. 3 项开关提效配套比校验
  5. 前期 / 中期 / 后期三阶段领地平衡模拟

用法：
  python3 docs/设定/建筑/工具/check_economy_balance.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
RESOURCE_PATH = ROOT / "docs" / "设定" / "资源" / "输入" / "resources.json"
BUILDING_PATH = ROOT / "docs" / "设定" / "建筑" / "输入" / "buildings.json"


def load_specs() -> tuple[dict, dict]:
    r_spec = json.loads(RESOURCE_PATH.read_text(encoding="utf-8"))
    b_spec = json.loads(BUILDING_PATH.read_text(encoding="utf-8"))
    return r_spec, b_spec


def check_integrity(r_spec: dict, b_spec: dict) -> list[str]:
    errors: list[str] = []
    res_by_id = {r["id"]: r for r in r_spec["resources"]}
    bld_by_id = {b["id"]: b for b in b_spec["buildings"]}
    growth_caps = b_spec["growth_tier_caps"]

    # 校验两个模块的时间基准完全一致
    if r_spec["time_benchmark"] != b_spec["time_benchmark"]:
        errors.append("资源模块与建筑模块的 time_benchmark 不一致！")

    produced_by: dict[str, list[str]] = {rid: [] for rid in res_by_id}
    consumed_by: dict[str, list[str]] = {rid: [] for rid in res_by_id}
    built_with: dict[str, list[str]] = {rid: [] for rid in res_by_id}

    for b in b_spec["buildings"]:
        bid = b["id"]
        bname = b["name"]
        tier = b["tier"]
        cap = growth_caps.get(tier)
        if cap is None:
            errors.append(f"建筑 {bname}({bid}) 使用了未知递增档位 {tier}")

        for rk in b.get("first_cost", {}):
            if rk not in res_by_id:
                errors.append(f"建筑 {bname} first_cost 引用了未定义资源: {rk}")
            else:
                built_with[rk].append(bname)

        for pre_bid in b.get("cost_buildings", {}):
            if pre_bid not in bld_by_id:
                errors.append(f"建筑 {bname} cost_buildings 引用了未定义建筑: {pre_bid}")

        for rk, mult in b.get("growth", {}).items():
            if rk not in res_by_id:
                errors.append(f"建筑 {bname} growth 引用了未定义资源: {rk}")
            if cap is not None and mult > cap + 1e-9:
                errors.append(f"建筑 {bname} 的 {rk} 递增系数 {mult} 超过 {tier} 上限 {cap}")
            if mult < 1.0:
                errors.append(f"建筑 {bname} 的 {rk} 递增系数 {mult} 小于 1.0")

        for rk in b.get("sec_in", {}):
            if rk not in res_by_id:
                errors.append(f"建筑 {bname} sec_in 引用了未定义资源: {rk}")
            else:
                consumed_by[rk].append(bname)

        for rk in b.get("sec_out", {}):
            if rk not in res_by_id:
                errors.append(f"建筑 {bname} sec_out 引用了未定义资源: {rk}")
            else:
                produced_by[rk].append(bname)

        sw = b.get("switch_mode")
        if sw:
            for rk in sw.get("sec_in", {}):
                if rk not in res_by_id:
                    errors.append(f"建筑 {bname} switch_mode.sec_in 引用了未定义资源: {rk}")
                else:
                    consumed_by[rk].append(f"{bname}(开关)")
            for rk in sw.get("sec_out", {}):
                if rk not in res_by_id:
                    errors.append(f"建筑 {bname} switch_mode.sec_out 引用了未定义资源: {rk}")

        if b["cat"] == "人口" and b["pop"] >= 0:
            errors.append(f"人口建筑 {bname} pop={b['pop']} 必须为负数")
        if b["cat"] == "能源" and b["power"] >= 0:
            errors.append(f"发电建筑 {bname} power={b['power']} 必须为负数")

    for r in r_spec["resources"]:
        if r["domain"] != "INVENTORY":
            continue
        rid = r["id"]
        if not produced_by[rid]:
            errors.append(f"库存资源 {r['name']}({rid}) 缺少任何建筑产线！")
        if not (consumed_by[rid] or built_with[rid] or r.get("sinks")):
            errors.append(f"库存资源 {r['name']}({rid}) 缺少任何消耗出口！")

    for p in b_spec["stage_presets"]:
        for bid in p["buildings"]:
            if bid not in bld_by_id:
                errors.append(f"阶段预设 {p['name']} 引用了未定义建筑 {bid}")

    return errors


def check_food_ladder(b_spec: dict) -> list[str]:
    errors: list[str] = []
    food_upkeep = b_spec["time_benchmark"]["food_per_person_per_real_sec"]
    bld_by_id = {b["id"]: b for b in b_spec["buildings"]}

    ladder = ["paddy", "pond", "small_boat", "fishery", "modern_boat"]
    print("=== 一、食物链梯度校验（1 游戏日 = 2 真实秒 → 每人耗 0.5 食物/s） ===")
    prev_per_capita = -1.0
    for bid in ladder:
        b = bld_by_id[bid]
        pop = b["pop"]
        base_out = b["sec_out"]["food"]
        net = base_out - pop * food_upkeep
        per_capita = base_out / pop
        extra_str = ""
        if b.get("switch_mode"):
            sw_out = b["switch_mode"]["sec_out"]["food"]
            sw_net = sw_out - pop * food_upkeep
            extra_str = f" | 开[{b['switch_mode']['label']}] -> 产 {sw_out:.2f}/s (净 +{sw_net:.2f}/s)"
            if sw_out <= base_out:
                errors.append(f"食物建筑 {b['name']} 开关提效后产出未增加")
        print(f"  {b['name']:6s} | 占{pop:2d}人 | 基础产 {base_out:5.2f}/s | 净余 +{net:5.2f}/s | 人均 {per_capita:.2f}/s{extra_str}")
        if net <= 0:
            errors.append(f"食物建筑 {b['name']} 净产出 <= 0")
        if per_capita < prev_per_capita - 1e-9:
            errors.append(f"食物建筑 {b['name']} 人均产出 {per_capita:.2f} 低于前一档 {prev_per_capita:.2f}")
        prev_per_capita = per_capita
    return errors


def check_chain_ratios(b_spec: dict) -> list[str]:
    errors: list[str] = []
    bld_by_id = {b["id"]: b for b in b_spec["buildings"]}

    chains = [
        ("住宅区(1座,-100人)←流水线", "residential_zone", "luxury", "assembly_factory", 1.0),
        ("流水线工厂(1座)←陶窑", "assembly_factory", "ceramic", "kiln", 4.0),
        ("流水线工厂(1座)←玉石厂", "assembly_factory", "jade", "jade_shop", 4.0),
        ("流水线工厂(1座)←香料堂", "assembly_factory", "spice", "spice_hall", 4.0),
        ("玻璃熔窑(1座)←陶窑", "glass_kiln", "ceramic", "kiln", 4.0),
        ("医院(1座)←玻璃熔窑", "hospital", "glass", "glass_kiln", 3.0),
        ("医院(1座)←制药厂", "hospital", "antibiotic", "pharma_plant", 3.0),
        ("塑料厂(1座)←油井", "plastic_plant", "oil", "oil_well", 4.0),
        ("橡胶厂(1座)←油井", "rubber_plant", "oil", "oil_well", 4.0),
        ("橡胶厂(1座)←麻园", "rubber_plant", "hemp", "hemp_field", 4.0),
        ("化工厂(1座)←塑料厂", "chemical_plant", "plastic", "plastic_plant", 4.0),
        ("化工厂(1座)←橡胶厂", "chemical_plant", "rubber", "rubber_plant", 4.0),
        ("精密仪器厂(1座)←化工厂", "precision_plant", "chemical", "chemical_plant", 4.0),
        ("合金厂(1座)←大型钢厂", "alloy_plant", "steel", "large_steel_plant", 4.0),
        ("合金厂(1座)←钛渣炼厂", "alloy_plant", "titanium", "ti_slag_plant", 4.0),
        ("核发电站(1座,-25W)←铀浓缩厂", "nuclear_power", "uranium", "uranium_enrichment", 1.0),
        ("导弹装配车间(1座)←铀浓缩厂", "missile_workshop", "uranium", "uranium_enrichment", 2.0),
        ("导弹装配车间(1座)←合金厂", "missile_workshop", "alloy", "alloy_plant", 2.0),
        ("导弹装配车间(1座)←电子元件厂", "missile_workshop", "electronics", "electronics_plant", 2.0),
    ]

    print("\n=== 二、关键上下游单厂配套比校验 ===")
    for label, consumer_id, res_id, producer_id, max_ratio in chains:
        c = bld_by_id[consumer_id]
        p = bld_by_id[producer_id]
        need = c["sec_in"].get(res_id, 0.0)
        supply = p["sec_out"].get(res_id, 0.0)
        ratio = need / supply if supply > 0 else math.inf
        status = "OK" if ratio <= max_ratio else "FAIL"
        print(f"  [{status}] {label:28s}: 需 {need:.4f}/s ÷ 单厂产 {supply:.4f}/s = {ratio:.2f} 座（上限 {max_ratio:.1f}）")
        if ratio > max_ratio:
            errors.append(f"产业链 {label} 配套比 {ratio:.2f} 超过上限 {max_ratio:.1f}")

    print("\n=== 三、开关提效配套比校验 ===")
    for label, bid, res_id, prod_id in [
        ("水稻田(化肥开关)", "paddy", "fertilizer", "fertilizer_plant"),
        ("渔场(化工开关)", "fishery", "chemical", "chemical_plant"),
        ("现代渔船(石油开关)", "modern_boat", "oil", "oil_well"),
    ]:
        b = bld_by_id[bid]
        p = bld_by_id[prod_id]
        need = b["switch_mode"]["sec_in"][res_id]
        supply = p["sec_out"][res_id]
        supported = supply / need
        delta = b["switch_mode"]["sec_out"]["food"] - b["sec_out"]["food"]
        print(f"  1 座 {p['name']} 可供 {supported:.1f} 座开启[{label}]，单座增产 +{delta:.2f} 食物/s")
        if supported < 1.0:
            errors.append(f"开关 {label} 单座消耗过高")

    return errors


def simulate_stages(r_spec: dict, b_spec: dict) -> list[str]:
    errors: list[str] = []
    bld_by_id = {b["id"]: b for b in b_spec["buildings"]}
    res_name = {r["id"]: r["name"] for r in r_spec["resources"]}
    food_upkeep = b_spec["time_benchmark"]["food_per_person_per_real_sec"]

    print("\n=== 四、三阶段领地平衡模拟（1 游戏日 = 2 真实秒） ===")
    for preset in b_spec["stage_presets"]:
        pop_cap = 0
        pop_used = 0
        power_net = 0
        pollution = 0
        net: dict[str, float] = {r["id"]: 0.0 for r in r_spec["resources"] if r["domain"] == "INVENTORY"}
        switches = set(preset.get("switches", []))

        for bid, count in preset["buildings"].items():
            b = bld_by_id[bid]
            if b["pop"] < 0:
                pop_cap += (-b["pop"]) * count
            else:
                pop_used += b["pop"] * count
            power_net += b["power"] * count
            pollution += b["pollution"] * count

            if bid in switches and b.get("switch_mode"):
                sec_in = b["switch_mode"]["sec_in"]
                sec_out = b["switch_mode"]["sec_out"]
            else:
                sec_in = b["sec_in"]
                sec_out = b["sec_out"]

            for rk, v in sec_out.items():
                if rk in net:
                    net[rk] += v * count
            for rk, v in sec_in.items():
                if rk in net:
                    net[rk] -= v * count

        net["food"] -= pop_cap * food_upkeep
        idle = pop_cap - pop_used
        power_surplus = -power_net

        print(f"\n  【{preset['name']}】")
        print(f"    人口: 占用 {pop_used} / 上限 {pop_cap} (闲置 {idle}) | 净电力余量: {power_surplus:+d}W | 污染排放: {pollution}/s")
        neg_items = [f"{res_name[rk]}({v:+.3f})" for rk, v in net.items() if v < -1e-6]
        if idle < 0:
            errors.append(f"{preset['name']} 人口超载（缺 {-idle} 人）")
        if power_surplus < 0:
            errors.append(f"{preset['name']} 电力不足（缺 {-power_surplus}W）")
        if neg_items:
            errors.append(f"{preset['name']} 存在负产耗失衡资源: {', '.join(neg_items)}")
    return errors


def check_military_point_curve(r_spec: dict, b_spec: dict) -> list[str]:
    """校验军事点第 8 座在万级人口后期领地的建造时长（目标约 20 真实小时）及升级驻兵上限单调性。"""
    errors: list[str] = []
    bld_by_id = {b["id"]: b for b in b_spec["buildings"]}
    mp = bld_by_id["military_point"]

    # 计算后期万级人口领地（stage_presets 末项）黄金/水泥/钢净产出速率
    late = b_spec["stage_presets"][-1]
    switches = set(late.get("switches", []))
    net: dict[str, float] = {r["id"]: 0.0 for r in r_spec["resources"] if r["domain"] == "INVENTORY"}
    for bid, cnt in late["buildings"].items():
        b = bld_by_id[bid]
        if bid in switches and b.get("switch_mode"):
            sec_in, sec_out = b["switch_mode"]["sec_in"], b["switch_mode"]["sec_out"]
        else:
            sec_in, sec_out = b["sec_in"], b["sec_out"]
        for rk, v in sec_out.items():
            if rk in net:
                net[rk] += v * cnt
        for rk, v in sec_in.items():
            if rk in net:
                net[rk] -= v * cnt

    print("\n=== 五、军事点建造成本递增（第8座≈20h校准）与升级驻兵上限校验 ===")
    cost8 = {
        rk: mp["first_cost"][rk] * (mp["growth"][rk] ** 7)
        for rk in mp["first_cost"]
    }
    hours_core = {
        rk: (cost8[rk] / net[rk] / 3600.0)
        for rk in ("gold", "cement", "steel")
    }
    bottleneck_h = max(hours_core.values())
    print(
        f"  第 8 座军事点成本: 黄金 {cost8['gold']:,.0f} ({hours_core['gold']:.2f}h) | "
        f"水泥 {cost8['cement']:,.0f} ({hours_core['cement']:.2f}h) | "
        f"钢 {cost8['steel']:,.0f} ({hours_core['steel']:.2f}h) | 石头 {cost8['stone']:,.0f}"
    )
    print(f"  万级人口后期领地瓶颈耗时: {bottleneck_h:.2f} 真实小时（目标 18~22h）")
    if not (18.0 <= bottleneck_h <= 22.0):
        errors.append(f"第 8 座军事点后期瓶颈时长 {bottleneck_h:.2f}h 偏离 20h 目标区间 [18, 22]")

    upgrades = b_spec.get("military_point_upgrades", [])
    if len(upgrades) < 5:
        errors.append(f"military_point_upgrades 升级档位不足: {len(upgrades)}")
    prev_cap = 0
    for idx, u in enumerate(upgrades, start=1):
        if u["level"] != idx:
            errors.append(f"军事点升级表等级序号不连续: 期望 {idx}，实际 {u['level']}")
        if u["garrison_capacity"] <= prev_cap:
            errors.append(f"军事点 Lv.{u['level']} 驻兵上限 {u['garrison_capacity']} 未严格递增")
        prev_cap = u["garrison_capacity"]
    if upgrades:
        print(f"  军事点升级阶梯: Lv.1 ({upgrades[0]['garrison_capacity']}人) -> Lv.{upgrades[-1]['level']} ({upgrades[-1]['garrison_capacity']:,d}人) 严格单调递增 OK")
    return errors


def main() -> int:
    r_spec, b_spec = load_specs()
    all_errors: list[str] = []
    all_errors.extend(check_integrity(r_spec, b_spec))
    all_errors.extend(check_food_ladder(b_spec))
    all_errors.extend(check_chain_ratios(b_spec))
    all_errors.extend(simulate_stages(r_spec, b_spec))
    all_errors.extend(check_military_point_curve(r_spec, b_spec))

    print("\n=== 最终校验结论 ===")
    if all_errors:
        print(f"发现 {len(all_errors)} 项问题：")
        for err in all_errors:
            print(f"  - [ERROR] {err}")
        return 1
    print(
        f"全部通过！共校验资源 {len(r_spec['resources'])} 项、建筑 {len(b_spec['buildings'])} 座、"
        f"三阶段模拟均 100% 闭环自洽。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
