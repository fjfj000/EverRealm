# -*- coding: utf-8 -*-
"""从 xlsx 还原生成器需要的 dict 结构。

生成器（generate_regions / 生成_npc）原本读手写 JSON，
现在统一从 config/*.xlsx 读，保证「改了 xlsx 生成器就跟着变」。

为什么用适配层而不是改生成器内部：
  生成器的算法逻辑依赖固定的嵌套结构（如 countries[].settlement.jun）。
  适配层负责「xlsx 的扁平字段 → 算法要的嵌套 dict」，
  生成器主体一行不用动，风险最小。

映射关系：
  config/World.xlsx    Country 表    → 国家特征.json 的 countries 数组
                       WorldConfig  → 顶层标量
                       Bloc         → blocs 对象
  config/Military.xlsx Militarization / WarState → 兵役与国势.json
  config/NobleValues.xlsx → 数值库.json
  config/Noble.xlsx    → 领主与家族.json
"""
import sys
from pathlib import Path

# 本文件在 docs/country/行政区域/工具/ 下，项目根是 parents[4]。
_HERE = Path(__file__).resolve()
PROJECT_ROOT = _HERE.parents[4]
sys.path.insert(0, str(PROJECT_ROOT / "tools" / "config" / "lib"))

from read_spec import read_tables_from_xlsx  # noqa: E402

# 扁平字段名 → 嵌套路径。点号表示层级。
COUNTRY_FIELD_MAP = {
    "id": "id",
    "name": "name",
    "bloc": "bloc",
    "direction": "direction",
    "trait": "trait",
    "territory_weight": "territoryWeight",
    "militarization": "militarization",
    "forts": "forts",
    "settlement.jun": "settlement.jun",
    "settlement.capital_county": "settlement.capitalXian",
    "settlement.county_per_prefecture": "settlement.xianPerJun",
    "settlement.xiang_per_county": "settlement.xiangPerXian",
    "settlement.cun_per_xiang": "settlement.cunPerXiang",
    "pop_density": "popDensity",
    "wealth": "wealth",
    "grain": "grain",
    "culture": "culture",
    "make": "make",
    "defense": "defense",
    "build": "build",
    "politics": "politics",
    "tech": "tech",
    "herd": "herd",
    "hero": "hero",
    "terrains": "terrains",
    "prefecture_names": "junNames",
    "capital_title": "capitalTitle",
    "star_title": "starTitle",
    "star_metrics": "starMetrics",
    "pop_peak": "popPeak",
    "metric_peak": "metricPeak",
    "army_boost": "armyBoost",
    "unit_q": "unitQ",
}


def get_nested(source, path):
    """取字段值。

    两种形态都可能：
      嵌套  {settlement: {jun: 4}}
      扁平  {"settlement.jun": 4}
    read_spec 展开后是嵌套，config_writer 写出的是扁平列名，两边都要认。
    """
    # 先试扁平键。
    if path in source:
        return source[path]
    # 再按点号路径取嵌套。
    parts = path.split(".")
    cur = source
    for p in parts:
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def set_nested(target, path, value):
    """按点号路径写嵌套 dict。"""
    parts = path.split(".")
    cur = target
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = value


def load_world_config(xlsx_path):
    """读 config/World.xlsx，还原成 国家特征.json 的形状。"""
    tables = read_tables_from_xlsx(xlsx_path)

    spec = {"version": 3}
    # 全局参数（kv 表）
    for row in tables.get("WorldConfig", []):
        key = row.get("key")
        if key:
            # 驼峰化：total_area_km2 → totalAreaKm2
            camel = to_camel(str(key))
            spec[camel] = row.get("value")

    # blocs（单例）
    blocs = tables.get("Bloc") or []
    if blocs:
        b = blocs[0]
        spec["blocs"] = {
            "南方": b.get("south", ""),
            "中原": b.get("central", ""),
            "东方": b.get("east", ""),
            "北方": b.get("north", ""),
            "西方": b.get("west", ""),
        }

    # countries
    # 这些字段是数组。xlsx 里存的是竖线分隔串，要还原成数组。
    ARRAY_FIELDS = {"unitQ", "terrains", "starMetrics", "junNames"}

    countries = []
    for row in tables.get("Country", []):
        item = {}
        for flat, nested in COUNTRY_FIELD_MAP.items():
            # read_spec 已把点号字段展开成嵌套结构，这里按路径取。
            value = get_nested(row, flat)
            if value is None:
                continue
            # 数组字段还原。read_spec 可能给出字符串或列表，两种都处理。
            if nested in ARRAY_FIELDS:
                if isinstance(value, str):
                    parts = [p.strip() for p in value.split("|") if p.strip()]
                elif isinstance(value, list):
                    parts = [str(p).strip() for p in value if str(p).strip()]
                else:
                    parts = []
                if nested == "unitQ":
                    # 兵种强度是纯数字。
                    value = [int(p) for p in parts if p.lstrip("-").isdigit()]
                else:
                    value = parts
            set_nested(item, nested, value)
        countries.append(item)
    spec["countries"] = countries
    return spec


def to_camel(snake):
    """snake_case → camelCase。"""
    parts = snake.split("_")
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


def load_military(xlsx_path):
    """读 config/Military.xlsx，还原成 兵役与国势.json 的形状。"""
    tables = read_tables_from_xlsx(xlsx_path)
    militarization = []
    for row in tables.get("Militarization", []):
        militarization.append({
            "id": row.get("id", ""),
            "name": row.get("name", ""),
            "standing": row.get("standing", 0),
            "summary": row.get("summary", ""),
        })
    states = []
    for row in tables.get("WarState", []):
        states.append({
            "id": row.get("id", ""),
            "name": row.get("name", ""),
            "levy": row.get("levy", 0),
            "summary": row.get("summary", ""),
        })
    return {"version": 2, "militarization": militarization, "states": states}


def load_noble_values(xlsx_path):
    """读 config/NobleValues.xlsx，还原成 数值库.json 的形状。

    注意：read_spec 已按 field-map 把字段名翻成英文，
    所以这里按英文键取，再转回生成器期望的中文键。
    """
    tables = read_tables_from_xlsx(xlsx_path)
    doc = {"version": 1}

    # 五维区间
    rows = tables.get("StatRange", [])
    if rows:
        doc["五维区间"] = [
            {
                "职位": pick(r, "id", "position", "position_total"),
                "力量": parse_range(r.get("strength")),
                "敏捷": parse_range(r.get("agility")),
                "智力": parse_range(r.get("intelligence")),
                "情商": parse_range(r.get("charisma")),
                "幸运": parse_range(r.get("luck")),
                "说明": r.get("comment", ""),
            }
            for r in rows
        ]

    # 忠诚野心能力
    rows = tables.get("CoreRange", [])
    if rows:
        doc["忠诚野心能力"] = [
            {
                "职位": pick(r, "id", "position", "position_total"),
                "忠诚": parse_range(r.get("loyalty")),
                "野心": parse_range(r.get("ambition")),
                "能力": parse_range(r.get("ability")),
                "说明": r.get("comment", ""),
            }
            for r in rows
        ]

    # 年龄
    rows = tables.get("AgeRange", [])
    if rows:
        doc["年龄"] = [
            {"职位": pick(r, "id", "position", "position_total"), "区间": parse_range(r.get("range")), "说明": r.get("comment", "")}
            for r in rows
        ]

    # 部曲基准
    rows = tables.get("RetinueBase", [])
    if rows:
        doc["部曲基准"] = [
            {"职位": pick(r, "id", "position", "position_total"), "比例": to_float(r.get("ratio")), "说明": r.get("comment", "")}
            for r in rows
        ]

    # 平民修正
    rows = tables.get("CommonerModifier", [])
    if rows:
        doc["平民修正"] = [
            {"项": pick(r, "id", "label"), "值": r.get("value", ""), "说明": r.get("comment", "")}
            for r in rows
        ]

    # 国家人格偏置
    rows = tables.get("BlocPersonaBias", [])
    if rows:
        doc["国家人格偏置"] = [
            {
                "方位": pick(r, "id", "bloc"),
                "偏好": parse_list(r.get("preferences")),
                "说明": r.get("comment", ""),
            }
            for r in rows
        ]

    # 家族数
    rows = tables.get("BlocFamilyCount", [])
    if rows:
        doc["家族数"] = [
            {
                "国家": pick(r, "id", "country"),
                "家族数": to_int(r.get("family_count")),
                "构成": parse_list(r.get("composition")),
            }
            for r in rows
        ]

    # 生成参数
    rows = tables.get("GenerationParam", [])
    if rows:
        doc["生成参数"] = [
            {"项": pick(r, "id", "label"), "值": r.get("value", ""), "说明": r.get("comment", "")}
            for r in rows
        ]

    # 字典：group → [值]
    # SurnamePool 现在放的是「单字姓」，用于家族名兜底。
    for table_name, json_key in (
        ("SurnamePool", "姓氏库"),
        ("MaleNamePool", "名库"),
        ("FemaleNamePool", "女性名库"),
        ("FamilyNamePool", "家族名库"),
    ):
        rows = tables.get(table_name, [])
        grouped = {}
        for r in rows:
            group = r.get("group")
            value = r.get("value")
            if group and value:
                grouped.setdefault(group, []).append(value)
        if grouped:
            doc[json_key] = grouped

    # 人格权重：group → {人格: 权重}
    rows = tables.get("PersonaWeight", [])
    if rows:
        grouped = {}
        for r in rows:
            group = r.get("position_total") or r.get("group")
            k = r.get("key")
            v = to_int(r.get("weight"))
            if group and k:
                grouped.setdefault(group, {})[k] = v
        doc["人格权重"] = [
            {"职位": pos, "权重": weights} for pos, weights in grouped.items()
        ]

    # 家族倾向：id → {属性: 权重}
    rows = tables.get("FamilyTendency", [])
    if rows:
        grouped = {}
        for r in rows:
            tid = pick(r, "id", "tendency")
            k = r.get("key")
            v = to_float(r.get("weight"))
            if tid and k:
                grouped.setdefault(tid, {})[k] = v
        doc["家族倾向"] = [
            {"倾向": name, "权重": weights, "说明": ""}
            for name, weights in grouped.items()
        ]

    return doc


def pick(row, *keys, default=""):
    """按顺序取第一个存在的键。字段名可能被映射成多种（id / position / position_total）。"""
    for k in keys:
        if k in row and row[k] not in (None, ""):
            return row[k]
    return default


def parse_range(value):
    """把「32|68」或 [32,68] 还原成 [32, 68]。"""
    if isinstance(value, list):
        parts = [str(v).strip() for v in value]
    elif isinstance(value, str):
        parts = [p.strip() for p in value.split("|") if p.strip()]
    else:
        return [0, 0]
    nums = []
    for p in parts:
        try:
            nums.append(int(float(p)))
        except (ValueError, TypeError):
            pass
    return nums if len(nums) == 2 else [0, 0]


def parse_list(value):
    """把「甲|乙」或 [甲,乙] 还原成 [甲, 乙]。"""
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        return [p.strip() for p in value.split("|") if p.strip()]
    return []


def to_int(value, default=0):
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return default


def to_float(value, default=0.0):
    try:
        return float(value)
    except (ValueError, TypeError):
        return default
