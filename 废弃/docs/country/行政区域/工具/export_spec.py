# -*- coding: utf-8 -*-
"""行政区域工具的共用导出：规范 xlsx + 规范 JSON。

generate_regions.py 与 build_rulebook.py 都调这里，
保证两边产出的表名、字段名、类型完全一致，
能被 tools/config 的导表工具直接采纳。

设计原则：
  - 原有产物（单行表头、带公式的可读版）保留不动，策划直接看
  - 额外写一份规范版，供导出流程消费
  - 规范版与可读版同源同值，只是表头结构不同
"""
import json
import sys
from pathlib import Path

from openpyxl import Workbook

# 规范写表库在 tools/config/lib。
_HERE = Path(__file__).resolve()
CONFIG_LIB = _HERE.parents[4] / "tools" / "config" / "lib"
if str(CONFIG_LIB) not in sys.path:
    sys.path.insert(0, str(CONFIG_LIB))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

# ---------- 公共列定义 ----------

# 十国各单位共有的 30 列。中文名与可读版一致，英文字段名按导表规范。
DISTRICT_COLUMNS = [
    Column("country", "国家", "string", "国家编号与名称"),
    Column("bloc", "方位", "string", "南方 / 中原 / 东方 / 北方 / 西方"),
    Column("militarization", "兵役", "string", "兵役档位"),
    Column("war_state", "国势", "string", "国势档位"),
    Column("level", "级别", "string", "郡 / 京畿 / 县 / 要塞"),
    Column("id", "编号", "string", "区划节点编号"),
    Column("name", "名称", "string", "地名"),
    Column("is_star", "明星", "string", "是 / 空"),
    Column("star_name", "明星名", "string", ""),
    Column("terrain", "地形", "string", ""),
    Column("area_km2", "面积", "int", "km²"),
    Column("population", "人口", "int", ""),
    Column("army", "兵力", "int", "常备兵力"),
    Column("army_ratio", "兵力占人口", "float", ""),
    Column("manufacture", "制造", "int", ""),
    Column("defense", "城防", "int", ""),
    Column("culture", "文化", "int", ""),
    Column("economy", "经济", "int", ""),
    Column("grain", "产粮", "int", ""),
    Column("building", "建筑", "int", ""),
    Column("herd", "畜牧", "int", ""),
    Column("politics", "政治", "int", ""),
    Column("tech", "科技", "int", ""),
    Column("hero", "英雄", "int", "国级名额"),
    Column("combat_score", "综合战力", "int", ""),
    Column("pop_ratio", "人口倍率", "float", "相对同级最小"),
    Column("star_ratio", "特色倍率", "float", "明星指标倍率"),
    Column("xiang_count", "乡数量", "int", ""),
    Column("cun_count", "里村数量", "int", ""),
    Column("trait", "特征", "string", "方位特征说明"),
]

# 规则表的 15 列（12 个指标 × 6 个级别）。
RULE_LEVELS = ["C1", "C2", "C3", "C4", "C5", "C6"]


def rule_columns():
    """生成规则表的列定义。每个指标占 6 列（各级下限/上限分开成行）。"""
    return [
        Column("metric", "指标", "string", "人数 / 兵力 / 面积 / 制造 / 城防 / 文化 / 经济 / 产粮 / 建筑"),
        Column("metric_key", "指标键", "string", "英文键，程序用"),
        Column("level", "级别", "string", "C1..C6"),
        Column("level_name", "级别名", "string", "里村 / 乡 / 县 / 郡国 / 京畿 / 要塞"),
        Column("min_value", "下限", "int", ""),
        Column("max_value", "上限", "int", ""),
        Column("ratio_to_prev", "相对前级倍率", "float", "下限倍率，C1 恒为 1"),
    ]


def write_rulebook(target, rules, notes=None):
    """写规范版规则表。

    rules: [(中文指标名, 英文字段键, [6 个下限], [6 个上限]), ...]
    """
    level_names = {
        "C1": "里村", "C2": "乡", "C3": "县",
        "C4": "郡国", "C5": "京畿", "C6": "要塞",
    }
    rows = []
    for label, key, mins, maxs in rules:
        prev = None
        for i, code in enumerate(RULE_LEVELS):
            low = mins[i]
            ratio = 1.0 if prev is None or prev == 0 else round(low / prev, 3)
            rows.append([label, key, code, level_names[code], low, maxs[i], ratio])
            prev = low
    sheets = [Sheet("DistrictRule", rule_columns(), rows)]

    if notes:
        note_cols = [
            Column("seq", "序号", "int", ""),
            Column("text", "说明", "string", ""),
        ]
        note_rows = [[i + 1, text] for i, text in enumerate(notes)]
        sheets.append(Sheet("DistrictNote", note_cols, note_rows))

    write_workbook(target, sheets)


def write_json(target, payload):
    """写规范 JSON：顶层带 version，表按名称组织。"""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return target


def sheet_to_dict(columns, rows):
    """把 (Column 列表, 行列表) 转成 [{字段名: 值}]，与导表工具的 JSON 产物一致。"""
    out = []
    for row in rows:
        record = {}
        for col, value in zip(columns, row):
            record[col.name] = value
        out.append(record)
    return out


def build_region_json(countries_rows, jun_rows, xian_rows, star_rows,
                      scale_rows, feat_rows):
    """区划 JSON。结构与 assets/resources/config/country/ 下的产物一致。"""
    return {
        "version": 1,
        "CountrySummary": sheet_to_dict(DISTRICT_COLUMNS, countries_rows),
        "Prefecture": sheet_to_dict(DISTRICT_COLUMNS, jun_rows),
        "County": sheet_to_dict(DISTRICT_COLUMNS, xian_rows),
        "StarSite": sheet_to_dict(DISTRICT_COLUMNS, star_rows),
        "MilitaryScale": [
            {
                "kind": row[0],
                "name": row[1],
                "standing_ratio": row[2] if row[2] != "" else None,
                "levy_ratio": row[3] if row[3] != "" else None,
                "comment": row[4] if len(row) > 4 else "",
            }
            for row in scale_rows
        ],
        "CountryTrait": [
            {
                "country": row[0], "bloc": row[1], "trait": row[2],
                "militarization": row[3], "standing": row[4], "war_state": row[5],
                "pop_density": row[6], "wealth": row[7], "star_name": row[8],
                "star_metric": row[9], "forts": row[10], "hero": row[11],
                "prefecture_count": row[12], "county_count": row[13],
                "xiang_count": row[14], "cun_count": row[15],
            }
            for row in feat_rows
        ],
    }
