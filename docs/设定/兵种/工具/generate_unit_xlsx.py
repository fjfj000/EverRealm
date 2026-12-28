#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
兵种与军官培养模块规范配置表生成器。

读取 docs/设定/兵种/输入/units.json，调用 tools/config/lib/config_writer.py
输出 7 张规范五行表头关系表：
  docs/设定/兵种/产出/Unit_规范.xlsx
    1. Unit           12 兵种基础战斗与培养主表（含零弹药民兵与潘洲遗迹车大炮）
    2. Unit_Hate      8 战斗兵种仇恨目标权重表
    3. Unit_Counter   命中后克制倍率表
    4. Unit_Training  纵向培养成本与日常维持消耗表（TRAIN_COST / DAILY_UPKEEP）
    5. Unit_Rank      4 档士兵精锐军阶（列兵/士官/上士/军士长）倍率与经验阈值
    6. Officer_Rank   10 级军官（少尉~上将）三级领地编制限额、三段消耗、被动加成与独立伤亡率
    7. Officer_Skill  军官战斗技能卡表（被动 + 手动有 CD，兼容自动/手动统一命令流）

用法：
  python3 docs/设定/兵种/工具/generate_unit_xlsx.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

INPUT_PATH = Path(__file__).resolve().parent.parent / "输入" / "units.json"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "产出" / "Unit_规范.xlsx"


def main() -> int:
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    # 1. Unit 主表
    unit_rows = [
        [
            u["id"], u["name"], u["category"], u["training_building_id"],
            u["prerequisite_unit_id"] or None, u["unlock_tech_id"] or None, u["unlock_trait_id"] or None,
            bool(u["can_rank_up"]), int(u["max_rank_tier"]),
            float(u["attack"]), int(u["attack_interval_rounds"]), float(u["max_hp"]), float(u["ammo_per_round"]),
            float(u["battlefield_capacity"]), float(u["damage_taken_mult"]), float(u["power_score"]), bool(u["morale_immune"]), float(u["survival_rate"]),
            int(u["train_pop"]), int(u["train_real_sec"]), u["desc"],
        ]
        for u in data["units"]
    ]

    # 2. Unit_Hate
    hate_rows = []
    hseq = 1
    for h in data["hate_matrix"]:
        for tgt, w in h["weights"].items():
            hate_rows.append([f"UH_{hseq:03d}", h["attacker"], tgt, float(w)])
            hseq += 1

    # 3. Unit_Counter
    counter_rows = [
        [c["id"], c["attacker_id"], c["target_id"], float(c["multiplier"]), c["desc"]]
        for c in data["counter_matrix"]
    ]

    # 4. Unit_Training（纵向训练成本与日常维持）
    tr_rows = []
    tseq = 1
    for u in data["units"]:
        for rk, amt in u["train_cost"].items():
            tr_rows.append([f"UT_{tseq:03d}", u["id"], "TRAIN_COST", rk, float(amt)])
            tseq += 1
        for rk, amt in u["daily_upkeep"].items():
            tr_rows.append([f"UT_{tseq:03d}", u["id"], "DAILY_UPKEEP", rk, float(amt)])
            tseq += 1

    # 5. Unit_Rank
    rank_rows = [
        [
            r["id"], int(r["rank_tier"]), r["name"], r["legacy_mapping"],
            float(r["attack_mult"]), float(r["hp_mult"]), float(r["survival_bonus"]), float(r["daily_upkeep_mult"]),
            int(r["exp_to_next"]), r["unlock_tech_id"] or None, r["desc"],
        ]
        for r in data["soldier_ranks"]
    ]

    # 6. Officer_Rank
    off_rows = [
        [
            o["id"], int(o["level"]), o["name"], o["quota_tier"], int(o["territory_quota_limit"]),
            int(o["active_skill_slots"]), float(o["daily_food"]), float(o["daily_gold"]),
            float(o["morale_bonus"]), float(o["hit_bonus"]), float(o["logistics_bonus"]),
            float(o["defeat_death_rate"]), float(o["annihilation_death_rate"]), int(o["exp_to_next"]), o["desc"],
        ]
        for o in data["officer_ranks"]
    ]

    # 7. Officer_Skill（5大流派 × 15张首版军官技能卡初稿）
    sk_rows = [
        [
            s["id"], s["tree"], s["name"], s["skill_type"], s["min_quota_tier"],
            int(s["cooldown_ticks"]), int(s["duration_ticks"]), s["effect_key"], float(s["effect_value"]),
            bool(s["consumes_real_resource"]), s["ai_trigger"], s["desc"],
        ]
        for s in data["officer_skills"]
    ]

    sheets = [
        Sheet(
            name="Unit",
            columns=[
                Column("id", "兵种编号", "string", "唯一英文标识", ["required", "unique"]),
                Column("name", "兵种名称", "string", "统一中文名", ["required"]),
                Column("category", "兵种类别", "string", "COMBAT战斗/AUXILIARY辅助", ["required", "set=COMBAT,AUXILIARY"]),
                Column("training_building_id", "培养建筑", "string", "关联Building.id（barracks/tactical_camp/ordnance_factory/tech_arsenal）", ["required"]),
                Column("prerequisite_unit_id", "前置转职兵种", "string?", "为空表示闲置居民直训；非空支持现役转职或居民一键连训", []),
                Column("unlock_tech_id", "前置科技", "string?", "需势力解锁的科技编号", []),
                Column("unlock_trait_id", "前置领地特色", "string?", "如潘洲府遗迹TR_P_PZ_3", []),
                Column("can_rank_up", "是否可升军阶", "bool", "民兵与战争机器为false", ["required"]),
                Column("max_rank_tier", "最高军阶", "int", "0~3（0列兵/1士官/2上士/3军士长）", ["required", "range=0-3"]),
                Column("attack", "基础攻击", "float", "辅助兵种为0", ["required"]),
                Column("attack_interval_rounds", "攻击轮次间隔", "int", "0表示不参与普通攻击", ["required"]),
                Column("max_hp", "基础最大血量", "float", "所有兵种必须>0", ["required"]),
                Column("ammo_per_round", "每轮弹药消耗", "float", "民兵与辅助为0", ["required"]),
                Column("battlefield_capacity", "战场占用容量", "float", "容量点数", ["required"]),
                Column("damage_taken_mult", "承伤倍率", "float", "必须>0", ["required"]),
                Column("power_score", "基准战力分", "float", "出征评定用静态等效战力分（由sqrt(DPS*EHP)派生，特化/辅助按实战校准，防克制套利）", ["required"]),
                Column("is_morale_immune", "是否免疫士气", "bool", "战争机器为true", ["required"]),
                Column("survival_rate", "基础伤员生存率", "float", "阵亡候选转伤员概率[0,1]", ["required", "range=0-1"]),
                Column("train_pop", "消耗人口/乘员", "int", "每单位占用人数（纯无人机械体如机械狗/侦察无人机为0）", ["required", "range=0-20"]),
                Column("train_real_sec", "基础训练耗时(真实秒)", "int", "单单位基础训练秒数", ["required", "range=1-3600"]),
                Column("description", "兵种定位说明", "string", "策划与UI展示文案", ["required"]),
            ],
            rows=unit_rows,
        ),
        Sheet(
            name="Unit_Hate",
            columns=[
                Column("id", "条目编号", "string", "唯一标识", ["required", "unique"]),
                Column("attacker_id", "攻击兵种", "string", "关联Unit.id", ["required", "ref=Unit"]),
                Column("target_group", "目标兵种组", "string", "Unit.id或auxiliary", ["required"]),
                Column("hate_weight", "仇恨偏好权重", "float", "仅影响目标分配，非伤害倍率", ["required"]),
            ],
            rows=hate_rows,
        ),
        Sheet(
            name="Unit_Counter",
            columns=[
                Column("id", "克制编号", "string", "唯一标识", ["required", "unique"]),
                Column("attacker_id", "攻击兵种", "string", "关联Unit.id", ["required", "ref=Unit"]),
                Column("target_id", "命中目标", "string", "Unit.id或FIXED_DEFENSE固定防建", ["required"]),
                Column("counter_multiplier", "克制倍率", "float", "仅命中后应用", ["required"]),
                Column("description", "说明", "string", "克制说明", ["required"]),
            ],
            rows=counter_rows,
        ),
        Sheet(
            name="Unit_Training",
            columns=[
                Column("id", "消耗编号", "string", "唯一标识", ["required", "unique"]),
                Column("unit_id", "所属兵种", "string", "关联Unit.id", ["required", "ref=Unit"]),
                Column("cost_scope", "消耗作用域", "string", "TRAIN_COST训练一次性/DAILY_UPKEEP每日维持", ["required", "set=TRAIN_COST,DAILY_UPKEEP"]),
                Column("resource_id", "资源编号", "string", "对应Resource.id", ["required"]),
                Column("amount", "资源数量", "float", "单单位基础消耗（日常/出征/战斗均按军阶daily_upkeep_mult缩放）", ["required"]),
            ],
            rows=tr_rows,
        ),
        Sheet(
            name="Unit_Rank",
            columns=[
                Column("id", "军阶编号", "string", "唯一标识", ["required", "unique"]),
                Column("rank_tier", "军阶档位", "int", "0列兵/1士官/2上士/3军士长", ["required", "unique", "range=0-3"]),
                Column("name", "军阶名称", "string", "中文名", ["required"]),
                Column("legacy_mapping", "原军衔映射", "string", "对应云端职业表原军衔", ["required"]),
                Column("attack_mult", "攻击倍率", "float", "乘算在兵种基础攻击上", ["required"]),
                Column("hp_mult", "血量上限倍率", "float", "派生cohortMaxHp，不修改基础maxHp", ["required"]),
                Column("survival_bonus", "生存率加成", "float", "加算在基础survival_rate上（上限0.95）", ["required"]),
                Column("daily_upkeep_mult", "三段消耗倍率", "float", "日常/出征/战斗人日消耗统一乘此倍率", ["required"]),
                Column("exp_to_next", "晋升所需实战经验", "int", "单人等效晋升经验阈值（满阶为0）", ["required"]),
                Column("unlock_tech_id", "前置科技", "string?", "战争学院解锁该军阶上限的科技ID", []),
                Column("description", "说明", "string", "成长说明", ["required"]),
            ],
            rows=rank_rows,
        ),
        Sheet(
            name="Officer_Rank",
            columns=[
                Column("id", "军官档位编号", "string", "唯一标识", ["required", "unique"]),
                Column("level", "军官军衔等级", "int", "1少尉~10上将", ["required", "unique", "range=1-10"]),
                Column("name", "军衔名称", "string", "中文军衔", ["required"]),
                Column("quota_tier", "编制档位", "string", "JUNIOR尉官/SENIOR次顶级校官/SUPREME顶级将官", ["required", "set=JUNIOR,SENIOR,SUPREME"]),
                Column("territory_quota_limit", "单领地编制上限", "int", "SUPREME=1, SENIOR=5, JUNIOR<=15(未阵亡前不可新增)", ["required", "range=1-50"]),
                Column("active_skill_slots", "主动技能槽位", "int", "可携带的主动技能卡数量", ["required", "range=1-4"]),
                Column("daily_food", "每日食物消耗", "float", "日常基准（出征×1.5，战斗按存活人日结算）", ["required"]),
                Column("daily_gold", "每日薪俸黄金", "float", "日常基准（出征×1.5，战斗按存活人日结算）", ["required"]),
                Column("morale_bonus", "被动士气加成", "float", "注入MoraleCalculator.militaryModifier", ["required"]),
                Column("hit_bonus", "被动命中加成", "float", "注入HitResolver.effectiveHitRate", ["required"]),
                Column("logistics_bonus", "被动后勤效率加成", "float", "注入LogisticsService（封顶130%）", ["required"]),
                Column("defeat_death_rate", "常规战败阵亡率", "float", "常规战败时eventRng抽样阵亡概率", ["required", "range=0-1"]),
                Column("annihilation_death_rate", "全歼阵亡率", "float", "遵循全败设计：默认1.0并立即释放领地编制名额", ["required", "range=0-1"]),
                Column("exp_to_next", "晋升所需战功", "int", "满级上将为0", ["required"]),
                Column("description", "说明", "string", "编制与定位说明", ["required"]),
            ],
            rows=off_rows,
        ),
        Sheet(
            name="Officer_Skill",
            columns=[
                Column("id", "技能编号", "string", "唯一标识", ["required", "unique"]),
                Column(
                    "skill_tree",
                    "军官专精流派",
                    "string",
                    "INFANTRY_ASSAULT/FIRE_CONTROL/ARMOR_HUNTER/FORTIFICATION/LOGISTICS_MEDIC",
                    ["required", "set=INFANTRY_ASSAULT,FIRE_CONTROL,ARMOR_HUNTER,FORTIFICATION,LOGISTICS_MEDIC"],
                ),
                Column("name", "技能名称", "string", "中文名", ["required"]),
                Column("skill_type", "技能类型", "string", "PASSIVE被动/ACTIVE手动主动", ["required", "set=PASSIVE,ACTIVE"]),
                Column("min_quota_tier", "最低编制档位", "string", "JUNIOR/SENIOR/SUPREME", ["required", "set=JUNIOR,SENIOR,SUPREME"]),
                Column("cooldown_ticks", "冷却时间(BattleTick)", "int", "100Tick=1真实秒（被动为0）", ["required"]),
                Column("duration_ticks", "持续时间(BattleTick)", "int", "0表示瞬发或常驻被动", ["required"]),
                Column("effect_key", "效果键", "string", "程序分发的技能效果枚举", ["required"]),
                Column("effect_value", "效果参数", "float", "数值幅度", ["required"]),
                Column("consumes_real_resource", "是否消耗真实战备资源", "bool", "如饱和炮击扣真实弹药、抢救扣药材，严禁白嫖", ["required"]),
                Column("ai_trigger", "自动战斗AI触发条件", "string", "AutoBattleRunner施放判断键（共用CAST_OFFICER_SKILL命令流）", ["required"]),
                Column("description", "技能说明", "string", "策划与UI展示文案", ["required"]),
            ],
            rows=sk_rows,
        ),
    ]

    write_workbook(str(OUTPUT_PATH), sheets)
    print(
        f"已生成规范兵种与军官表: {OUTPUT_PATH.relative_to(ROOT)}"
        f"（Unit={len(unit_rows)}, Hate={len(hate_rows)}, Counter={len(counter_rows)}, "
        f"Training={len(tr_rows)}, Rank={len(rank_rows)}, OfficerRank={len(off_rows)}, OfficerSkill={len(sk_rows)}）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
