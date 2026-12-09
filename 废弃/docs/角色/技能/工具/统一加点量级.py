# -*- coding: utf-8 -*-
"""一次性脚本：统一 AttributePoint 的每点产出量级。

背景：
  原表里每点基础属性产出差异极大——力量给攻击 +1，敏捷却只给闪避 +0.1。
  这导致技能加成无法用同一把尺子定价：闪避 +4 相当于攻击 +40 的价值。

  本脚本把「单来源属性」统一为每点产出 1，「双来源属性」每点各出 0.5
  （两个来源合计仍是 1）。这样程度刻度（微弱 1 到巨量 25）
  就是唯一的定价轴，技能表里的属性权重表可以退休。

不改哪些：
  移速、攻速、攻击、体力、悟性、上天眷顾 本来就是 1，不动。
  威严 与魅力 同级，一起提到 1。

用法：
    python3 docs/角色/技能/工具/统一加点量级.py
"""
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[4]
BOOK = ROOT / "config/Action.xlsx"

# 新的每点加成。设计口径：单来源 = 1，双来源各 0.5。
NEW_BONUS = {
    "力量": "攻击+1，体力+1，自愈+1，耐力+0.5，防御+0.5",
    "敏捷": "防御+0.5，耐力+0.5，移速+1，攻速+1，闪避+1，命中+1",
    "智力": "悟性+1，专注+1，顿悟+1",
    "情商": "魅力+1，威严+1",
    "幸运": "上天眷顾+1",
}

NEW_COMMENT = {
    "力量": "本版统一量级：单来源属性每点 +1，双来源属性（耐力、防御）每点各 +0.5，合计仍为 1。",
    "敏捷": "本版统一量级。闪避、命中由 0.1/0.2 提到 1，与移速攻速同级，技能加成才能用同一把尺子。",
    "智力": "本版统一量级。专注、顿悟由 0.2/0.1 提到 1。",
    "情商": "本版统一量级。魅力由 0.5 提到 1。",
    "幸运": "不变，本来就是 1。",
}


def main():
    if not BOOK.exists():
        raise FileNotFoundError(f"缺少配置表：{BOOK}")

    workbook = openpyxl.load_workbook(str(BOOK))
    if "AttributePoint" not in workbook.sheetnames:
        raise ValueError("Action.xlsx 里没有 AttributePoint sheet")

    sheet = workbook["AttributePoint"]
    # 五行表头：第 5 行起才是数据
    updated = []
    for row in sheet.iter_rows(min_row=5, max_row=sheet.max_row):
        key = row[0].value
        if key in NEW_BONUS:
            row[2].value = NEW_BONUS[key]
            row[3].value = NEW_COMMENT[key]
            updated.append(key)

    missing = set(NEW_BONUS) - set(updated)
    if missing:
        raise ValueError(f"这些属性没找到：{sorted(missing)}")

    workbook.save(str(BOOK))
    print(f"已更新 {BOOK.relative_to(ROOT)}：{', '.join(updated)}")
    for key in updated:
        print(f"  {key}：{NEW_BONUS[key]}")


if __name__ == "__main__":
    sys.exit(main())
