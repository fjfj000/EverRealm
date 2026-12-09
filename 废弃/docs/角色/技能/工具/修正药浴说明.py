# -*- coding: utf-8 -*-
"""一次性脚本：更新药浴行动的说明文字。

药浴原本既是行动（A022，给经验）又是技能（K006，给常量）。
按「纯练习归行动」的口径，技能那条已删除，只剩行动。
原说明里「技能药浴另加体力常量」这句话已经不成立，需要改掉。

用法：
    python3 docs/角色/技能/工具/修正药浴说明.py
"""
import shutil
import sys
import tempfile
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[4]
BOOK = ROOT / "config/Action.xlsx"

TARGET_ID = "A022"
NEW_COMMENT = "纯练习动作，不进技能表。原为技能 K006，按「练习归行动」的口径只保留行动。原表写速度经验，并入敏捷。"


def main():
    if not BOOK.exists():
        raise FileNotFoundError(f"缺少配置表：{BOOK}")

    workbook = openpyxl.load_workbook(str(BOOK))
    sheet = workbook["Action"]

    updated = False
    for r in range(5, sheet.max_row + 1):
        if sheet.cell(r, 1).value == TARGET_ID:
            # comment 是第 14 列
            sheet.cell(r, 14, NEW_COMMENT)
            updated = True
            break
    if not updated:
        raise ValueError(f"没找到行动 {TARGET_ID}")

    # openpyxl 直接覆盖原文件偶发 segfault，先写临时文件再替换。
    tmp = Path(tempfile.gettempdir()) / "Action_comment_fix.xlsx"
    workbook.save(str(tmp))
    shutil.copyfile(tmp, BOOK)
    tmp.unlink(missing_ok=True)

    print(f"已更新 {TARGET_ID} 的说明")


if __name__ == "__main__":
    sys.exit(main())
