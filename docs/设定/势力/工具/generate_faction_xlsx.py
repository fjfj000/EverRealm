#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
独立【势力】模块规范配置表生成器。

读取 docs/设定/势力/输入/faction_status.json，调用 tools/config/lib/config_writer.py
输出 3 张规范五行表头关系表：
  docs/设定/势力/产出/Faction_规范.xlsx
    1. Faction_StatusParam      势力级核心状态与吞并战损参数（声望下限/晋升奖励/强攻与劝降保留率）
    2. Faction_PrestigeAction   势力声望收支动作表（里程碑/晋升/战役/劝降/霸权/预留朝贡）
    3. Faction_TraitShareScope  领地特色生效作用域表（默认本领地 TERRITORY -> 科技后同县 COUNTY）

用法：
  python3 docs/设定/势力/工具/generate_faction_xlsx.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

INPUT_PATH = Path(__file__).resolve().parent.parent / "输入" / "faction_status.json"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "产出" / "Faction_规范.xlsx"


def main() -> int:
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    param_rows = [
        [p["id"], p["group"], float(p["value"]), p["unit"], p["status"], p["desc"]]
        for p in data["faction_params"]
    ]

    action_rows = [
        [
            a["id"],
            a["code"],
            a["name"],
            a["direction"],
            a["resource_id"],
            float(a["base_amount"]),
            a["status"],
            a["desc"],
        ]
        for a in data["prestige_actions"]
    ]

    scope_rows = [
        [s["id"], s["code"], s["name"], s["unlock_tech_id"], s["desc"]]
        for s in data["trait_share_scopes"]
    ]

    sheets = [
        Sheet(
            name="Faction_StatusParam",
            columns=[
                Column("id", "参数编号", "string", "唯一参数键", ["required", "unique"]),
                Column("group", "所属分组", "string", "PRESTIGE/CONQUEST", ["required", "set=PRESTIGE,CONQUEST"]),
                Column("value", "参数数值", "float", "浮点数值（比例以小数表示）", ["required"]),
                Column("unit", "计量单位", "string", "单位说明", ["required"]),
                Column("status", "口径状态", "string", "FIXED_BASELINE/CALIBRATE", ["required", "set=FIXED_BASELINE,CALIBRATE"]),
                Column("description", "参数说明", "string", "设计口径与校准注释", ["required"]),
            ],
            rows=param_rows,
        ),
        Sheet(
            name="Faction_PrestigeAction",
            columns=[
                Column("id", "动作编号", "string", "唯一标识", ["required", "unique"]),
                Column("code", "动作枚举键", "string", "程序使用的大写下划线枚举键", ["required", "unique"]),
                Column("name", "动作名称", "string", "中文显示名", ["required"]),
                Column("direction", "收支方向", "string", "GAIN获得/SPEND消耗/BOTH双向", ["required", "set=GAIN,SPEND,BOTH"]),
                Column("resource_id", "绑定战略资源", "string", "固定关联Resource.id=prestige", ["required"]),
                Column("base_amount", "参考基础值", "float", "默认参考声望变动量（待外交流程校准）", ["required", "range=0-100000"]),
                Column("status", "功能状态", "string", "ACTIVE_PLANNED/RESERVED_FUTURE", ["required", "set=ACTIVE_PLANNED,RESERVED_FUTURE"]),
                Column("description", "规则说明", "string", "触发条件与幂等要求", ["required"]),
            ],
            rows=action_rows,
        ),
        Sheet(
            name="Faction_TraitShareScope",
            columns=[
                Column("id", "作用域编号", "string", "唯一标识", ["required", "unique"]),
                Column("code", "作用域枚举", "string", "TERRITORY/COUNTY", ["required", "unique", "set=TERRITORY,COUNTY"]),
                Column("name", "作用域名称", "string", "中文说明", ["required"]),
                Column("unlock_tech_id", "前置科技编号", "string", "留空表示默认生效；非空表示需解锁该势力科技", []),
                Column("description", "生效规则", "string", "领地特色共享范围与去重约束", ["required"]),
            ],
            rows=scope_rows,
        ),
    ]

    write_workbook(str(OUTPUT_PATH), sheets)
    print(
        f"已生成规范势力表: {OUTPUT_PATH.relative_to(ROOT)}"
        f"（FactionParam={len(param_rows)}, PrestigeAction={len(action_rows)}, TraitShareScope={len(scope_rows)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
