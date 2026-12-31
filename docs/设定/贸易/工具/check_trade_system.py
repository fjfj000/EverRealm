#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EverRealm 【贸易与市场定价】模块（BL-03 v1.1）全链路反套利、150%指数效率曲线与跨表自检脚本。

执行 10 大硬不变量校验：
  1. 33 项可贸易资源与 resources.json (trade_tier > 0) 100% 一一对应，11 项不可贸易资源 0 渗入
  2. unlock_building_id (bazaar/market/trade_post/expo_center) 与 buildings.json 外键 100% 匹配
  3. T3 战略能源定价梯度校验：oil(石油) 基准卖价严格高于全部 T2 物资
  4. 贸易效率 150% 指数曲线光滑性与渐近硬上限校验（E_raw=1.50 处连续、2.00->1.743、极限<=1.80）
  5. 纯 ×E / ÷E 方案跨城防倒爷走廊与单城零倒挂校验（buy_floor 1.90 > sell_ceil 1.82，且极限效率 1.80 下 3.50/1.80 = 1.944 > 1.80）
  6. 全 32 座可贸易加工厂双层反套利校验（常规价差下买料>卖成品，0 空手来料印钞漏洞）
  7. 批量交易防拆单闭式定积分守恒校验（1×1000 vs 1000×1，总花费误差 < 1e-9）
  8. 差异化半衰期 T02 市场压力连续指数回归分段一致校验（误差 < 1e-12）
  9. 骆驼商队防向常规市场倒卖校验（商队最低卖价地板 1.85 > 常规卖价天花板 1.82）
 10. 走私商人溢价（+50% -> +35%）、30 日维持保护线与科技外键校验

用法：
  python3 docs/设定/贸易/工具/check_trade_system.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TRADE_PATH = Path(__file__).resolve().parent.parent / "输入" / "trade_market.json"
RES_PATH = ROOT / "docs" / "设定" / "资源" / "输入" / "resources.json"
BLD_PATH = ROOT / "docs" / "设定" / "建筑" / "输入" / "buildings.json"
TECH_PATH = ROOT / "docs" / "科技" / "输入" / "tech_tree.json"

LN2 = math.log(2.0)


def effective_trade_efficiency(e_raw: float, pivot: float, headroom: float, floor: float) -> float:
    """<=150% 线性，>150% 进入连续光滑指数饱和曲线（渐近上限 pivot + headroom = 180%）。"""
    e = max(floor, e_raw)
    if e <= pivot:
        return e
    return pivot + headroom * (1.0 - math.exp(-(e - pivot) / headroom))


def integrate_buy_slippage(q0: float, dq: float) -> float:
    """买入滑点 S_buy(u) = 2^clamp(u, 0, 1) 在 [q0, q0 + dq] 上的精确闭式定积分。"""
    q1 = q0 + dq
    total = 0.0
    a, b = q0, min(q1, 0.0)
    if b > a:
        total += (b - a) * 1.0
    a, b = max(q0, 0.0), min(q1, 1.0)
    if b > a:
        total += (math.pow(2.0, b) - math.pow(2.0, a)) / LN2
    a, b = max(q0, 1.0), q1
    if b > a:
        total += (b - a) * 2.0
    return total


def main() -> int:
    t_spec = json.loads(TRADE_PATH.read_text(encoding="utf-8"))
    r_spec = json.loads(RES_PATH.read_text(encoding="utf-8"))
    b_spec = json.loads(BLD_PATH.read_text(encoding="utf-8"))
    tech_spec = json.loads(TECH_PATH.read_text(encoding="utf-8"))

    errors: list[str] = []
    pmap = {p["id"]: float(p["value"]) for p in t_spec["trade_params"]}
    bld_by_id = {b["id"]: b for b in b_spec["buildings"]}
    tech_ids = {t["id"] for t in tech_spec["techs"]}

    # 1 & 2. 33 项可贸易资源与解锁建筑外键校验
    expected_tradable = {r["id"]: r for r in r_spec["resources"] if int(r["trade_tier"]) > 0}
    goods = t_spec["trade_goods"]
    goods_by_id = {g["id"]: g for g in goods}

    if set(goods_by_id.keys()) != set(expected_tradable.keys()):
        errors.append("Trade_Goods 与 resources.json 可贸易资源集合不匹配")

    tier_building_map = {1: "bazaar", 2: "market", 3: "trade_post", 4: "expo_center"}
    valid_vol_tags = {"NONE", "FOOD_CYCLE", "WINTER_WARM", "WAR_SUPPLY"}
    for g in goods:
        gid = g["id"]
        r = expected_tradable.get(gid)
        if r and int(g["trade_tier"]) != int(r["trade_tier"]):
            errors.append(f"资源 {gid} trade_tier 与 resources.json 不一致")
        expected_bld = tier_building_map.get(int(g["trade_tier"]))
        if g["unlock_building_id"] != expected_bld or g["unlock_building_id"] not in bld_by_id:
            errors.append(f"资源 {gid} 解锁建筑非法: {g['unlock_building_id']}")
        if float(g["base_price"]) <= 0 or int(g["market_depth"]) <= 0 or int(g["pressure_half_life_days"]) < 20:
            errors.append(f"资源 {gid} 基准价/深度/半衰期非法")
        if g.get("season_volatility_tag") not in valid_vol_tags:
            errors.append(f"资源 {gid} 行情标签非法: {g.get('season_volatility_tag')}")

    # 3. 石油(T3)基准卖价高于全部 T2 物资
    max_t2_price = max(float(g["base_price"]) for g in goods if int(g["trade_tier"]) == 2)
    oil_price = float(goods_by_id["oil"]["base_price"])
    if oil_price <= max_t2_price:
        errors.append(f"石油(T3)基准卖价 {oil_price} 必须高于全部 T2 物资最高价 {max_t2_price}")

    # 4. 贸易效率 150% 指数曲线验证
    pivot = pmap["trade_eff_exp_pivot"]
    headroom = pmap["trade_eff_exp_headroom"]
    e_floor = pmap["trade_net_eff_min"]
    e_max_asymp = pivot + headroom
    e_150 = effective_trade_efficiency(1.50, pivot, headroom, e_floor)
    e_200 = effective_trade_efficiency(2.00, pivot, headroom, e_floor)
    e_500 = effective_trade_efficiency(5.00, pivot, headroom, e_floor)
    if abs(e_150 - 1.50) > 1e-9 or not (1.70 < e_200 < e_max_asymp) or e_500 >= e_max_asymp:
        errors.append(f"150% 指数效率曲线异常: e150={e_150}, e200={e_200}, e500={e_500}")
    if pmap["trade_building_eff_cap"] > 0.25:
        errors.append("商贸建筑效率软顶过松（须 <= 0.25 以严控 150% 难度）")

    # 5. 纯 ×E / ÷E 防倒挂与跨城防倒爷走廊校验
    ratio_k = pmap["trade_base_buy_to_sell_ratio"]
    buy_floor = pmap["trade_buy_mult_floor"]
    sell_ceil = pmap["trade_sell_mult_ceil"]
    same_cap = pmap["trade_same_city_sell_to_buy_cap"]
    # 验证即使在渐近极限效率 1.80 下，纯公式 (K / E_max) 依然严格 > E_max
    if ratio_k / e_max_asymp <= e_max_asymp:
        errors.append(f"初始买卖倍率 K={ratio_k} 不足以在 180% 极限下防止 ×E/÷E 倒挂！")
    if not (sell_ceil < buy_floor):
        errors.append(f"违反跨城防倒爷走廊: sell_ceil({sell_ceil}) >= buy_floor({buy_floor})")

    # 6. 全 32 座加工厂反“买料加工卖成品”套利校验（100% 效率下 买=3.5×P, 卖=1.0×P）
    checked_recipes = 0
    max_ratio = 0.0
    for b in b_spec["buildings"]:
        sec_in = b.get("sec_in") or {}
        sec_out = b.get("sec_out") or {}
        if not sec_in or not sec_out:
            continue
        if all(k == "gold" or k in goods_by_id for k in sec_in) and all(k == "gold" or k in goods_by_id for k in sec_out):
            checked_recipes += 1
            in_gold = sum(v * (1.0 if k == "gold" else float(goods_by_id[k]["base_price"]) * ratio_k) for k, v in sec_in.items())
            out_gold = sum(v * (1.0 if k == "gold" else float(goods_by_id[k]["base_price"]) * 1.0) for k, v in sec_out.items())
            max_ratio = max(max_ratio, out_gold / max(in_gold, 1e-9))
            if out_gold >= in_gold:
                errors.append(f"加工厂 {b['id']}({b['name']}) 常规价差下买料({in_gold:.3f}) <= 卖成品({out_gold:.3f})")

    # 7. 批量防拆单闭式定积分守恒
    depth = 900.0
    p_buy_0 = 20.0 * ratio_k
    bulk_cost = p_buy_0 * depth * integrate_buy_slippage(0.0, 1000.0 / depth)
    split_cost = 0.0
    q_cur = 0.0
    step_dq = 1.0 / depth
    for _ in range(1000):
        split_cost += p_buy_0 * depth * integrate_buy_slippage(q_cur, step_dq)
        q_cur = min(1.0, q_cur + step_dq)
    split_diff = abs(bulk_cost - split_cost)
    if split_diff > 1e-8:
        errors.append(f"防拆单闭式定积分守恒误差超限: diff={split_diff:.2e}")

    # 8. 差异化半衰期 T02 分段一致校验（测试食物 45 日与铀 140 日）
    max_t02 = 0.0
    for hl in (float(goods_by_id["food"]["pressure_half_life_days"]), float(goods_by_id["uranium"]["pressure_half_life_days"])):
        k_decay = LN2 / hl
        q_one = -0.90 * math.exp(-k_decay * 90.0)
        q_step = -0.90
        for _ in range(90):
            q_step *= math.exp(-k_decay * 1.0)
        max_t02 = max(max_t02, abs(q_one - q_step))
    if max_t02 > 1e-12:
        errors.append(f"市场压力 T02 分段一致误差超限: {max_t02:.2e}")

    # 9 & 10. 商队防向常规市场倒卖 + 走私商人 + 30 日维持保护线校验
    traders = {t["id"]: t for t in t_spec["special_traders"]}
    if pmap["trade_caravan_min_buy_mult"] <= sell_ceil:
        errors.append(f"商队最低卖价地板 {pmap['trade_caravan_min_buy_mult']} 须严格 > 常规卖价上限 {sell_ceil}")
    if pmap["trade_sell_reserve_days"] != 30.0:
        errors.append("默认卖出安全保护线应为 30 游戏日（1 个游戏月）")
    cc = traders["TRADER_CAMEL_CARAVAN"]
    if cc["tech_duration_bonus_id"] not in tech_ids:
        errors.append(f"骆驼商队前置科技不存在: {cc['tech_duration_bonus_id']}")
    sm = traders["TRADER_SMUGGLER"]
    if abs(float(sm["tier34_buy_price_mult"]) - 1.50) > 1e-6 or not sm["bypass_building_tier"]:
        errors.append("走私商人须为默认+50%溢价(1.50×)且支持越级供货")
    if abs(pmap["trade_smuggler_global_policy_markup"] - 0.35) > 1e-6:
        errors.append("全球贸易体系走私溢价应对齐为 0.35")

    print("=" * 72)
    print("EverRealm 【贸易与市场定价 (BL-03 v1.1)】反套利与指数效率自检报告")
    print("=" * 72)
    print(f"  可贸易资源 : {len(goods)} 项（石油 T3={oil_price:.1f}金 > 全T2最高 {max_t2_price:.1f}金）")
    print(f"  效率指数曲线: 150%->{e_150*100:.1f}% | 200%->{e_200*100:.1f}% | 500%->{e_500*100:.1f}% (渐近硬上限 {e_max_asymp*100:.0f}%)")
    print(f"  纯×E/÷E防倒挂: K={ratio_k:.2f}× | 极限180%买={ratio_k/e_max_asymp:.2f}× > 卖={e_max_asymp:.2f}× | 跨城走廊买>={buy_floor:.2f}× > 卖<={sell_ceil:.2f}×")
    print(f"  32座加工厂 : 100% 满足买料 > 卖成品（最高 卖成品/买料 比 = {max_ratio:.3f} < 1.0，0 空手印钞）")
    print(f"  防拆单积分 : 1×1000买钢({bulk_cost:.2f}金) vs 1000×1分批({split_cost:.2f}金) | 差值 = {split_diff:.2e}")
    print(f"  双层波动T02: 食物半衰45日/铀140日 | 最大分段误差 = {max_t02:.2e} | 默认保留30日维持额超额无限卖")
    print("-" * 72)

    if errors:
        print(f"校验失败（发现 {len(errors)} 项错误）:")
        for err in errors:
            print(f"  - [ERROR] {err}")
        return 1

    print("ALL 10 HARD INVARIANTS PASSED! (×E/÷E零倒挂、150%指数曲线、石油T3定价、32厂0套利、防拆单与T02全过)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
