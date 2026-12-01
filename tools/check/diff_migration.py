# -*- coding: utf-8 -*-
"""对比旧 JSON 与新的 xlsx，找出迁移中丢失的内容。

迁移是从「手写 JSON」转到「规范 xlsx」，容易漏掉非表格式的数据：
说明段落、全局参数、单例配置等。

用法：
    python3 tools/check/diff_migration.py
    python3 tools/check/diff_migration.py --json docs/xxx.json --xlsx config/Xxx.xlsx

输出三类：
    丢失  旧 JSON 有，新 xlsx 没有（需要补）
    转换  两边都有但形态变了（需确认是否可接受）
    新增  xlsx 有但 JSON 没有（通常是好事）
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

# 迁移时被有意丢弃的顶层键（纯元信息，不进数据表）。
INTENTIONAL_DROP = {
    "version", "title", "note", "口径", "_说明", "_字段",
    # 「表」是表的容器，内容已逐表比对，不该算丢失。
    "表",
    # 「表顺序」只决定 sheet 顺序，xlsx 的 sheet 顺序已承担这个角色。
    "表顺序",
}

# 这些「待定」类内容属于设计备忘，不是运行时数据，迁移时有意不进 xlsx。
INTENTIONAL_TABLES = {"待定"}

# 旧 JSON → 新 xlsx 的对照。source 是人工配置，由旧 JSON 迁来。
PAIRS = [
    ("docs/角色/属性行动/输入/属性行动.json", "config/Action.xlsx", "属性行动"),
    ("docs/country/建筑/输入/建筑.json", "config/Building.xlsx", "建筑"),
    ("docs/country/建筑/输入/财政.json", "config/Fiscal.xlsx", "财政"),
    ("docs/角色/NPC/输入/领主与家族.json", "config/Noble.xlsx", "领主与家族"),
    ("docs/角色/NPC/输入/数值库.json", "config/NobleValues.xlsx", "数值库"),
    ("docs/country/行政区域/特征/国家特征.json", "config/World.xlsx", "国家特征"),
    ("docs/country/行政区域/特征/兵役与国势.json", "config/Military.xlsx", "兵役与国势"),
]


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_xlsx(path):
    from read_spec import read_tables_from_xlsx
    return read_tables_from_xlsx(path)


def json_tables(doc):
    """从旧 JSON 里抽出「表的集合」。

    两种形态：
      A. {"表": {"行动": {"列": [...], "行": [...]}}}
      B. 顶层每个键是对象数组
    """
    tables = {}
    inner = doc.get("表")
    if isinstance(inner, dict):
        for name, value in inner.items():
            if isinstance(value, dict) and isinstance(value.get("行"), list):
                tables[name] = value["行"]
        return tables
    for name, value in doc.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            tables[name] = value
    return tables


def json_scalars(doc):
    """顶层标量与非表对象。这些是容易漏的部分。"""
    out = {}
    for key, value in doc.items():
        if key in INTENTIONAL_DROP:
            continue
        if isinstance(value, list) and value and isinstance(value[0], dict):
            continue  # 这是表，已单独处理
        if isinstance(value, dict) and isinstance(value.get("行"), list):
            continue  # 表的描述
        out[key] = value
    return out


def compare(json_path, xlsx_path, label):
    """返回 (missing, converted, added)。"""
    doc = load_json(ROOT / json_path)
    tables = load_xlsx(ROOT / xlsx_path)

    jt = json_tables(doc)
    xt = set(tables.keys())

    missing = []
    converted = []
    added = []

    # 1. 表级别：旧 JSON 的表在新 xlsx 里找不到。
    #    表名可能被翻成英文，所以按「行数 + 首列值」判断是否是同一张表。
    for name, rows in jt.items():
        if name in xt:
            continue
        # 找行数相同、首字段值集合重合度高的表
        matched = None
        # 旧表的「主键列」值集合。用于在新表里找同一批数据。
        first_values = {str(list(r.values())[0]) for r in rows[:20] if r}
        for cand, crows in tables.items():
            if not crows:
                continue
            if len(crows) < len(rows):
                continue  # 新表行数不能少于旧表（除非真丢了）
            # 新表任意列的值里包含旧表主键值的，算同一批数据。
            cand_values = set()
            for r in crows[:80]:
                for v in r.values():
                    cand_values.add(str(v))
            overlap = first_values & cand_values
            if len(overlap) >= max(1, len(first_values) // 2):
                matched = cand
                break
        if name in INTENTIONAL_TABLES:
            converted.append(f"表「{name}」有意不迁移（设计备忘）")
            continue
        if matched:
            old_n, new_n = len(rows), len(tables[matched])
            if old_n == new_n:
                converted.append(f"表「{name}」→「{matched}」（同名同量）")
            else:
                converted.append(
                    f"表「{name}」{old_n} 行 →「{matched}」{new_n} 行（展开为纵向表）"
                )
        else:
            missing.append(f"表「{name}」{len(rows)} 行，新 xlsx 里找不到对应表")

    # 2. 顶层标量与非表对象：这是最容易漏的。
    scalars = json_scalars(doc)
    # 收集 xlsx 里所有单元格值（限前 50 行），用于判断字典是否已展开。
    all_cell_values = set()
    for rows in tables.values():
        for r in rows:
            for v in r.values():
                # 数值统一去掉 .0 再比，避免 9600000 vs 9600000.0 的假差异。
                text = str(v)
                all_cell_values.add(text)
                try:
                    num = float(text)
                    all_cell_values.add(str(int(num)) if num == int(num) else str(num))
                except (ValueError, TypeError):
                    pass
    # 也收集表名：字典可能整块变成一张 sheet（如 Currency / Bloc）。
    table_names = set(tables.keys())

    for key, value in scalars.items():
        if isinstance(value, dict):
            # 情况 A：整块变成一个 sheet（如 币值 → Currency）。
            flat_values = set()
            for v in value.values():
                if isinstance(v, (str, int, float, bool)):
                    flat_values.add(str(v))
                elif isinstance(v, list):
                    flat_values.update(str(x) for x in v)
            hit = len(flat_values & all_cell_values)
            if hit >= max(1, len(flat_values) // 2):
                converted.append(f"对象「{key}」→ 已展开为 sheet（{hit}/{len(flat_values)} 个值命中）")
                continue
            # 情况 B：键变成某列的值（纵向展开）。
            if set(value.keys()) & all_cell_values:
                converted.append(f"对象「{key}」→ 已展开为纵向行")
                continue
            size = len(value)
            missing.append(f"对象「{key}」（{size} 个字段）：未迁移")
        elif isinstance(value, list):
            hit = sum(1 for item in value if str(item) in all_cell_values)
            if hit >= max(1, len(value) // 2):
                converted.append(f"列表「{key}」→ 已拆成行（{hit}/{len(value)} 项命中）")
                continue
            missing.append(f"列表「{key}」（{len(value)} 项）：未迁移")
        else:
            # 标量可能被搬进 key/value 表。值出现过就算迁移了。
            if str(value) in all_cell_values:
                converted.append(f"标量「{key}」→ 已进 key/value 表")
                continue
            missing.append(f"标量「{key}」= {str(value)[:40]}：未迁移")

    # 3. xlsx 多出来的表。
    jt_names = set(jt.keys())
    for name in xt:
        if name not in jt_names:
            added.append(name)

    return missing, converted, added, len(jt), len(xt)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    parser.add_argument("--xlsx")
    args = parser.parse_args()

    pairs = PAIRS
    if args.json and args.xlsx:
        pairs = [(args.json, args.xlsx, Path(args.json).stem)]

    total_missing = 0
    total_converted = 0

    for json_path, xlsx_path, label in pairs:
        jp = ROOT / json_path
        xp = ROOT / xlsx_path
        if not jp.exists() or not xp.exists():
            print(f"跳过 {label}：文件不存在")
            continue

        missing, converted, added, jn, xn = compare(json_path, xlsx_path, label)
        total_missing += len(missing)
        total_converted += len(converted)

        status = "✗" if missing else "✓"
        print(f"{status} {label}：旧 {jn} 表 → 新 {xn} 表")
        if missing:
            for m in missing:
                print(f"    丢失 {m}")
        if converted:
            for c in converted[:3]:
                print(f"    改名 {c}")
            if len(converted) > 3:
                print(f"    改名 …… 另有 {len(converted) - 3} 处")
        if added:
            print(f"    新增 {', '.join(added)}")
        print()

    print(f"合计：丢失 {total_missing} 项，改名 {total_converted} 处")
    return 1 if total_missing else 0


if __name__ == "__main__":
    sys.exit(main())
