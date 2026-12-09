# -*- coding: utf-8 -*-
"""读规范 xlsx，返回 {表名: [行 dict]}。

给业务校验脚本用（新世界的校验脚本放在 `docs/设定/<模块>/工具/` 下，
由各模块自己维护；公共库保持通用）。
与 TypeScript 版适配器的口径一致：五行表头、跳过 # 前缀、
字段名走映射表、嵌套点号展开。

为什么用 Python 另写一份而不调 TS：
  校验脚本是独立的、一次性运行的，走 node 需要编译+启动开销，
  直接 openpyxl 读几百行足够快。
"""
import json
import re
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[3]

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
KNOWN_TYPES = {
    "int", "long", "float", "double", "bool",
    "string", "text", "datetime", "enum", "struct",
}


def load_maps():
    """读 sheet 映射与字段映射。"""
    base = ROOT / "tools" / "config" / "config"
    sheet_map = {}
    field_map = {}
    sm_path = base / "sheet-map.json"
    fm_path = base / "field-map.json"
    if sm_path.exists():
        raw = json.loads(sm_path.read_text(encoding="utf-8"))
        for key, value in raw.items():
            if key.startswith("_"):
                continue
            if isinstance(value, str):
                sheet_map[key] = {"table": value, "fields": {}}
            elif isinstance(value, dict):
                sheet_map[key] = {
                    "table": value.get("表名", key),
                    "fields": value.get("字段", {}),
                }
    if fm_path.exists():
        field_map = json.loads(fm_path.read_text(encoding="utf-8"))
    return sheet_map, field_map


def detect_layout(rows):
    """判定五行表头还是单行表头。"""
    if len(rows) < 2:
        return "single"
    second = [str(v).strip() if v is not None else "" for v in rows[1]]
    third = [str(v).strip() if v is not None else "" for v in rows[2]] if len(rows) > 2 else []

    second_filled = [v for v in second if v]
    second_ok = (
        len(second_filled) >= max(2, len(second) * 0.5)
        and all(IDENTIFIER.match(v) for v in second_filled)
    )

    third_filled = [v for v in third if v]
    third_ok = (
        len(third_filled) >= max(2, len(third) * 0.5)
        and all(v.split("#")[0].rstrip("[]?") in KNOWN_TYPES for v in third_filled)
    )
    return "five" if second_ok and third_ok else "single"


def infer_type(values):
    """按列样本值推断类型。"""
    vals = [v for v in values if v is not None and v != ""]
    if not vals:
        return "string"
    if all(isinstance(v, int) for v in vals):
        return "int"
    if all(isinstance(v, (int, float)) for v in vals):
        return "float"
    if all(isinstance(v, bool) for v in vals):
        return "bool"
    return "string"


def read_tables_from_xlsx(path):
    """读一个 xlsx，返回 {表名: [行 dict]}。"""
    sheet_map, field_map = load_maps()
    workbook = load_workbook(path, data_only=True, read_only=True)
    out = {}
    try:
        for sheet_name in workbook.sheetnames:
            if sheet_name.startswith(("#", "_")):
                continue
            sheet = workbook[sheet_name]
            rows = list(sheet.iter_rows(values_only=True))
            if len(rows) < 2:
                continue

            layout = detect_layout(rows)
            if layout == "five":
                label_row, name_row, type_row, comment_row = rows[0], rows[1], rows[2], rows[3]
                data_rows = rows[4:]
            else:
                label_row = name_row = rows[0]
                type_row = [None] * len(rows[0])
                comment_row = [None] * len(rows[0])
                data_rows = rows[1:]

            width = max(len(name_row), len(type_row))
            columns = []
            for col in range(width):
                raw_name = str(name_row[col]).strip() if col < len(name_row) and name_row[col] else ""
                raw_type = str(type_row[col]).strip() if col < len(type_row) and type_row[col] else ""
                if not raw_name and not raw_type:
                    continue
                entry = sheet_map.get(sheet_name, {})
                mapped = entry.get("fields", {}).get(raw_name) or field_map.get(raw_name)
                if not mapped:
                    mapped = raw_name if IDENTIFIER.match(raw_name) else f"field_{col + 1}"
                if not raw_type:
                    sample = [r[col] for r in data_rows[:30] if col < len(r)]
                    raw_type = infer_type(sample)
                columns.append((mapped, raw_type.split("#")[0].strip()))

            table_name = sheet_map.get(sheet_name, {}).get("table", sheet_name)
            records = []
            for row in data_rows:
                if not row or all(v is None or v == "" for v in row):
                    continue
                first = str(row[0]).strip() if row[0] is not None else ""
                if first.startswith("#"):
                    continue
                record = {}
                for i, (fname, ftype) in enumerate(columns):
                    value = row[i] if i < len(row) else None
                    record[fname] = convert(value, ftype)
                records.append(record)
            out[table_name] = records
    finally:
        workbook.close()
    return out


def convert(value, ftype):
    """按类型转换单元格值。转不了返回原值，不抛异常。"""
    if value is None or value == "":
        return ""
    if ftype.endswith("[]"):
        text = str(value)
        return [x.strip() for x in text.split("|") if x.strip()]
    if ftype in ("int", "long"):
        try:
            return int(value)
        except (ValueError, TypeError):
            return value
    if ftype in ("float", "double"):
        try:
            return float(value)
        except (ValueError, TypeError):
            return value
    if ftype == "bool":
        text = str(value).strip().lower()
        return text in ("true", "1", "是", "yes")
    return value
