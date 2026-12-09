# -*- coding: utf-8 -*-
"""五方十国兵种与国家特性 → config/Troop.xlsx（规范 xlsx）。

旧版是散在 md 里的表格，没有字段名与类型。这里转成五行表头的 xlsx：
  第1行 中文显示名
  第2行 英文字段名
  第3行 类型
  第4行 注释
  第5行起 数据

数据源仍是 docs/country/五方十国兵种与国家特性设计方案.md，
解析其中的「兵种强度源数据」与「兵种清单」两张表。
"""
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "docs/country/五方十国兵种与国家特性设计方案.md"
OUTPUT = ROOT / "config/Troop.xlsx"

HEADER_FILL = PatternFill("solid", fgColor="28333E")
TYPE_FILL = PatternFill("solid", fgColor="F4F6F8")


def read_markdown() -> str:
    return SOURCE.read_text(encoding="utf-8")


def parse_tables(text: str) -> list:
    """解析 markdown 里的所有表格。

    不按标题切分：一个标题下可能有多张表，按标题切会互相覆盖。
    改为按「连续的 | 行」分块，每块是一张表。
    返回 [行列表, ...]，行是原始 markdown 文本。
    """
    tables = []
    buffer = []
    for line in text.split("\n"):
        if line.strip().startswith("|"):
            buffer.append(line.strip())
            continue
        if buffer:
            tables.append(buffer)
            buffer = []
    if buffer:
        tables.append(buffer)
    return tables


def split_row(line: str) -> list:
    """拆 markdown 表格行，去掉首尾竖线。"""
    cells = line.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def is_separator(line: str) -> bool:
    return bool(re.fullmatch(r"\|[\s\-:|]+\|?", line.strip()))


def find_strength_table(tables: list):
    """找「各国基础兵种强度源数据」那张表：首列是国家、且有 B1..B12 列。"""
    for rows in tables:
        if not rows:
            continue
        header = split_row(rows[0])
        if header and header[0] == "国家" and any(h.startswith("B1") for h in header):
            return header, [split_row(r) for r in rows[1:] if not is_separator(r)]
    return None, None


def find_unit_table(tables: list):
    """找「兵种清单」那张表：编号/名称/归属/阶/原型/继承基础，且编号以 B 开头。"""
    for rows in tables:
        if not rows:
            continue
        header = split_row(rows[0])
        if header[:4] == ["编号", "名称", "归属", "阶"]:
            data = [split_row(r) for r in rows[1:] if not is_separator(r)]
            if data and data[0][0].startswith("B"):
                return header, data
    return None, None


UNIT_NAMES = {
    "B1": "平民民兵", "B2": "地主民兵", "B3": "轻步兵", "B4": "重步兵",
    "B5": "枪兵", "B6": "轻骑兵", "B7": "重骑兵", "B8": "特殊骑兵",
    "B9": "步弓兵", "B10": "骑射手", "B11": "步投", "B12": "骑投",
}


def build_strength_sheet(workbook, header, rows):
    """兵种强度：每国一行，B1..B12 + 合计。"""
    sheet = workbook.create_sheet("兵种强度")

    # 从表头解析出列定义：国家 / B1..B12 / 合计
    cols = []
    for cell in header:
        if cell == "国家":
            cols.append(("country", "国家", "string", "国家编号与名称"))
            continue
        m = re.match(r"^(B\d+)\s*(.*)$", cell)
        if m:
            code = m.group(1).lower()
            label = cell
            cols.append((code, label, "int", f"{code.upper()} 的强度 Q 值"))
            continue
        if cell == "合计":
            cols.append(("total", "合计", "int", "B3–B12 合计，不含民兵"))

    write_header(sheet, cols)

    for r, row in enumerate(rows, start=5):
        for c, (field, label, typ, _) in enumerate(cols, start=1):
            if field == "country":
                sheet.cell(r, c, row[0])
                continue
            # 按表头顺序取对应位置的原始值
            idx = header.index(label) if label in header else -1
            value = row[idx] if 0 <= idx < len(row) else ""
            if typ == "int":
                try:
                    value = int(value)
                except (ValueError, TypeError):
                    pass
            sheet.cell(r, c, value)

    finish_sheet(sheet, len(cols))


def build_unit_sheet(workbook, header, rows):
    """兵种清单：B1..B44，含归属、阶、原型。"""
    sheet = workbook.create_sheet("兵种清单")
    cols = [
        ("id", "编号", "string", "B1–B44"),
        ("name", "名称", "string", "兵种名"),
        ("owner", "归属", "string", "全 / G1..G10"),
        ("tier", "阶", "string", "民兵 / 普通 / 辅助 / 特色 / 精英"),
        ("prototype", "原型", "string", "归入的九类原型"),
        ("base_ref", "继承基础", "string", "见兵种强度表"),
    ]
    write_header(sheet, cols)

    for r, row in enumerate(rows, start=5):
        for c, (field, _, _, _) in enumerate(cols, start=1):
            sheet.cell(r, c, row[c - 1] if c - 1 < len(row) else "")

    finish_sheet(sheet, len(cols))


def write_header(sheet, cols):
    label_fill = HEADER_FILL
    for i, (field, label, typ, comment) in enumerate(cols, start=1):
        cell = sheet.cell(1, i, label)
        cell.font = Font(bold=True, color="FFFFFF", name="微软雅黑", size=10)
        cell.fill = label_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        # 第 2 行：字段名
        name_cell = sheet.cell(2, i, field)
        name_cell.font = Font(bold=True, color="1F4E79", name="微软雅黑", size=10)
        # 第 3 行：类型
        type_cell = sheet.cell(3, i, typ)
        type_cell.font = Font(italic=True, color="7F7F7F", name="微软雅黑", size=10)
        type_cell.fill = TYPE_FILL
        # 第 4 行：注释
        sheet.cell(4, i, comment)


def finish_sheet(sheet, col_count):
    sheet.freeze_panes = "B5"
    for i in range(1, col_count + 1):
        sheet.column_dimensions[chr(64 + i) if i <= 26 else "A"].width = 14
    sheet.column_dimensions["A"].width = 16


def main():
    text = read_markdown()
    tables = parse_tables(text)

    strength_header, strength_rows = find_strength_table(tables)
    unit_header, unit_rows = find_unit_table(tables)

    if not strength_header:
        raise SystemExit("没找到兵种强度表")
    print(f"兵种强度：{len(strength_rows)} 行，{len(strength_header)} 列")
    if unit_header:
        print(f"兵种清单：{len(unit_rows)} 行，{len(unit_header)} 列")

    workbook = Workbook()
    workbook.remove(workbook.active)
    build_strength_sheet(workbook, strength_header, strength_rows)
    if unit_header:
        build_unit_sheet(workbook, unit_header, unit_rows)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(OUTPUT)
    print(f"已写出 {OUTPUT}")


if __name__ == "__main__":
    main()
