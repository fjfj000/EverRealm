#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
领地状态规范配置表生成器（9项单领地状态 + 四季天气 + 4档医疗 + 冬衣抵消）。

读取 docs/设定/领地/输入/territory_status.json，调用 tools/config/lib/config_writer.py
输出 4 张规范五行表头关系表：
  docs/设定/领地/产出/Territory_Status_规范.xlsx
    1. Territory_StatusParam  9项领地状态核心可配参数（锚点/上下限/权重/衰减率/曲线参数）
    2. Season_Weather         四季×天气12组合倍率与寒冷产速（含水稻/草药/渔船/水电/风电）
    3. Medical_BuildingRate   4档医疗建筑（clinic/health_center/hospital/medical_center）本地治疗速率
    4. Cold_ClothingOffset    御寒冬衣资源（hemp_cloth/cotton_cloth）本领地成批抵消寒冷值配置

用法：
  python3 docs/设定/领地/工具/generate_territory_status_xlsx.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

INPUT_PATH = Path(__file__).resolve().parent.parent / "输入" / "territory_status.json"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "产出" / "Territory_Status_规范.xlsx"


def main() -> int:
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    param_rows = [
        [p["id"], p["group"], float(p["value"]), p["unit"], p["status"], p["desc"]]
        for p in data["status_params"]
    ]

    sw_rows = [
        [
            s["id"],
            s["season"],
            s["weather"],
            int(s["duration_game_days"]),
            float(s["paddy_mult"]),
            float(s["herb_mult"]),
            float(s["boat_mult"]),
            float(s["hydro_power_mult"]),
            float(s["wind_power_mult"]),
            float(s["cold_per_person_per_day"]),
            s["desc"],
        ]
        for s in data["season_weather_matrix"]
    ]

    med_rows = [
        [
            m["id"],
            int(m["tier"]),
            m["building_id"],
            m["building_name"],
            float(m["treat_per_real_sec"]),
            float(m["treat_per_game_day"]),
            int(m["tier1_equivalent"]),
            m["status"],
            m["desc"],
        ]
        for m in data["medical_building_rates"]
    ]

    cold_rows = [
        [
            c["id"],
            c["resource_id"],
            c["resource_name"],
            float(c["cold_offset_per_unit"]),
            int(c["consume_priority"]),
            c["status"],
            c["desc"],
        ]
        for c in data["cold_clothing_offsets"]
    ]

    sheets = [
        Sheet(
            name="Territory_StatusParam",
            columns=[
                Column("id", "参数编号", "string", "唯一参数键", ["required", "unique"]),
                Column(
                    "group",
                    "所属指标组",
                    "string",
                    "PROSPERITY/HAPPINESS/HEALTH/MORALE/CONGESTION/POLLUTION/COLD/WORK_EFFICIENCY/DISEASE",
                    ["required", "set=PROSPERITY,HAPPINESS,HEALTH,MORALE,CONGESTION,POLLUTION,COLD,WORK_EFFICIENCY,DISEASE"],
                ),
                Column("value", "参数数值", "float", "浮点数值（百分比均以小数表示）", ["required"]),
                Column("unit", "计量单位", "string", "单位说明", ["required"]),
                Column("status", "口径状态", "string", "FIXED_BASELINE/BUILDING_BOUND/CALIBRATE", ["required", "set=FIXED_BASELINE,BUILDING_BOUND,CALIBRATE"]),
                Column("description", "参数说明", "string", "设计口径与平衡注释", ["required"]),
            ],
            rows=param_rows,
        ),
        Sheet(
            name="Season_Weather",
            columns=[
                Column("id", "组合编号", "string", "唯一标识", ["required", "unique"]),
                Column("season", "季节", "string", "SPRING/SUMMER/AUTUMN/WINTER", ["required", "set=SPRING,SUMMER,AUTUMN,WINTER"]),
                Column("weather", "天气", "string", "COLD/NORMAL/WARM", ["required", "set=COLD,NORMAL,WARM"]),
                Column("duration_game_days", "季节持续游戏日", "int", "100游戏日=200真实秒（1游戏日=2真实秒）", ["required", "range=1-1000"]),
                Column("paddy_mult", "水稻田产率倍率", "float", "季节×天气乘法叠加结果（绑定paddy）", ["required", "range=0-5"]),
                Column("herb_mult", "药圃产率倍率", "float", "春季+50%（绑定herb_garden）", ["required", "range=0-5"]),
                Column("boat_mult", "渔船产率倍率", "float", "夏季+20%（绑定small_boat/modern_boat）", ["required", "range=0-5"]),
                Column("hydro_power_mult", "水力发电倍率", "float", "冬季停止发电0.0（绑定hydro_power）", ["required", "range=0-5"]),
                Column("wind_power_mult", "风力发电倍率", "float", "春夏效率降为0.5（绑定wind_power）", ["required", "range=0-5"]),
                Column("cold_per_person_per_day", "每人每游戏日产寒值", "float", "按本领地人口与天且县特色结算进入本领地寒冷负荷", ["required", "range=0-10"]),
                Column("description", "效果说明", "string", "策划与UI展示文案", ["required"]),
            ],
            rows=sw_rows,
        ),
        Sheet(
            name="Medical_BuildingRate",
            columns=[
                Column("id", "档位编号", "string", "唯一标识", ["required", "unique"]),
                Column("tier", "医疗等级", "int", "1~4级医疗设施档位", ["required", "range=1-4"]),
                Column("building_id", "对应建筑编号", "string", "关联Building.id（clinic/health_center/hospital/medical_center）", ["required", "unique"]),
                Column("building_name", "对应建筑名称", "string", "中文显示名", ["required"]),
                Column("treat_per_real_sec", "每秒治疗生病值", "float", "每真实秒消除本领地生病值（停机归0，严禁跨领地治疗）", ["required", "range=0-1000"]),
                Column("treat_per_game_day", "每游戏日治疗生病值", "float", "按1游戏日=2真实秒折算", ["required", "range=0-2000"]),
                Column("tier1_equivalent", "一级诊所等效倍数", "int", "相对clinic(0.1/s)的等效倍率", ["required", "range=1-1000"]),
                Column("status", "口径状态", "string", "CALIBRATE/FIXED_BASELINE", ["required", "set=CALIBRATE,FIXED_BASELINE"]),
                Column("description", "规则说明", "string", "本领地维护消耗、停机规则与晋丁县+20%加成说明", ["required"]),
            ],
            rows=med_rows,
        ),
        Sheet(
            name="Cold_ClothingOffset",
            columns=[
                Column("id", "抵消项编号", "string", "唯一标识", ["required", "unique"]),
                Column("resource_id", "对应资源编号", "string", "关联Resource.id（hemp_cloth/cotton_cloth）", ["required", "unique"]),
                Column("resource_name", "对应资源名称", "string", "中文显示名", ["required"]),
                Column("cold_offset_per_unit", "每单位抵消寒冷值", "float", "本领地成批冬衣补给抵消量（麻衣200/棉衣400）", ["required", "range=1-10000"]),
                Column("consume_priority", "优先消耗顺序", "int", "数字越小越优先消耗（先麻衣后棉衣）", ["required", "range=1-10"]),
                Column("status", "口径状态", "string", "CALIBRATE/FIXED_BASELINE", ["required", "set=CALIBRATE,FIXED_BASELINE"]),
                Column("description", "规则说明", "string", "与本领地织造产能及同势力资源直传调拨衔接说明", ["required"]),
            ],
            rows=cold_rows,
        ),
    ]

    write_workbook(str(OUTPUT_PATH), sheets)
    print(
        f"已生成规范领地状态表: {OUTPUT_PATH.relative_to(ROOT)}"
        f"（StatusParam={len(param_rows)}, SeasonWeather={len(sw_rows)}, MedicalRate={len(med_rows)}, ColdOffset={len(cold_rows)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
