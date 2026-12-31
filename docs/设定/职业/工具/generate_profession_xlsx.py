#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
人口生命周期与民用职业模块规范配置表生成器（BL-04）。

读取：
  - docs/设定/职业/输入/professions.json
  - docs/设定/资源/输入/resources.json（外键强校验）
  - docs/设定/建筑/输入/buildings.json（外键强校验）

输出规范五行表头 xlsx（5 张关系表）：
  docs/设定/职业/产出/Profession_规范.xlsx
    1. Profession_Param        人口/拆除/缺编宽限/双轨维持核心参数（18项）
    2. Profession              15项民用职业主表（含高→低结算序与日转化%/天数双字段）
    3. Profession_Upkeep       职业特色多资源每日维持表
    4. Profession_TrainingCost 单人培养生产维持总成本表
    5. Profession_SlotBinding  1人对1岗精确替换与硬编制绑定表
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

PROF_INPUT = Path(__file__).resolve().parent.parent / "输入" / "professions.json"
RES_INPUT = ROOT / "docs" / "设定" / "资源" / "输入" / "resources.json"
BLD_INPUT = ROOT / "docs" / "设定" / "建筑" / "输入" / "buildings.json"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "产出" / "Profession_规范.xlsx"


def main() -> int:
    p_data = json.loads(PROF_INPUT.read_text(encoding="utf-8"))
    r_data = json.loads(RES_INPUT.read_text(encoding="utf-8"))
    b_data = json.loads(BLD_INPUT.read_text(encoding="utf-8"))

    res_ids = {r["id"] for r in r_data["resources"]}
    bld_ids = {b["id"] for b in b_data["buildings"]}
    prof_ids = {p["id"] for p in p_data["professions"]}

    if "carpenter" in prof_ids:
        raise ValueError("已删除的木匠职业 carpenter 不得再出现在 professions.json")

    param_rows = [
        [p["id"], p["group"], float(p["value"]), p["unit"], p["desc"]]
        for p in p_data["params"]
    ]

    prof_rows = []
    for p in p_data["professions"]:
        tb = p["train_building_id"]
        if tb and tb not in bld_ids:
            raise ValueError(f"职业 {p['id']} 的 train_building_id={tb} 不存在")
        er = p["effect_resource_id"]
        if er and er not in res_ids:
            raise ValueError(f"职业 {p['id']} 的 effect_resource_id={er} 不存在")
        pre = p["prereq_profession_id"]
        if pre and pre not in prof_ids:
            raise ValueError(f"职业 {p['id']} 的 prereq_profession_id={pre} 不存在")
        comp = p["compatible_profession_id"]
        if comp and comp not in prof_ids:
            raise ValueError(f"职业 {p['id']} 的 compatible_profession_id={comp} 不存在")

        prof_rows.append([
            p["id"],
            p["name"],
            p["category"],
            int(p["tier"]),
            int(p["settlement_rank"]),
            pre or None,
            p["unlock_condition"],
            tb or None,
            float(p["daily_progress_pct"]),
            int(p["train_game_days"]),
            p["effect_mode"],
            er or None,
            float(p["effect_value"]),
            float(p["effect_cap"]),
            comp or None,
            p["description"],
        ])

    upkeep_rows = []
    for u in p_data["upkeeps"]:
        if u["profession_id"] not in prof_ids:
            raise ValueError(f"upkeep {u['id']} 引用未知职业 {u['profession_id']}")
        if u["resource_id"] not in res_ids:
            raise ValueError(f"upkeep {u['id']} 引用未知资源 {u['resource_id']}")
        upkeep_rows.append([
            u["id"],
            u["profession_id"],
            u["resource_id"],
            float(u["daily_amount"]),
            u["note"],
        ])

    train_rows = []
    for t in p_data["training_costs"]:
        if t["profession_id"] not in prof_ids:
            raise ValueError(f"training_cost {t['id']} 引用未知职业 {t['profession_id']}")
        if t["resource_id"] not in res_ids:
            raise ValueError(f"training_cost {t['id']} 引用未知资源 {t['resource_id']}")
        train_rows.append([
            t["id"],
            t["profession_id"],
            t["resource_id"],
            float(t["total_amount"]),
            t["note"],
        ])

    slot_rows = []
    for s in p_data["slot_bindings"]:
        if s["profession_id"] not in prof_ids:
            raise ValueError(f"slot_binding {s['id']} 引用未知职业 {s['profession_id']}")
        if s["building_id"] not in bld_ids:
            raise ValueError(f"slot_binding {s['id']} 引用未知建筑 {s['building_id']}")
        slot_rows.append([
            s["id"],
            s["profession_id"],
            s["building_id"],
            s["binding_kind"],
            float(s["efficiency_mult"]),
            int(s["priority"]),
            s["note"],
        ])

    sheets = [
        Sheet(
            name="Profession_Param",
            columns=[
                Column("id", "参数键", "string", "全局唯一参数ID", ["required", "unique"]),
                Column("group_name", "所属分组", "string", "规则子域分组", ["required"]),
                Column("value", "参数数值", "float", "数值配置", ["required"]),
                Column("unit", "单位", "string", "量纲说明", ["required"]),
                Column("description", "规则说明", "string", "策划与程序口径说明", ["required"]),
            ],
            rows=param_rows,
        ),
        Sheet(
            name="Profession",
            columns=[
                Column("id", "职业编号", "string", "唯一英文ID", ["required", "unique"]),
                Column("name", "职业名称", "string", "中文名", ["required"]),
                Column("category", "职业分类", "string", "CIVIL_BASE/AGRI/FOREST/MARITIME/MEDICAL/INDUSTRY/SCIENCE/FAITH", ["required"]),
                Column("tier", "职业阶次", "int", "1~4阶", ["required", "range=1-4"]),
                Column("settlement_rank", "日耗结算序", "int", "高阶→低阶结算序号（越大越先扣减）", ["required", "unique", "range=1-99"]),
                Column("prereq_profession_id", "前置职业", "string?", "进阶培养需消耗的现役前置职业ID", []),
                Column("unlock_condition", "解锁条件", "string", "前置科技/政策/建筑标识", ["required"]),
                Column("train_building_id", "培养建筑", "string?", "提供训练队列的建筑ID（居民为空）", []),
                Column("daily_progress_pct", "每日转化率%", "float", "策划友好写法：每游戏日转化百分比（如0.5表示0.5%/日）", ["required", "range=0-100"]),
                Column("train_game_days", "单人培养游戏日", "int", "程序驱动确定性天数=ceil(100/daily_progress_pct)", ["required", "range=0-10000"]),
                Column("effect_mode", "生效模式", "string", "BASE_GROUP/SLOT_REPLACE/REQUIRED_SLOT/DIRECT_OUTPUT/TERRITORY_AURA", ["required", "set=BASE_GROUP,SLOT_REPLACE,REQUIRED_SLOT,DIRECT_OUTPUT,TERRITORY_AURA"]),
                Column("effect_resource_id", "产出资源", "string?", "DIRECT_OUTPUT时的产出资源ID", []),
                Column("effect_value", "效果数值", "float", "倍率(SLOT_REPLACE) / 每真实秒产速(DIRECT_OUTPUT) / 单人光环(TERRITORY_AURA)", ["required"]),
                Column("effect_cap", "领地效果上限", "float", "0表示无上限；光环类为单领地封顶值", ["required"]),
                Column("compatible_profession_id", "向下兼容职业", "string?", "可兼任的硬编制职业ID（如渔民兼容水手）", []),
                Column("description", "职业说明", "string", "完整规则说明", ["required"]),
            ],
            rows=prof_rows,
        ),
        Sheet(
            name="Profession_Upkeep",
            columns=[
                Column("id", "记录编号", "string", "唯一主键", ["required", "unique"]),
                Column("profession_id", "职业编号", "string", "外键引用 Profession.id", ["required", "ref=Profession"]),
                Column("resource_id", "维持资源", "string", "外键引用 Resource.id", ["required"]),
                Column("daily_amount", "每日消耗量", "float", "每名该职业每游戏日刚性维持消耗", ["required", "range=0-1000"]),
                Column("note", "说明", "string", "特色消耗来源说明", ["required"]),
            ],
            rows=upkeep_rows,
        ),
        Sheet(
            name="Profession_TrainingCost",
            columns=[
                Column("id", "记录编号", "string", "唯一主键", ["required", "unique"]),
                Column("profession_id", "职业编号", "string", "外键引用 Profession.id", ["required", "ref=Profession"]),
                Column("resource_id", "培养资源", "string", "外键引用 Resource.id", ["required"]),
                Column("total_amount", "单人总消耗", "float", "单人完整培养周期总资源消耗（归属生产维持，缺料暂停不坍塌）", ["required", "range=0-1000000"]),
                Column("note", "说明", "string", "培养消耗说明", ["required"]),
            ],
            rows=train_rows,
        ),
        Sheet(
            name="Profession_SlotBinding",
            columns=[
                Column("id", "绑定编号", "string", "唯一主键", ["required", "unique"]),
                Column("profession_id", "职业编号", "string", "外键引用 Profession.id", ["required", "ref=Profession"]),
                Column("building_id", "目标建筑", "string", "外键引用 Building.id", ["required"]),
                Column("binding_kind", "绑定类型", "string", "SLOT_REPLACE(1人1岗提效) / REQUIRED_SLOT(硬编制)", ["required", "set=SLOT_REPLACE,REQUIRED_SLOT"]),
                Column("efficiency_mult", "单岗倍率", "float", "该职业占据1岗时的效率倍率", ["required", "range=1-10"]),
                Column("priority", "替换优先级", "int", "同建筑多职业自动匹配顺序（大者优先覆盖）", ["required", "range=1-10"]),
                Column("note", "说明", "string", "单领地1人1岗精确绑定说明", ["required"]),
            ],
            rows=slot_rows,
        ),
    ]

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_workbook(str(OUTPUT_PATH), sheets)
    print(
        f"已生成规范职业表: {OUTPUT_PATH.relative_to(ROOT)}"
        f"（Param={len(param_rows)}, Profession={len(prof_rows)}, Upkeep={len(upkeep_rows)}, "
        f"TrainingCost={len(train_rows)}, SlotBinding={len(slot_rows)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
