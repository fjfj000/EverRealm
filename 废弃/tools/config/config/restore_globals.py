# -*- coding: utf-8 -*-
"""补回迁移中丢失的全局参数与说明。

三个缺口（由 tools/check/diff_migration.py 查出）：
  1. 国家特征.json 的 6 个全局标量 → WorldConfig 单例表
  2. 属性行动.json 的「经验曲线」 → ExperienceCurve 表
  3. 属性行动.json 的「说明」 → ActionNote 表

这些是程序要用的数值（经验曲线）或设计约束（全局参数），
不该只留在一个没人导出的手写 JSON 里。

用法：
    python3 tools/config/config/restore_globals.py
幂等：重复运行不会重复添加。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from openpyxl import load_workbook  # noqa: E402

from config_writer import Column, Sheet, write_workbook  # noqa: E402

# ---------- 要补的内容 ----------

# 1. 国家特征的全局参数。这些是生成器与运行时的公共常量。
WORLD_GLOBALS = [
    ("total_area_km2", "国土总面积", "int", 9600000, "十国合计，km²"),
    ("base_persons_per_km2", "基础人口密度", "int", 36, "每 km² 基准人数"),
    ("local_army_cap", "本地驻军上限", "float", 0.4, "占本地人口比例上限"),
    ("local_army_floor", "本地驻军下限", "float", 0.01, "占本地人口比例下限"),
    ("area_peak_max", "面积倍率上限", "float", 3, "明星单位相对普通单位的面积上限"),
    ("metric_peak_max", "指标倍率上限", "float", 8, "明星单位特色指标的上限"),
]


def restore_world_globals():
    """补 WorldConfig 单例表到 config/World.xlsx。"""
    src = ROOT / "docs/country/行政区域/特征/国家特征.json"
    if not src.exists():
        print("跳过 WorldConfig：找不到源 JSON")
        return

    doc = json.loads(src.read_text(encoding="utf-8"))
    target = ROOT / "config/World.xlsx"
    if not target.exists():
        print("跳过 WorldConfig：找不到 config/World.xlsx")
        return

    # 从 JSON 读实际值，不写死。
    rows = []
    for key, label, typ, fallback, comment in WORLD_GLOBALS:
        value = doc.get(key, fallback)
        rows.append([key, value])

    # 键值表：只有 key 与 value 两列，导表工具会识别成 kv 模式，
    # 产出扁平对象 { total_area_km2: 9600000, ... }。
    cols = [
        Column("key", "字段名", "string", "程序读的键"),
        Column("value", "值", "float", "数值"),
    ]

    # 读现有 sheet，保留 Country / Bloc，加 WorldConfig。
    wb = load_workbook(target)
    existing = [s for s in wb.sheetnames]
    wb.close()

    # 用 config_writer 重写整个工作簿，需要先读出已有表。
    sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))
    from read_spec import read_tables_from_xlsx

    tables = read_tables_from_xlsx(target)
    sheets = []

    # Country：从源 JSON 重建。
    # 不从 xlsx 读，因为 xlsx 可能已被上一轮覆盖坏了（settlement 就是这么丢的）。
    countries_json = doc.get("countries") or []
    if countries_json:
        sheets.append(build_sheet("Country", countries_json, COUNTRY_COLUMNS))
    # Bloc：单例，存的是五方位的说明文字。从源 JSON 的主键直接重建，
    # 因为 read_spec 读单例表时字段名已被映射成英文，取不到中文键。
    blocs = doc.get("blocs") or {}
    if blocs:
        bloc_row = [[blocs.get(k, "") for k in ("南方", "中原", "东方", "北方", "西方")]]
        sheets.append(Sheet("Bloc_Global", BLOC_COLUMNS, bloc_row))

    sheets.append(Sheet("WorldConfig", cols, rows))
    write_workbook(target, sheets)
    print(f"✓ WorldConfig 已补入 config/World.xlsx（{len(rows)} 个全局参数）")


COUNTRY_COLUMNS = [
    Column("id", "编号", "string"), Column("name", "名称", "string"),
    Column("bloc", "方位", "string"), Column("direction", "文化方位", "string"),
    Column("trait", "特征", "string"), Column("territory_weight", "领土权重", "int"),
    Column("militarization", "兵役", "string"), Column("forts", "要塞", "int"),
    Column("settlement.jun", "郡数", "int"),
    Column("settlement.capital_county", "京畿县数", "int"),
    Column("settlement.county_per_prefecture", "每郡县数", "int"),
    Column("settlement.xiang_per_county", "每县乡数", "int"),
    Column("settlement.cun_per_xiang", "每乡里村数", "int"),
    Column("pop_density", "人口密度系数", "float"),
    Column("wealth", "富裕", "float"), Column("grain", "产粮", "float"),
    Column("culture", "文化", "float"), Column("make", "制造", "float"),
    Column("defense", "城防", "float"), Column("build", "建筑", "float"),
    Column("politics", "政治", "float"), Column("tech", "科技", "float"),
    Column("herd", "畜牧", "float"), Column("hero", "英雄", "int"),
    Column("terrains", "地形组", "string"), Column("prefecture_names", "郡名组", "string"),
    Column("capital_title", "京名", "string"), Column("star_title", "明星名", "string"),
    Column("star_metrics", "明星指标", "string"), Column("pop_peak", "人口倍率", "float"),
    Column("metric_peak", "特色倍率", "float"), Column("army_boost", "兵力加成", "float"),
    Column("unit_q", "兵种强度", "int[]"),
]

BLOC_COLUMNS = [
    Column("south", "南方", "string"), Column("central", "中原", "string"),
    Column("east", "东方", "string"), Column("north", "北方", "string"),
    Column("west", "西方", "string"),
]


# xlsx 列名 → 源 JSON 键。只列名字不一致的。
FIELD_ALIAS = {
    "settlement.capital_county": "settlement.capitalXian",
    "settlement.county_per_prefecture": "settlement.xianPerJun",
    "settlement.xiang_per_county": "settlement.xiangPerXian",
    "settlement.cun_per_xiang": "settlement.cunPerXiang",
    "prefecture_names": "junNames",
    "capital_title": "capitalTitle",
    "star_title": "starTitle",
    "star_metrics": "starMetrics",
    "pop_peak": "popPeak",
    "metric_peak": "metricPeak",
    "army_boost": "armyBoost",
    "unit_q": "unitQ",
    "territory_weight": "territoryWeight",
    "pop_density": "popDensity",
}


def get_nested(row, path):
    """取字段值。

    优先按点号路径取嵌套值（{settlement:{jun:4}} → 4），
    取不到再按扁平键取（{"settlement.jun": 4}）。
    两种形态都可能出现：read_spec 会展开，config_writer 写出时是扁平的。
    """
    parts = path.split(".")
    cur = row
    for p in parts:
        if not isinstance(cur, dict):
            cur = None
            break
        cur = cur.get(p)
    if cur is not None:
        return cur
    # 回落：扁平键。
    return row.get(path, "")


def build_sheet(name, rows, columns):
    """按列定义把 dict 行转成列表行。列名与源键不一致时查 FIELD_ALIAS。"""
    data = []
    for r in rows:
        values = []
        for c in columns:
            key = FIELD_ALIAS.get(c.name, c.name)
            values.append(get_nested(r, key))
        data.append(values)
    return Sheet(name, columns, data)


def restore_action_extras():
    """补经验曲线与说明到 config/Action.xlsx。"""
    src = ROOT / "docs/角色/属性行动/输入/属性行动.json"
    target = ROOT / "config/Action.xlsx"
    if not src.exists() or not target.exists():
        print("跳过 Action 补充：文件不存在")
        return

    doc = json.loads(src.read_text(encoding="utf-8"))
    curve = doc.get("经验曲线") or {}
    notes = doc.get("说明") or []

    from read_spec import read_tables_from_xlsx

    tables = read_tables_from_xlsx(target)
    sheets = []

    # 现有 13 张表原样重建。列定义按现有字段名 + 类型推断。
    # 跳过所有变体：本脚本重复运行时会给同名 sheet 加序号（ExperienceCurve1/2/3），
    # 这里按前缀过滤，保证重建时只保留一份。
    REGENERATED_PREFIX = ("ExperienceCurve", "ActionNote")
    for name, rows in tables.items():
        if not rows or name.startswith(REGENERATED_PREFIX):
            continue
        fields = list(rows[0].keys())
        cols = [Column(f, f, infer_column_type(rows, f)) for f in fields]
        data = [[r.get(f, "") for f in fields] for r in rows]
        sheets.append(Sheet(name, cols, data))

    # 经验曲线：键值表。说明写进第 4 行注释列（不进数据）。
    curve_cols = [
        Column("key", "字段", "string", "经验曲线的字段名"),
        Column("value", "值", "string", "数值或公式"),
    ]
    curve_labels = {
        "规则": "每个基础属性单独一条经验条",
        "第一点需求": "从 0 点到 1 点需要的经验",
        "成长倍率": "每点递增的倍数",
        "取整": "计算结果如何取整",
        "公式": "下一点需求的计算方式",
        "说明": "设计意图",
    }
    curve_rows = [[k, v] for k, v in curve.items()]
    sheets.append(Sheet("ExperienceCurve", curve_cols, curve_rows))

    # 说明：段落表。
    note_cols = [
        Column("seq", "序号", "int", ""),
        Column("text", "段落", "string", "设计说明"),
    ]
    note_rows = [[i + 1, t] for i, t in enumerate(notes)]
    sheets.append(Sheet("ActionNote", note_cols, note_rows))

    write_workbook(target, sheets)
    print(
        f"✓ ExperienceCurve 与 ActionNote 已补入 config/Action.xlsx"
        f"（{len(curve_rows)} 个曲线字段，{len(note_rows)} 段说明）"
    )


def infer_column_type(rows, field):
    """按列值推断类型。"""
    vals = [r.get(field) for r in rows if r.get(field) not in (None, "")]
    if not vals:
        return "string"
    if all(isinstance(v, bool) for v in vals):
        return "bool"
    if all(isinstance(v, int) for v in vals):
        return "int"
    if all(isinstance(v, (int, float)) for v in vals):
        return "float"
    if any(isinstance(v, list) for v in vals):
        return "string[]"
    return "string"


def main():
    restore_world_globals()
    restore_action_extras()


if __name__ == "__main__":
    main()
