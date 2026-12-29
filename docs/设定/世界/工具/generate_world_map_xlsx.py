#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EverRealm 【世界地图与行军规则】模块（BL-02）规范配置表生成器。

读取 docs/设定/世界/输入/world_map.json，调用 tools/config/lib/config_writer.py
输出 3 张规范五行表头关系表：
  docs/设定/世界/产出/WorldMap_规范.xlsx
    1. WorldMap_Param   保护期、行军速度、道路倍率与中途拦截全局参数
    2. WorldMap_Node    130 个三级领地逻辑坐标、枢纽等级与港口属性
    3. WorldMap_Edge    全图陆路与南海近海航道无向边（含距离、战斗地形与解锁科技）

用法：
  python3 docs/设定/世界/工具/generate_world_map_xlsx.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

INPUT_PATH = Path(__file__).resolve().parent.parent / "输入" / "world_map.json"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "产出" / "WorldMap_规范.xlsx"


def main() -> int:
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    param_rows = [
        [p["id"], p["group"], float(p["value"]), p["unit"], p["status"], p["desc"]]
        for p in data["world_map_params"]
    ]

    node_rows = [
        [
            n["id"],
            n["name"],
            n["prefecture_id"],
            n["county_id"],
            n["terrain"],
            float(n["x"]),
            float(n["y"]),
            n["hub_tier"],
            bool(n["is_coastal_port"]),
        ]
        for n in data["nodes"]
    ]

    edge_rows = [
        [
            e["id"],
            e["from_territory_id"],
            e["to_territory_id"],
            e["edge_kind"],
            e["road_type"],
            float(e["distance"]),
            e["battle_terrain"],
            e["unlock_tech_id"] or None,
            bool(e["is_bidirectional"]),
            e["note"],
        ]
        for e in data["edges"]
    ]

    sheets = [
        Sheet(
            name="WorldMap_Param",
            columns=[
                Column("id", "参数编号", "string", "唯一参数键", ["required", "unique"]),
                Column(
                    "group",
                    "所属分组",
                    "string",
                    "PROTECTION/MARCH/ROAD/INTERCEPT/SEA_LANE",
                    ["required", "set=PROTECTION,MARCH,ROAD,INTERCEPT,SEA_LANE"],
                ),
                Column("value", "参数数值", "float", "浮点数值（开关1=开启/0=关闭）", ["required"]),
                Column("unit", "计量单位", "string", "单位说明", ["required"]),
                Column("status", "口径状态", "string", "FIXED_BASELINE/CALIBRATE", ["required", "set=FIXED_BASELINE,CALIBRATE"]),
                Column("description", "参数说明", "string", "规则与校准注释", ["required"]),
            ],
            rows=param_rows,
        ),
        Sheet(
            name="WorldMap_Node",
            columns=[
                Column("id", "领地节点编号", "string", "严格一一对应Territory.id", ["required", "unique"]),
                Column("name", "领地名称", "string", "与Territory.name一致", ["required"]),
                Column("prefecture_id", "所属一级府", "string", "关联Territory_Prefecture.id", ["required"]),
                Column("county_id", "所属二级县", "string", "关联Territory_County.id", ["required"]),
                Column("terrain", "节点默认地形", "string", "PLAIN/FOREST/HIGHLAND/RIVERBANK/BASIN", ["required", "set=PLAIN,FOREST,HIGHLAND,RIVERBANK,BASIN"]),
                Column("x", "画布X坐标", "float", "战略地图归一化横坐标[0,1000]（西->东）", ["required", "range=0-1000"]),
                Column("y", "画布Y坐标", "float", "战略地图归一化纵坐标[0,600]（北->南）", ["required", "range=0-600"]),
                Column(
                    "hub_tier",
                    "战略枢纽等级",
                    "string",
                    "PREFECTURE_CAPITAL/COUNTY_HUB/CHOKEPOINT/PORT/STANDARD",
                    ["required", "set=PREFECTURE_CAPITAL,COUNTY_HUB,CHOKEPOINT,PORT,STANDARD"],
                ),
                Column("is_coastal_port", "是否沿海海港", "bool", "true表示可挂载南海近海航道SEA_LANE", ["required"]),
            ],
            rows=node_rows,
        ),
        Sheet(
            name="WorldMap_Edge",
            columns=[
                Column("id", "通路编号", "string", "唯一标识", ["required", "unique"]),
                Column("from_territory_id", "起点领地", "string", "关联WorldMap_Node.id", ["required", "ref=WorldMap_Node"]),
                Column("to_territory_id", "终点领地", "string", "关联WorldMap_Node.id", ["required", "ref=WorldMap_Node"]),
                Column("edge_kind", "通路大类", "string", "LAND陆路/SEA_LANE近海航道", ["required", "set=LAND,SEA_LANE"]),
                Column("road_type", "道路细类", "string", "MAIN_ROAD/HILL_PASS/RIVER_FERRY/COASTAL_SEA", ["required", "set=MAIN_ROAD,HILL_PASS,RIVER_FERRY,COASTAL_SEA"]),
                Column("distance", "通路距离", "float", "无量纲战略距离，用于A*寻路与行军耗时", ["required", "range=1-5000"]),
                Column("battle_terrain", "野战遭遇地形", "string", "同边相向遭遇战展开时的战场五地形", ["required", "set=PLAIN,FOREST,HIGHLAND,RIVERBANK,BASIN"]),
                Column("unlock_tech_id", "解锁前置科技", "string?", "陆路为空；海路固定为TECH_CUL_MARITIME_EXPLORE", []),
                Column("is_bidirectional", "是否双向通行", "bool", "默认true双向无向边", ["required"]),
                Column("note", "地理通道备注", "string", "岭南地理通道说明", ["required"]),
            ],
            rows=edge_rows,
        ),
    ]

    write_workbook(str(OUTPUT_PATH), sheets)
    print(
        f"已生成规范世界地图表: {OUTPUT_PATH.relative_to(ROOT)}"
        f"（WorldMapParam={len(param_rows)}, Node={len(node_rows)}, Edge={len(edge_rows)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
