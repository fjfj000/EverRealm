#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
领地状态模块（9项单领地状态）跨表外键校验与全生命周期数值模拟自检脚本。

读取单一事实源：
  - docs/设定/领地/输入/territory_status.json
  - docs/设定/资源/输入/resources.json
  - docs/设定/建筑/输入/buildings.json

执行 5 项强制校验与模拟输出：
  1. 时间基准（1游戏日=2真实秒 / TickRate=43200）与跨表外键零断链
  2. 单领地疾病生成曲线模拟（50 ~ 1亿人口）：验证 200~300 人 ≈ 1 诊所、
     2,000 人 ≈ 每 200 人 4~5 诊所、>2,000 人平滑对数单调递增且永不死锁
  3. 单领地寒冬衣物模拟（织户/织布坊/织造局年产能 vs 四季总产寒）
  4. 单领地污染动态稳态、半衰期与连续指数衰减「分段一致（T02）」校验
  5. 单领地拥堵度（纯 pop/5 原公式）与繁荣度贸易净倍率模拟

用法：
  python3 docs/设定/领地/工具/check_territory_status_sim.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
STATUS_PATH = Path(__file__).resolve().parent.parent / "输入" / "territory_status.json"
RESOURCE_PATH = ROOT / "docs" / "设定" / "资源" / "输入" / "resources.json"
BUILDING_PATH = ROOT / "docs" / "设定" / "建筑" / "输入" / "buildings.json"


def param_map(spec: dict) -> dict[str, float]:
    return {p["id"]: float(p["value"]) for p in spec["status_params"]}


def calc_tier1_demand(pop: float, p: dict[str, float]) -> float:
    """单领地一级诊所等效需求：<=2,000 幂函数，>2,000 平滑转温和对数防超大城死锁。"""
    if pop <= 0:
        return 0.0
    base_pop = p["disease_base_pop_per_tier1"]
    start_pop = p["disease_growth_start_pop"]
    exp = p["disease_mid_power_exp"]
    pivot = p["disease_log_pivot_pop"]
    tail_k = p["disease_tail_log_coeff"]

    if pop <= pivot:
        mult = max(1.0, (pop / start_pop) ** exp)
    else:
        m_pivot = max(1.0, (pivot / start_pop) ** exp)
        mult = m_pivot + tail_k * math.log(pop / pivot)
    return (pop / base_pop) * mult


def calc_prosperity(pop: float, p: dict[str, float]) -> tuple[int, float]:
    if pop <= 0:
        return 0, 0.0
    max_pop = p["prosperity_max_pop"]
    max_lv = int(p["prosperity_max_level"])
    scale = p["prosperity_pop_scale"]
    if pop > max_pop:
        return max_lv, 1.0
    raw = (max_lv - 1) * math.log1p(pop / scale) / math.log1p(max_pop / scale)
    lv = max(1, min(max_lv - 1, math.ceil(raw)))
    return lv, lv / max_lv


def calc_congestion(pop: float, flat_red: float, pct_red: float, p: dict[str, float]) -> tuple[float, float]:
    """严格单领地拥堵度（纯 pop/5 原公式，仅作用于本领地，不存在跨领地摊薄）。"""
    val = max(0.0, (pop / p["congestion_pop_divisor"] - flat_red) * max(0.0, 1.0 - pct_red))
    z0 = p["congestion_zero_threshold"]
    z1 = p["congestion_full_threshold"]
    if val <= z0:
        return val, 0.0
    if val >= z1:
        return val, 1.0
    lv = math.ceil(100.0 * math.log(val / z0) / math.log(z1 / z0))
    return val, min(1.0, max(0.0, lv / 100.0))


def step_pollution_exact(stock: float, emission_per_sec: float, removal_per_sec: float, dt_real_sec: float, p: dict[str, float]) -> float:
    """单领地污染连续指数衰减解析解，保证一次推进与任意分段推进结果完全一致（T02）。"""
    k = p["pollution_natural_decay_per_real_sec"]
    cap = p["pollution_stock_cap"]
    net_in = emission_per_sec - removal_per_sec
    if k <= 0:
        return min(cap, max(0.0, stock + net_in * dt_real_sec))
    eq = net_in / k
    nxt = eq + (stock - eq) * math.exp(-k * dt_real_sec)
    return min(cap, max(0.0, nxt))


def calc_pollution_degree(stock: float, p: dict[str, float]) -> float:
    cap = p["pollution_stock_cap"]
    scale = p["pollution_scale"]
    s = min(cap, max(0.0, stock))
    return math.log1p(s / scale) / math.log1p(cap / scale)


def main() -> int:
    s_spec = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
    r_spec = json.loads(RESOURCE_PATH.read_text(encoding="utf-8"))
    b_spec = json.loads(BUILDING_PATH.read_text(encoding="utf-8"))

    res_by_id = {x["id"]: x for x in r_spec["resources"]}
    bld_by_id = {x["id"]: x for x in b_spec["buildings"]}
    p = param_map(s_spec)
    errors: list[str] = []

    # 1. 时间基准与外键校验
    tb = s_spec["time_benchmark"]
    if abs(tb["real_seconds_per_game_day"] - 2.0) > 1e-9 or tb["world_seconds_per_real_second"] != 43200:
        errors.append("领地状态时间基准未对齐 1游戏日=2真实秒 / TickRate=43200")
    if abs(tb["season_game_days"] * tb["real_seconds_per_game_day"] - tb["season_real_seconds"]) > 1e-9:
        errors.append("季节游戏日数与真实秒换算冲突")
    if r_spec["time_benchmark"]["real_seconds_per_game_day"] != tb["real_seconds_per_game_day"]:
        errors.append("与资源模块时间基准不一致")

    for m in s_spec["medical_building_rates"]:
        if m["building_id"] not in bld_by_id:
            errors.append(f"医疗建筑外键缺失: {m['building_id']}")
        if abs(m["treat_per_real_sec"] * tb["real_seconds_per_game_day"] - m["treat_per_game_day"]) > 1e-9:
            errors.append(f"医疗建筑 {m['building_id']} 真实秒与游戏日速率换算不一致")

    for c in s_spec["cold_clothing_offsets"]:
        if c["resource_id"] not in res_by_id:
            errors.append(f"冬衣资源外键缺失: {c['resource_id']}")

    if abs(p["health_cold_weight"] + p["health_pollution_weight"] + p["health_illness_weight"] - 1.0) > 1e-9:
        errors.append("健康度三项权重之和必须等于 1.0")
    if abs(p["work_eff_happiness_weight"] + p["work_eff_health_weight"] - 1.0) > 1e-9:
        errors.append("基础工作效率两项权重之和必须等于 1.0")

    sw_keys = {(x["season"], x["weather"]) for x in s_spec["season_weather_matrix"]}
    expected_sw = {(s, w) for s in ("SPRING", "SUMMER", "AUTUMN", "WINTER") for w in ("COLD", "NORMAL", "WARM")}
    if sw_keys != expected_sw:
        errors.append(f"季节×天气组合不完整: 缺 {expected_sw - sw_keys}")

    # 2. 单领地医疗与疾病生成模拟
    print("=== 一、单领地医疗与疾病生成模拟（严格本领地闭环，杜绝跨领地建医院套利） ===")
    pops = [50, 100, 200, 250, 300, 500, 1000, 2000, 5000, 10000, 100000, 1000000, 100000000]
    prev_per200 = -1.0
    for pop in pops:
        req_lv1 = calc_tier1_demand(pop, p)
        rate_sec = req_lv1 * 0.1
        per200 = req_lv1 / (pop / 200.0)
        med_centers = req_lv1 / 150.0
        chain_workers_pct = (med_centers * 140.0) / pop * 100.0
        print(
            f"  本领地人口 {pop:>11,d} | 生病率 {rate_sec:>10.2f}/s | 诊所等效 {req_lv1:>12.2f} "
            f"| 每200人 {per200:>5.2f} | 医学中心 {med_centers:>8.2f}座 (全链占人口 {chain_workers_pct:>5.2f}%)"
        )
        if per200 < prev_per200 - 1e-9:
            errors.append(f"人口 {pop} 单位人口医疗需求非单调下降")
        prev_per200 = per200

    r250 = calc_tier1_demand(250, p)
    r2000_per200 = calc_tier1_demand(2000, p) / (2000 / 200)
    r100m_chain_pct = (calc_tier1_demand(100_000_000, p) / 150.0 * 140.0) / 100_000_000 * 100.0
    if not (0.7 <= r250 <= 1.3):
        errors.append(f"250人诊所等效={r250:.2f} 偏离 1.0")
    if not (4.0 <= r2000_per200 <= 5.0):
        errors.append(f"2000人每200人诊所等效={r2000_per200:.2f} 不在 [4, 5]")
    if r100m_chain_pct >= 20.0:
        errors.append(f"1亿超大城全链医护占比={r100m_chain_pct:.1f}% 过高")
    if abs(calc_tier1_demand(2000.001, p) - calc_tier1_demand(1999.999, p)) > 0.01:
        errors.append("疾病曲线在拐点 2000 处不连续")

    # 3. 寒冬衣物平衡模拟
    print("\n=== 二、单领地四季产寒 vs 织造建筑年产能模拟（成批冬衣：麻衣-200 / 棉衣-400） ===")
    year_real_s = tb["year_real_seconds"]
    annual_cold_per_person = 100 * 0.53 + 300 * 0.20 * 0.25
    hemp_val = next(c["cold_offset_per_unit"] for c in s_spec["cold_clothing_offsets"] if c["resource_id"] == "hemp_cloth")
    cotton_val = next(c["cold_offset_per_unit"] for c in s_spec["cold_clothing_offsets"] if c["resource_id"] == "cotton_cloth")
    for bid in ("weaver_home", "weaving_mill", "textile_bureau"):
        b = bld_by_id[bid]
        h_out = b["sec_out"].get("hemp_cloth", 0.0) * year_real_s
        c_out = b["sec_out"].get("cotton_cloth", 0.0) * year_real_s
        total_offset = h_out * hemp_val + c_out * cotton_val
        people_covered = total_offset / annual_cold_per_person
        labor_pct = b["pop"] / people_covered * 100.0
        print(
            f"  1座 {b['name']:4s} (占{b['pop']:2d}人) | 年产麻衣 {h_out:5.1f} + 棉衣 {c_out:5.1f} "
            f"| 年御寒 {total_offset:8.0f} | 可护 {people_covered:6.0f} 人过冬 (织造人力占比 {labor_pct:4.1f}%)"
        )
        if labor_pct > 15.0:
            errors.append(f"{b['name']} 御寒人力占比 {labor_pct:.1f}% 过高")

    # 4. 单领地污染稳态与分段一致校验
    print("\n=== 三、单领地污染动态稳态与分段一致校验（重工领地与宜居领地自然分层） ===")
    k = p["pollution_natural_decay_per_real_sec"]
    half_life_days = (math.log(2) / k) / tb["real_seconds_per_game_day"]
    print(f"  自然衰减率 k={k}/真实秒 | 半衰期={half_life_days:.1f} 游戏日 ({half_life_days/400:.2f} 游戏年)")
    for label, emis in [
        ("前期领地 (70/s)", 70.0),
        ("中期领地 (952/s)", 952.0),
        ("后期重工领地 (4,758/s)", 4758.0),
        ("极端军工特化城 (20,000/s)", 20000.0),
    ]:
        s_eq = emis / k
        deg = calc_pollution_degree(s_eq, p)
        print(f"  {label:26s} | 稳态存量 {s_eq:>12,.0f} | 稳态污染度 {deg*100:5.1f}%")

    s_once = step_pollution_exact(123456.0, 952.0, 0.0, 1000.0, p)
    s_seg = 123456.0
    for _ in range(100):
        s_seg = step_pollution_exact(s_seg, 952.0, 0.0, 10.0, p)
    if abs(s_once - s_seg) > 1e-6:
        errors.append(f"污染指数衰减分段不一致: once={s_once}, seg={s_seg}")
    print(f"  分段一致校验 (1×1000s vs 100×10s): 差值 = {abs(s_once - s_seg):.2e}  OK")

    # 5. 单领地繁荣度与拥堵度模拟（纯 pop/5）
    print("\n=== 四、单领地繁荣度与拥堵度模拟（纯 pop/5，激励多领地分散布局） ===")
    for pop in [200, 500, 1060, 3550, 11390, 50000, 100000, 1000000]:
        lv, norm = calc_prosperity(pop, p)
        _, c_deg = calc_congestion(pop, 0.0, 0.0, p)
        trade_net = (1.0 + p["prosperity_trade_max_bonus"] * norm) * (1.0 - p["congestion_max_trade_penalty"] * c_deg)
        print(
            f"  单领地人口 {pop:>9,d} | 繁荣 Lv.{lv:3d} (+{norm*50:4.1f}%) "
            f"| 拥堵 {c_deg*100:4.1f}% (-{c_deg*50:4.1f}%) | 本领地净贸易倍率 ×{trade_net:.3f}"
        )

    if calc_congestion(500, 0.0, 0.0, p)[1] != 0.0:
        errors.append("单领地 500 人拥堵度应严格为 0")

    print("\n=== 最终校验结论 ===")
    if errors:
        print(f"发现 {len(errors)} 项问题：")
        for e in errors:
            print(f"  - [ERROR] {e}")
        return 1
    print("全部通过！领地状态 9 项指标（外键、防死锁医疗、成批冬衣、污染稳态与T02分段一致、单领地拥堵）100% 闭环自洽。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
