#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
建筑模块规范配置表生成器（BL-04 升版 · 6 张关系表）。

读取：
  - docs/设定/建筑/输入/buildings.json
  - docs/设定/资源/输入/resources.json（跨模块外键强校验）
  - docs/设定/职业/输入/professions.json（跨模块职业外键强校验）

输出规范五行表头 xlsx（6 张关系表）：
  docs/设定/建筑/产出/Building_规范.xlsx
    1. Building                      主表（125 座建筑基础属性、正负号、双轨维持类型与拆除返还率）
    2. Building_Cost                 子表（建造成本与递增系数，含 RESOURCE / BUILDING / PROFESSION）
    3. Building_Flow                 子表（每真实秒输入/输出流，含 DEFAULT/SWITCH 与 PRODUCTION/OPERATION/OUTPUT 双轨）
    4. Building_CollapseRule         子表（建筑坍塌三段缓冲保护规则：仅运作维持与缺编触发坍塌）
    5. Building_MilitaryPointUpgrade 子表（普通军事点 Lv.1~Lv.10 资源升级与驻兵人数上限）
    6. Building_StaffSlot            子表（建筑专岗职业与普通居民精确编制拆分，sum == population_cost）

用法：
  python3 docs/设定/建筑/工具/generate_building_xlsx.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

BUILDING_INPUT = Path(__file__).resolve().parent.parent / "输入" / "buildings.json"
RESOURCE_INPUT = ROOT / "docs" / "设定" / "资源" / "输入" / "resources.json"
PROFESSION_INPUT = ROOT / "docs" / "设定" / "职业" / "输入" / "professions.json"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "产出" / "Building_规范.xlsx"


def main() -> int:
    b_data = json.loads(BUILDING_INPUT.read_text(encoding="utf-8"))
    r_data = json.loads(RESOURCE_INPUT.read_text(encoding="utf-8"))
    p_data = json.loads(PROFESSION_INPUT.read_text(encoding="utf-8"))

    res_ids = {r["id"] for r in r_data.get("resources", [])}
    prof_ids = {p["id"] for p in p_data.get("professions", [])}
    buildings = b_data.get("buildings", [])
    collapse_rules = b_data.get("collapse_rules", [])
    mp_upgrades = b_data.get("military_point_upgrades", [])
    growth_caps = b_data.get("growth_tier_caps", {})
    default_refund = float(b_data.get("demolish_refund_ratio", 0.5))

    if not buildings:
        raise ValueError("buildings.json 中 buildings 为空")

    bld_ids = {b["id"] for b in buildings}
    if len(bld_ids) != len(buildings):
        raise ValueError("buildings.json 中存在重复的建筑 id")

    bld_rows = []
    cost_rows = []
    flow_rows = []
    staff_rows = []
    cost_seq = 1
    flow_seq = 1
    staff_seq = 1

    for b in buildings:
        bid = b["id"]
        tier = b["tier"]
        cap = growth_caps.get(tier)
        if cap is None:
            raise ValueError(f"建筑 {bid} 使用了未知递增档位 {tier}")

        upkeep_kind = b.get("upkeep_kind", "NONE")
        if upkeep_kind not in ("NONE", "PRODUCTION", "OPERATION"):
            raise ValueError(f"建筑 {bid} upkeep_kind 非法: {upkeep_kind}")

        pop_val = int(b["pop"])
        res_cost = int(b.get("resident_cost", pop_val))
        bld_rows.append([
            bid,
            b["name"],
            b["cat"],
            b["stage"],
            tier,
            pop_val,
            res_cost,
            int(b["power"]),
            float(b["pollution"]),
            int(b.get("grace_days", 0)),
            int(b.get("max_per_territory", 0)),
            bool(b.get("toggleable", True)),
            bool(b.get("defense", False)),
            upkeep_kind,
            float(b.get("demolish_refund_ratio", default_refund)),
            b.get("special", "") or None,
            b.get("desc", b["name"]),
        ])

        # 2. Building_Cost 子表：资源消耗
        for rk, first_amt in b.get("first_cost", {}).items():
            if rk not in res_ids:
                raise ValueError(f"建筑 {bid} first_cost 引用了不存在的资源 id: {rk}")
            growth_rate = float(b.get("growth", {}).get(rk, 1.0))
            if growth_rate > cap + 1e-9 or growth_rate < 1.0:
                raise ValueError(f"建筑 {bid} 资源 {rk} 递增系数 {growth_rate} 超出档位 {tier} 允许范围 [1.0, {cap}]")
            cost_rows.append([
                f"BC_{cost_seq:04d}",
                bid,
                "RESOURCE",
                rk,
                float(first_amt),
                growth_rate,
            ])
            cost_seq += 1

        # 前置消耗建筑（升级转化来源：A -> B）
        for pre_bid, pre_cnt in b.get("cost_buildings", {}).items():
            if pre_bid not in bld_ids:
                raise ValueError(f"建筑 {bid} cost_buildings 引用了不存在的建筑 id: {pre_bid}")
            cost_rows.append([
                f"BC_{cost_seq:04d}",
                bid,
                "BUILDING",
                pre_bid,
                float(pre_cnt),
                1.0,
            ])
            cost_seq += 1

        # 前置需求专用职业（与 Profession 表强外键校验 + 生成 Building_StaffSlot）
        prof_req = b.get("cost_professions", {})
        if prof_req:
            dedicated_sum = 0
            for prof_id, prof_cnt in prof_req.items():
                if prof_id not in prof_ids:
                    raise ValueError(f"建筑 {bid} cost_professions 引用了不存在的职业 id: {prof_id}")
                cnt_int = int(prof_cnt)
                dedicated_sum += cnt_int
                cost_rows.append([
                    f"BC_{cost_seq:04d}",
                    bid,
                    "PROFESSION",
                    prof_id,
                    float(cnt_int),
                    1.0,
                ])
                cost_seq += 1
                staff_rows.append([
                    f"BS_{staff_seq:04d}",
                    bid,
                    prof_id,
                    cnt_int,
                    True,
                    f"{b['name']}专用职业硬编制（缺编按到岗率降效，宽限满坍塌返还）",
                ])
                staff_seq += 1

            total_pop = int(b["pop"])
            if total_pop > 0:
                if dedicated_sum > total_pop:
                    raise ValueError(f"建筑 {bid} 专岗总人数 {dedicated_sum} 超过总占用人口 {total_pop}")
                rem_residents = total_pop - dedicated_sum
                if rem_residents > 0:
                    staff_rows.append([
                        f"BS_{staff_seq:04d}",
                        bid,
                        "resident",
                        rem_residents,
                        False,
                        f"{b['name']}配套普通居民岗位（总人口{total_pop} - 专岗{dedicated_sum}）",
                    ])
                    staff_seq += 1

        # 3. Building_Flow 子表：默认模式 IN / OUT（附带 PRODUCTION/OPERATION/OUTPUT 标识）
        for rk, amt in b.get("sec_in", {}).items():
            if rk not in res_ids:
                raise ValueError(f"建筑 {bid} sec_in 引用了不存在的资源 id: {rk}")
            flow_rows.append([
                f"BF_{flow_seq:04d}",
                bid,
                "DEFAULT",
                None,
                "IN",
                upkeep_kind if upkeep_kind in ("PRODUCTION", "OPERATION") else "OPERATION",
                rk,
                float(amt),
            ])
            flow_seq += 1

        for rk, amt in b.get("sec_out", {}).items():
            if rk not in res_ids:
                raise ValueError(f"建筑 {bid} sec_out 引用了不存在的资源 id: {rk}")
            flow_rows.append([
                f"BF_{flow_seq:04d}",
                bid,
                "DEFAULT",
                None,
                "OUT",
                "OUTPUT",
                rk,
                float(amt),
            ])
            flow_seq += 1

        # 开关模式 IN / OUT（所有提效开关投入均属 PRODUCTION 生产维持：缺料仅自动关开关，绝不坍塌）
        sw = b.get("switch_mode")
        if sw:
            sw_label = sw.get("label", "提效开关")
            for rk, amt in sw.get("sec_in", {}).items():
                if rk not in res_ids:
                    raise ValueError(f"建筑 {bid} switch_mode.sec_in 引用了不存在的资源 id: {rk}")
                flow_rows.append([
                    f"BF_{flow_seq:04d}",
                    bid,
                    "SWITCH",
                    sw_label,
                    "IN",
                    "PRODUCTION",
                    rk,
                    float(amt),
                ])
                flow_seq += 1
            for rk, amt in sw.get("sec_out", {}).items():
                if rk not in res_ids:
                    raise ValueError(f"建筑 {bid} switch_mode.sec_out 引用了不存在的资源 id: {rk}")
                flow_rows.append([
                    f"BF_{flow_seq:04d}",
                    bid,
                    "SWITCH",
                    sw_label,
                    "OUT",
                    "OUTPUT",
                    rk,
                    float(amt),
                ])
                flow_seq += 1

    # 4. Building_CollapseRule 子表
    cr_rows = [
        [
            cr["id"],
            int(cr["stage_order"]),
            cr["stage_name"],
            cr["trigger_condition"],
            int(cr["grace_days_normal"]),
            int(cr["grace_days_core"]),
            int(cr["collapse_count_per_cycle"]),
            cr["behavior"],
        ]
        for cr in collapse_rules
    ]

    # 5. Building_MilitaryPointUpgrade 子表
    mpu_rows = [
        [
            u["id"],
            int(u["level"]),
            int(u["garrison_capacity"]),
            int(u["cost_stone"]),
            int(u["cost_cement"]),
            int(u["cost_steel"]),
            int(u["cost_gold"]),
            u["desc"],
        ]
        for u in mp_upgrades
    ]

    sheets = [
        Sheet(
            name="Building",
            columns=[
                Column("id", "建筑编号", "string", "唯一英文标识", ["required", "unique"]),
                Column("name", "名称", "string", "中文显示名", ["required"]),
                Column("category", "分类", "string", "人口/食物/木材/矿物/民生/基础/商业/军事/科学&文化/工业/能源/奇观", ["required"]),
                Column("stage", "主要阶段", "string", "EARLY前期/MID中期/LATE后期", ["required", "set=EARLY,MID,LATE"]),
                Column("growth_tier", "递增档位", "string", "STACKABLE/MID_INDUSTRIAL/STRATEGIC/SOFT_CAP_STRATEGIC/WONDER_SOFT_CAP", ["required", "set=STACKABLE,MID_INDUSTRIAL,STRATEGIC,SOFT_CAP_STRATEGIC,WONDER_SOFT_CAP"]),
                Column("population_cost", "总人力规模", "int", "负数=增加x居民；正数=该座所需总人数（=所需居民数 + 各专用职业需要人数）", ["required"]),
                Column("resident_cost", "居民净需求", "int", "新规范核心列：负数=人口建筑增加x居民；正数=本座需占用x名居民（=总人力 - 专职数，如医学中心60-20-10=30）", ["required"]),
                Column("power_cost", "电力消耗W", "int", "1W=1单位，负数=发电，正数=耗电", ["required"]),
                Column("pollution_per_sec", "每秒污染物", "float", "每真实秒排放污染值", ["required"]),
                Column("grace_days", "坍塌宽限游戏日", "int", "0表示无持续运作维持，常规30日/核心60日", ["required"]),
                Column("max_per_territory", "单领地上限", "int", "0表示无上限，正数表示单三级领地建造上限", ["required"]),
                Column("is_toggleable", "是否可开关", "bool", "是否允许玩家在UI手动开启或关闭", ["required"]),
                Column("is_defense", "是否防建", "bool", "是否纳入部署-军事防建快捷管理区", ["required"]),
                Column("upkeep_kind", "默认维持类型", "string", "NONE无输入流/PRODUCTION生产维持(缺料停机不坍塌)/OPERATION运作维持(缺项走三段坍塌)", ["required", "set=NONE,PRODUCTION,OPERATION"]),
                Column("demolish_refund_ratio", "拆除返还比例", "float", "手动拆除第n座时按第n座资源造价的该比例向下取整返还（默认0.5）", ["required", "range=0-1"]),
                Column("special_effect", "特殊规则说明", "string?", "训练队列/效率加成/军事点/防空等补充规则", []),
                Column("description", "描述", "string", "建筑用途说明", ["required"]),
            ],
            rows=bld_rows,
        ),
        Sheet(
            name="Building_Cost",
            columns=[
                Column("id", "条目编号", "string", "唯一标识", ["required", "unique"]),
                Column("building_id", "所属建筑", "string", "关联Building.id", ["required", "ref=Building"]),
                Column("cost_kind", "消耗类型", "string", "RESOURCE资源/BUILDING前置建筑升级转化/PROFESSION前置职业", ["required", "set=RESOURCE,BUILDING,PROFESSION"]),
                Column("target_id", "目标标识", "string", "资源id、前置建筑id或职业id", ["required"]),
                Column("first_amount", "首座数量", "float", "建造第1座所需数量", ["required"]),
                Column("growth_rate", "递增系数", "float", "第n座=首座*growth_rate^(n-1)，1.0为固定", ["required"]),
            ],
            rows=cost_rows,
        ),
        Sheet(
            name="Building_Flow",
            columns=[
                Column("id", "流条目编号", "string", "唯一标识", ["required", "unique"]),
                Column("building_id", "所属建筑", "string", "关联Building.id", ["required", "ref=Building"]),
                Column("mode", "运行模式", "string", "DEFAULT默认模式/SWITCH提效开关模式", ["required", "set=DEFAULT,SWITCH"]),
                Column("switch_label", "开关名称", "string?", "SWITCH模式显示名", []),
                Column("direction", "流向", "string", "IN消耗/OUT产出", ["required", "set=IN,OUT"]),
                Column("upkeep_kind", "维持类型", "string", "PRODUCTION生产维持(缺料仅停机)/OPERATION运作维持(缺项走坍塌)/OUTPUT产出", ["required", "set=PRODUCTION,OPERATION,OUTPUT"]),
                Column("resource_id", "资源编号", "string", "对应Resource.id（跨表由生成器强校验）", ["required"]),
                Column("amount_per_sec", "每秒数量", "float", "按真实秒计量（1游戏日=2真实秒）", ["required"]),
            ],
            rows=flow_rows,
        ),
        Sheet(
            name="Building_CollapseRule",
            columns=[
                Column("id", "规则编号", "string", "唯一标识", ["required", "unique"]),
                Column("stage_order", "阶段序号", "int", "1停机降效/2宽限预警/3逐座坍塌并返还闲置编制", ["required", "range=1-3"]),
                Column("stage_name", "阶段名称", "string", "阶段中文名", ["required"]),
                Column("trigger_condition", "触发条件", "string", "进入该阶段的条件", ["required"]),
                Column("grace_days_normal", "常规宽限日", "int", "常规运作维持/缺编建筑宽限游戏日数", ["required"]),
                Column("grace_days_core", "核心宽限日", "int", "住宅区/别墅/核电/超算/对撞机等核心建筑宽限游戏日数", ["required"]),
                Column("collapse_count_per_cycle", "单周期坍塌座数", "int", "防雪崩限制：每次仅坍塌1座", ["required"]),
                Column("behavior", "处理行为", "string", "阶段执行规则说明", ["required"]),
            ],
            rows=cr_rows,
        ),
        Sheet(
            name="Building_MilitaryPointUpgrade",
            columns=[
                Column("id", "等级编号", "string", "唯一标识", ["required", "unique"]),
                Column("level", "军事点等级", "int", "普通军事点等级（1=建成初始，2~10消耗资源升级）", ["required", "unique", "range=1-20"]),
                Column("garrison_capacity", "驻兵人数上限", "int", "该军事点可进驻的最大士兵人数（含伤员）", ["required", "range=1-100000"]),
                Column("cost_stone", "升级消耗石头", "int", "由上一级升至本级所需石头（Lv.1为0）", ["required"]),
                Column("cost_cement", "升级消耗水泥", "int", "由上一级升至本级所需水泥（Lv.1为0）", ["required"]),
                Column("cost_steel", "升级消耗钢", "int", "由上一级升至本级所需钢（Lv.1为0）", ["required"]),
                Column("cost_gold", "升级消耗黄金", "int", "由上一级升至本级所需黄金（Lv.1为0）", ["required"]),
                Column("description", "等级说明", "string", "升级效果与待校准说明", ["required"]),
            ],
            rows=mpu_rows,
        ),
        Sheet(
            name="Building_StaffSlot",
            columns=[
                Column("id", "编制编号", "string", "唯一标识", ["required", "unique"]),
                Column("building_id", "所属建筑", "string", "关联Building.id", ["required", "ref=Building"]),
                Column("profession_id", "职业编号", "string", "关联Profession.id（如general_doctor/specialist_doctor/medical_expert/sailor/resident）", ["required"]),
                Column("required_count", "单座所需人数", "int", "每座建筑所需该职业的岗位人数（总和等于population_cost）", ["required", "range=1-1000"]),
                Column("is_dedicated", "是否硬专岗", "bool", "true=必须指定职业(含兼容职业)，false=普通居民岗位", ["required"]),
                Column("note", "编制说明", "string", "岗位归属与缺编降效说明", ["required"]),
            ],
            rows=staff_rows,
        ),
    ]

    write_workbook(str(OUTPUT_PATH), sheets)
    print(
        f"已生成规范建筑表: {OUTPUT_PATH.relative_to(ROOT)}"
        f"（Building={len(bld_rows)}, Cost={len(cost_rows)}, Flow={len(flow_rows)}, "
        f"CollapseRule={len(cr_rows)}, MPUpgrade={len(mpu_rows)}, StaffSlot={len(staff_rows)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
