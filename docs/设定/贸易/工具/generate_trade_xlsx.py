#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EverRealm 【贸易与市场定价】模块（BL-03 v1.1）规范配置表生成器。

读取 docs/设定/贸易/输入/trade_market.json，调用 tools/config/lib/config_writer.py
输出 3 张规范五行表头关系表：
  docs/设定/贸易/产出/Trade_规范.xlsx
    1. Trade_Param          22 项价差、150%指数效率、防套利走廊、30日维持保护与季节行情参数
    2. Trade_Goods          33 项可贸易资源100%基准卖价、深度、差异化半衰期、行情标签与行商参数
    3. Trade_SpecialTrader  骆驼商队与走私商人完整到访规则与定价参数

用法：
  python3 docs/设定/贸易/工具/generate_trade_xlsx.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

INPUT_PATH = Path(__file__).resolve().parent.parent / "输入" / "trade_market.json"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "产出" / "Trade_规范.xlsx"


def main() -> int:
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    param_rows = [
        [p["id"], p["group"], float(p["value"]), p["unit"], p["status"], p["desc"]]
        for p in data["trade_params"]
    ]

    goods_rows = [
        [
            g["id"],
            g["name"],
            int(g["trade_tier"]),
            g["unlock_building_id"],
            float(g["base_price"]),
            int(g["market_depth"]),
            int(g["pressure_half_life_days"]),
            g["season_volatility_tag"],
            float(g["caravan_weight"]),
            float(g["smuggler_weight"]),
            int(g["caravan_base_stock"]),
            int(g["smuggler_base_stock"]),
            bool(g["hedonism_affected"]),
            g["desc"],
        ]
        for g in data["trade_goods"]
    ]

    trader_rows = [
        [
            t["id"],
            t["code"],
            t["name"],
            float(t["annual_base_prob"]),
            int(t["duration_game_days"]),
            t["tech_duration_bonus_id"] or None,
            int(t["tech_duration_bonus_days"]),
            int(t["min_tier"]),
            int(t["max_tier"]),
            bool(t["bypass_building_tier"]),
            int(t["sell_slot_count"]),
            int(t["buyback_slot_count"]),
            float(t["tier1_buy_price_mult"]),
            float(t["tier2_buy_price_mult"]),
            float(t["tier34_buy_price_mult"]),
            float(t["buyback_bonus_ratio"]),
            bool(t["immune_to_market_pressure"]),
            t["desc"],
        ]
        for t in data["special_traders"]
    ]

    sheets = [
        Sheet(
            name="Trade_Param",
            columns=[
                Column("id", "参数编号", "string", "唯一参数键", ["required", "unique"]),
                Column(
                    "group",
                    "所属分组",
                    "string",
                    "SPREAD/EFFICIENCY/ANTI_ARBITRAGE/PROTECTION/PRESSURE/POLICY_HOOK/VOLATILITY/TRADER",
                    ["required", "set=SPREAD,EFFICIENCY,ANTI_ARBITRAGE,PROTECTION,PRESSURE,POLICY_HOOK,VOLATILITY,TRADER"],
                ),
                Column("value", "参数数值", "float", "浮点数值", ["required"]),
                Column("unit", "计量单位", "string", "单位说明", ["required"]),
                Column("status", "口径状态", "string", "FIXED_BASELINE/CALIBRATE", ["required", "set=FIXED_BASELINE,CALIBRATE"]),
                Column("description", "参数说明", "string", "设计口径与校准注释", ["required"]),
            ],
            rows=param_rows,
        ),
        Sheet(
            name="Trade_Goods",
            columns=[
                Column("id", "资源编号", "string", "严格关联Resource.id(trade_tier>0)", ["required", "unique"]),
                Column("name", "资源名称", "string", "统一中文名", ["required"]),
                Column("trade_tier", "贸易流通等级", "int", "1~4对应小市集/市场/贸易站/展览中心", ["required", "range=1-4"]),
                Column("unlock_building_id", "解锁商贸建筑", "string", "关联Building.id(bazaar/market/trade_post/expo_center)", ["required"]),
                Column("base_price", "100%基准卖价(金)", "float", "100%效率无波动时卖出1单位所得黄金；标准买入原价=3.5×base_price", ["required"]),
                Column("market_depth", "基础市场深度", "int", "价格耐砸/耐买缓冲刻度D_base（非数量上限，卖出无硬上限）", ["required", "range=1-1000000"]),
                Column("pressure_half_life_days", "回暖半衰期(游戏日)", "int", "大宗民生45~60日快回暖护特产出口；高精战略110~140日", ["required", "range=20-400"]),
                Column("season_volatility_tag", "世界行情标签", "string", "NONE/FOOD_CYCLE/WINTER_WARM/WAR_SUPPLY", ["required", "set=NONE,FOOD_CYCLE,WINTER_WARM,WAR_SUPPLY"]),
                Column("caravan_weight", "骆驼商队权重", "float", "0表示不进入商队货池", ["required"]),
                Column("smuggler_weight", "走私商人权重", "float", "0表示不进入走私货池", ["required"]),
                Column("caravan_base_stock", "商队基础限量", "int", "仅限商队单次马车存货量（常规贸易无上限）", ["required", "range=0-100000"]),
                Column("smuggler_base_stock", "走私基础限量", "int", "仅限走私单次带货量（常规贸易无上限）", ["required", "range=0-100000"]),
                Column("is_hedonism_affected", "是否吃享乐主义", "bool", "玉石/陶瓷/香料为true（买卖基价同×1.30）", ["required"]),
                Column("description", "定价说明", "string", "产业链锚定与特色说明", ["required"]),
            ],
            rows=goods_rows,
        ),
        Sheet(
            name="Trade_SpecialTrader",
            columns=[
                Column("id", "行商编号", "string", "唯一标识", ["required", "unique"]),
                Column("code", "行商枚举键", "string", "CAMEL_CARAVAN/SMUGGLER", ["required", "unique"]),
                Column("name", "行商名称", "string", "中文显示名", ["required"]),
                Column("annual_base_prob", "基础年触发率", "float", "每个游戏年的基础触发概率[0,1]", ["required", "range=0-1"]),
                Column("duration_game_days", "基础停留日数", "int", "停留游戏日（1日=2真实秒）", ["required", "range=1-100"]),
                Column("tech_duration_bonus_id", "延寿前置科技", "string?", "如TECH_CUL_MARITIME_EXPLORE", []),
                Column("tech_duration_bonus_days", "科技延寿日数", "int", "解锁科技后额外停留游戏日", ["required", "range=0-50"]),
                Column("min_tier", "最低货池等级", "int", "货池最低trade_tier", ["required", "range=1-4"]),
                Column("max_tier", "最高货池等级", "int", "货池最高trade_tier", ["required", "range=1-4"]),
                Column("can_bypass_building_tier", "是否越级解锁", "bool", "走私商人true可无视商贸建筑等级提前买高阶料", ["required"]),
                Column("sell_slot_count", "售卖货槽数", "int", "每次到访随机刷出的可买资源种类数", ["required", "range=1-20"]),
                Column("buyback_slot_count", "高价收购槽数", "int", "每次到访随机高价收购的资源种类数", ["required", "range=0-10"]),
                Column("tier1_buy_price_mult", "1级买入倍率", "float", "商队相对常规买价0.90 / 走私相对标准买价1.50", ["required"]),
                Column("tier2_buy_price_mult", "2级买入倍率", "float", "商队相对常规买价0.95 / 走私相对标准买价1.50", ["required"]),
                Column("tier34_buy_price_mult", "3~4级买入倍率", "float", "走私默认1.50（全球贸易体系降1.35）", ["required"]),
                Column("buyback_bonus_ratio", "收购溢价比例", "float", "在常规卖价基础上额外加成（商队0.10）", ["required"]),
                Column("is_immune_to_pressure", "是否免疫滑点", "bool", "独立限量货池免疫常规市场滑点", ["required"]),
                Column("description", "机制说明", "string", "完整行商规则说明", ["required"]),
            ],
            rows=trader_rows,
        ),
    ]

    write_workbook(str(OUTPUT_PATH), sheets)
    print(
        f"已生成规范贸易表: {OUTPUT_PATH.relative_to(ROOT)}"
        f"（TradeParam={len(param_rows)}, TradeGoods={len(goods_rows)}, SpecialTrader={len(trader_rows)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
