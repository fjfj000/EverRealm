#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
领地层级规范配置表生成器。

读取 docs/设定/领地/输入/territory_hierarchy.json，校验外键与唯一性后，
调用 tools/config/lib/config_writer.py 输出 4 张规范五行表头关系表：
  docs/设定/领地/产出/Territory_规范.xlsx
    1. Territory_Prefecture  一级府（5行，含晋升称号与成就说明）
    2. Territory_County      二级县（26行，含地域原型与默认地形）
    3. Territory             三级领地与初始势力（130行，每县5领地，领地名与独立XX氏解耦，支持玩家改名）
    4. Territory_Trait       一级府与二级县全部结构化特色（绑定真实 Resource/Building/Terrain ID）

用法：
  python3 docs/设定/领地/工具/generate_territory_xlsx.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

INPUT_PATH = Path(__file__).resolve().parent.parent / "输入" / "territory_hierarchy.json"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "产出" / "Territory_规范.xlsx"


def main() -> int:
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    prefs = data["prefectures"]
    counties = data["counties"]
    terrs = data["territories"]

    pref_rows = [
        [
            p["id"],
            p["name"],
            p["prototype"],
            p["archetype"],
            sum(1 for c in counties if c["prefecture_id"] == p["id"]),
            p["promotion_title"],
            p["promotion_desc"],
        ]
        for p in prefs
    ]

    county_rows = [
        [
            c["id"],
            c["prefecture_id"],
            c["name"],
            c["prototype"],
            c["default_terrain"],
            f"{c['name']}之主",
        ]
        for c in counties
    ]

    terr_rows = [
        [
            t["id"],
            t["prefecture_id"],
            t["county_id"],
            t["name"],
            t["faction_id"],
            t["default_faction_name"],
            True,
            t["terrain"],
            int(t["init_normal_points"]),
        ]
        for t in terrs
    ]

    trait_rows = []
    for p in prefs:
        for tr in p["traits"]:
            trait_rows.append([
                tr["id"],
                "PREFECTURE",
                p["id"],
                tr["name"],
                tr["effect_type"],
                tr["target_scope"],
                list(tr["target_ids"]),
                float(tr["value"]),
                int(tr["budget"]),
                tr["desc"],
            ])
    for c in counties:
        for tr in c["traits"]:
            trait_rows.append([
                tr["id"],
                "COUNTY",
                c["id"],
                tr["name"],
                tr["effect_type"],
                tr["target_scope"],
                list(tr["target_ids"]),
                float(tr["value"]),
                int(tr["budget"]),
                tr["desc"],
            ])

    sheets = [
        Sheet(
            name="Territory_Prefecture",
            columns=[
                Column("id", "一级府编号", "string", "唯一标识", ["required", "unique"]),
                Column("name", "一级府名称", "string", "概念层级名称", ["required"]),
                Column("prototype", "现实原型", "string", "广东地域文化原型", ["required"]),
                Column("archetype", "设计定位", "string", "玩法定位与核心补偿方向", ["required"]),
                Column("county_count", "下属县数", "int", "包含的二级县总数", ["required"]),
                Column("promotion_title", "晋升称号", "string", "统一全府后解锁称号", ["required"]),
                Column("promotion_desc", "晋升说明", "string", "成就与后续解锁内容占位说明", ["required"]),
            ],
            rows=pref_rows,
        ),
        Sheet(
            name="Territory_County",
            columns=[
                Column("id", "二级县编号", "string", "唯一标识", ["required", "unique"]),
                Column("prefecture_id", "所属一级府", "string", "关联Territory_Prefecture.id", ["required", "ref=Territory_Prefecture"]),
                Column("name", "二级县名称", "string", "概念层级名称（统一以县结尾）", ["required"]),
                Column("prototype", "现实原型", "string", "对应现实地名原型", ["required"]),
                Column("default_terrain", "代表地形", "string", "对齐战斗v2.1五地形", ["required", "set=PLAIN,FOREST,HIGHLAND,RIVERBANK,BASIN"]),
                Column("promotion_title", "自主称号", "string", "占领该县全部5个三级领地后晋升", ["required"]),
            ],
            rows=county_rows,
        ),
        Sheet(
            name="Territory",
            columns=[
                Column("id", "三级领地编号", "string", "可独立管理的实体主键", ["required", "unique"]),
                Column("prefecture_id", "所属一级府", "string", "关联Territory_Prefecture.id", ["required", "ref=Territory_Prefecture"]),
                Column("county_id", "所属二级县", "string", "关联Territory_County.id", ["required", "ref=Territory_County"]),
                Column("name", "三级领地名", "string", "固定地名，吞并后保持不变", ["required", "unique"]),
                Column("default_faction_id", "初始势力编号", "string", "开局归属势力ID", ["required", "unique"]),
                Column("default_faction_name", "默认势力名称", "string", "文雅XX氏模板，130个互不重复", ["required", "unique"]),
                Column("allow_player_rename", "允许玩家自定义名", "bool", "玩家选中出生势力后可改名覆盖默认名", ["required"]),
                Column("terrain", "本体地形", "string", "领地本体绑定地形", ["required", "set=PLAIN,FOREST,HIGHLAND,RIVERBANK,BASIN"]),
                Column("init_normal_points", "初始普通军事点数", "int", "标准开局统一为0（非出生自带，须耗资源建造；预留特殊剧本0-10）", ["required", "range=0-10"]),
            ],
            rows=terr_rows,
        ),
        Sheet(
            name="Territory_Trait",
            columns=[
                Column("id", "特色编号", "string", "唯一标识", ["required", "unique"]),
                Column("owner_level", "生效层级", "string", "PREFECTURE一级府/COUNTY二级县", ["required", "set=PREFECTURE,COUNTY"]),
                Column("owner_id", "归属层级编号", "string", "关联Territory_Prefecture或Territory_County", ["required", "ref=Territory_Prefecture,Territory_County"]),
                Column("name", "特色名称", "string", "中文显示名", ["required"]),
                Column("effect_type", "效果类型", "string", "程序解析的效果枚举键", ["required"]),
                Column("target_scope", "作用范围", "string", "RESOURCE/BUILDING/TERRAIN/SYSTEM", ["required", "set=RESOURCE,BUILDING,TERRAIN,SYSTEM"]),
                Column("target_ids", "目标标识列表", "string[]", "竖线分隔的真实Resource/Building/Terrain/System ID", []),
                Column("value", "数值幅度", "float", "百分比小数（如0.15表示+15%，-0.10表示-10%）或开关1.0", ["required"]),
                Column("budget_score", "平衡预算分", "int", "策划平衡评分参考（一级府与二级县各自约100分）", ["required"]),
                Column("description", "效果说明", "string", "策划与UI展示文案", ["required"]),
            ],
            rows=trait_rows,
        ),
    ]

    write_workbook(str(OUTPUT_PATH), sheets)
    print(
        f"已生成规范领地层级表: {OUTPUT_PATH.relative_to(ROOT)}"
        f"（Prefecture={len(pref_rows)}, County={len(county_rows)}, Territory={len(terr_rows)}, Trait={len(trait_rows)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
