# -*- coding: utf-8 -*-
"""生成器写规范 xlsx 的公共库。

各功能模块的生成器（区划、NPC、兵种…）都 import 这里，
保证产出的 xlsx 能被 tools/config 的导表工具直接采纳。

规范（与 docs/导表方案.md 一致）：
  第 1 行 中文显示名
  第 2 行 英文字段名（小写下划线）
  第 3 行 类型（int / float / bool / string / text，数组加 []）
  第 4 行 注释
  第 5 行起 数据

用法：

    from config_writer import Column, write_workbook

    write_workbook("config/Region.xlsx", [
        Sheet(
            name="Prefecture",
            columns=[
                Column("id", "编号", "string", "唯一标识"),
                Column("country", "国家", "string", "所属国家"),
                Column("population", "人口", "int", "常住人口"),
            ],
            rows=[
                ["G1.1", "G1 青岚", 7245000],
                ["G1.2", "G1 青岚", 6912000],
            ],
        ),
    ])
"""
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

# 合法字段名：小写字母开头，只含小写字母、数字、下划线。
# 允许点号分段表示嵌套（如 settlement.jun），与 TS 侧 IDENTIFIER 一致。
FIELD_NAME = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*$")

# 合法类型名。
BASE_TYPES = {
    "int", "long", "float", "double", "bool",
    "string", "text", "datetime", "enum", "struct",
}

HEADER_FILL = PatternFill("solid", fgColor="28333E")
NAME_FILL = PatternFill("solid", fgColor="EAF2FB")
TYPE_FILL = PatternFill("solid", fgColor="F4F6F8")
COMMENT_FILL = PatternFill("solid", fgColor="FFFFFF")

FONT_NAME = "微软雅黑"


@dataclass
class Column:
    """一列的定义。"""

    name: str
    label: str
    type: str = "string"
    comment: str = ""
    # 校验声明，如 "required" "unique" "ref=Building" "range=1-100"
    validators: List[str] = field(default_factory=list)

    def type_decl(self) -> str:
        """拼出第 3 行的完整类型声明，含校验器。"""
        parts = [self.type]
        parts.extend(self.validators)
        return "#".join(parts)


@dataclass
class Sheet:
    """一张表。"""

    name: str
    columns: List[Column]
    rows: Sequence[Sequence]
    # single 表：sheet 名以 _Global 结尾，且只有一行
    mode: str = "list"


def validate_sheet(sheet: Sheet) -> List[str]:
    """检查一张表是否符合规范。返回错误列表，空表示通过。"""
    errors = []
    if not sheet.name or len(sheet.name) > 31:
        errors.append(f"sheet 名不合法：{sheet.name!r}（须非空且不超过 31 字符）")
    if not sheet.columns:
        errors.append(f"{sheet.name}：没有任何列")
        return errors

    seen = set()
    for col in sheet.columns:
        if not FIELD_NAME.match(col.name):
            errors.append(
                f"{sheet.name}.{col.name}：字段名不合法。"
                "须小写字母开头，只含小写字母、数字、下划线"
            )
        if col.name in seen:
            errors.append(f"{sheet.name}.{col.name}：字段名重复")
        seen.add(col.name)

        base = col.type.rstrip("[]?")
        if base not in BASE_TYPES:
            errors.append(f"{sheet.name}.{col.name}：类型不合法 {col.type!r}")

    for i, row in enumerate(sheet.rows, start=1):
        if len(row) != len(sheet.columns):
            errors.append(
                f"{sheet.name} 第 {i} 行：有 {len(row)} 个值，但定义了 {len(sheet.columns)} 列"
                f"（首个值：{str(row[0])[:20] if row else '空'}）"
            )
    return errors


def write_workbook(path: str, sheets: Iterable[Sheet]) -> None:
    """写一个规范的 xlsx。有问题直接抛异常，不产出半成品。"""
    sheet_list = list(sheets)
    errors = []
    for sheet in sheet_list:
        errors.extend(validate_sheet(sheet))
    if errors:
        raise ValueError("表格不符合规范：\n  " + "\n  ".join(errors))

    workbook = Workbook()
    workbook.remove(workbook.active)

    for sheet in sheet_list:
        write_sheet(workbook, sheet)

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(target)


def write_sheet(workbook: Workbook, spec: Sheet) -> None:
    """写一张 sheet：五行表头 + 数据。"""
    name = spec.name
    if spec.mode == "single" and not name.endswith("_Global"):
        name = name + "_Global"
    sheet = workbook.create_sheet(name[:31])

    # 第 1 行：中文显示名
    for i, col in enumerate(spec.columns, start=1):
        cell = sheet.cell(1, i, col.label)
        cell.font = Font(bold=True, color="FFFFFF", name=FONT_NAME, size=10)
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # 第 2 行：英文字段名
    for i, col in enumerate(spec.columns, start=1):
        cell = sheet.cell(2, i, col.name)
        cell.font = Font(bold=True, color="1F4E79", name=FONT_NAME, size=10)
        cell.fill = NAME_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # 第 3 行：类型
    for i, col in enumerate(spec.columns, start=1):
        cell = sheet.cell(3, i, col.type_decl())
        cell.font = Font(italic=True, color="7F7F7F", name=FONT_NAME, size=9)
        cell.fill = TYPE_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # 第 4 行：注释
    for i, col in enumerate(spec.columns, start=1):
        cell = sheet.cell(4, i, col.comment)
        cell.font = Font(name=FONT_NAME, size=9, color="7F7F7F")
        cell.alignment = Alignment(wrap_text=True, vertical="center")

    # 第 5 行起：数据
    for r, row in enumerate(spec.rows, start=5):
        for c, value in enumerate(row, start=1):
            sheet.cell(r, c, to_cell(value))

    # 布局：冻结表头与首列，按内容估列宽。
    sheet.freeze_panes = "B5"
    for i, col in enumerate(spec.columns, start=1):
        width = max(len(col.label or "") * 2, len(col.name), 10)
        sheet.column_dimensions[chr(64 + i) if i <= 26 else "A"].width = min(width, 30)
    sheet.row_dimensions[4].height = 28


def to_cell(value):
    """Python 值转单元格内容。数组用竖线分隔，与导表工具约定一致。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return "|".join(str(v) for v in value)
    return str(value)
