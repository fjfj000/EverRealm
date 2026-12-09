# -*- coding: utf-8 -*-
"""一次性脚本：把「跑步」「负重」从技能改为行动。

背景：
  这两条是纯身体练习，练一遍只得到经验，没有「学会之后长期生效的加成」。
  按技能表的定义它们不该在里面，应归行动表的修身类。

  药浴已经在行动表里（A022），所以只需补跑步与负重两条。
  技能表里对应的三条（K002 跑步 / K006 药浴 / K008 负重）已另行删除。

注意：
  openpyxl 直接 save 到原路径偶尔 segfault，
  所以先写临时文件，再拷回去。

用法：
    python3 docs/角色/技能/工具/把练习类技能改为行动.py
"""
import shutil
import sys
import tempfile
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[4]
BOOK = ROOT / "config/Action.xlsx"

# 插到 A018（奔袭）之后，与同为「移动类练习」的行动相邻。
INSERT_AFTER = "A018"

# 列顺序：id, category, stage, name, focus, cost, restriction,
#         failure, gain, gain_note, is_player_controlled, unlock_mode, source, comment
NEW_ROWS = [
    [
        "A096", "修身", "S0", "跑步", "个人", "时间",
        "没有身份门槛。人在地面可跑的地方。",
        "重伤、被囚、人在船上都不能跑。饿着跑只减不增。跑太猛可能拉伤，拉伤则这次经验不给。",
        "敏捷经验",
        "完成一次 +10 敏捷。与奔袭同量，但奔袭是它的上位：消耗更多，给得更集中。",
        "否", "随时", "补全",
        "纯练习动作，不进技能表。原为技能 K002，按「练习归行动」的口径改为行动。",
    ],
    [
        "A097", "修身", "S0", "负重", "个人", "时间",
        "没有身份门槛。有可负重的物什。",
        "重伤时不能负重。负重过量会伤腰，这次不给经验。",
        "力量经验",
        "完成一次 +10 力量。",
        "否", "随时", "补全",
        "纯练习动作，不进技能表。原为技能 K008。耐力是派生属性，基础属性里没有它，"
        "所以经验并进力量（力量本来就产耐力）。",
    ],
]


def main():
    if not BOOK.exists():
        raise FileNotFoundError(f"缺少配置表：{BOOK}")

    workbook = openpyxl.load_workbook(str(BOOK))
    if "Action" not in workbook.sheetnames:
        raise ValueError("Action.xlsx 里没有 Action sheet")
    sheet = workbook["Action"]

    # 幂等：已经存在就不重复插入
    existing = {sheet.cell(r, 1).value for r in range(5, sheet.max_row + 1)}
    if any(row[0] in existing for row in NEW_ROWS):
        print("这两条行动已经存在，跳过")
        return

    target = None
    for r in range(5, sheet.max_row + 1):
        if sheet.cell(r, 1).value == INSERT_AFTER:
            target = r
            break
    if target is None:
        raise ValueError(f"没找到锚点行 {INSERT_AFTER}")

    sheet.insert_rows(target + 1, amount=len(NEW_ROWS))
    for i, row in enumerate(NEW_ROWS):
        for c, value in enumerate(row, start=1):
            sheet.cell(target + 1 + i, c, value)

    # 先存临时文件再替换：openpyxl 直接覆盖原文件偶发 segfault。
    tmp = Path(tempfile.gettempdir()) / "Action_with_move_actions.xlsx"
    workbook.save(str(tmp))
    shutil.copyfile(tmp, BOOK)
    tmp.unlink(missing_ok=True)

    print(f"已把 {len(NEW_ROWS)} 条行动插入到 {INSERT_AFTER} 之后")
    for row in NEW_ROWS:
        print(f"  {row[0]} {row[3]} → {row[8]}")


if __name__ == "__main__":
    sys.exit(main())
