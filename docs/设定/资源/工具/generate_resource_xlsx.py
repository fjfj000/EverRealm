#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
资源模块规范配置表生成器。

读取 docs/设定/资源/输入/resources.json，校验字段完整性后，
调用 tools/config/lib/config_writer.py 输出规范五行表头：
  docs/设定/资源/产出/Resource_规范.xlsx

用法：
  python3 docs/设定/资源/工具/generate_resource_xlsx.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

INPUT_PATH = Path(__file__).resolve().parent.parent / "输入" / "resources.json"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "产出" / "Resource_规范.xlsx"

VALID_DOMAINS = {"INVENTORY", "REALTIME", "STRATEGIC"}
VALID_STAGES = {"EARLY", "MID", "LATE"}


def main() -> int:
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    items = data.get("resources", [])
    if not items:
        raise ValueError("resources.json 中 resources 为空")

    seen_ids: set[str] = set()
    rows = []
    for item in items:
        rid = item["id"]
        if rid in seen_ids:
            raise ValueError(f"资源 id 重复: {rid}")
        seen_ids.add(rid)
        if item["domain"] not in VALID_DOMAINS:
            raise ValueError(f"资源 {rid} domain 非法: {item['domain']}")
        if item["stage"] not in VALID_STAGES:
            raise ValueError(f"资源 {rid} stage 非法: {item['stage']}")

        rows.append([
            rid,
            item["name"],
            item["domain"],
            int(item["level"]),
            item["stage"],
            item["acquire"],
            int(item["trade_tier"]),
            list(item.get("sinks", [])),
            item.get("recipe_note", "") or None,
            item["desc"],
        ])

    sheet = Sheet(
        name="Resource",
        columns=[
            Column("id", "资源编号", "string", "唯一英文标识", ["required", "unique"]),
            Column("name", "名称", "string", "中文显示名", ["required"]),
            Column("domain", "资源域", "string", "INVENTORY库存/REALTIME实时/STRATEGIC战略", ["required", "set=INVENTORY,REALTIME,STRATEGIC"]),
            Column("level", "稀有等级", "int", "0实时量，1-5表示资源珍稀与解锁层级", ["required", "range=0-5"]),
            Column("stage", "主要阶段", "string", "EARLY前期/MID中期/LATE后期", ["required", "set=EARLY,MID,LATE"]),
            Column("acquire_mode", "获取方式", "string", "采集/生产/合成/交易等说明", ["required"]),
            Column("trade_tier", "贸易流通等级", "int", "0不可贸易，1-4对应市集/市场/贸易站/展览中心", ["required", "range=0-4"]),
            Column("sink_tags", "消耗出口标签", "string[]", "竖线分隔的主要消耗去向", []),
            Column("recipe_note", "合成配方说明", "string?", "策划阅读用配方摘要，精确配方以Building_Flow为准", []),
            Column("description", "描述", "string", "资源用途与规则说明", ["required"]),
        ],
        rows=rows,
    )

    write_workbook(str(OUTPUT_PATH), [sheet])
    print(f"已生成规范资源表: {OUTPUT_PATH.relative_to(ROOT)}（共 {len(rows)} 项资源）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
