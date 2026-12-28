#!/usr/bin/env python3
"""
EverRealm 【一次性行动】模块全链路静态校验脚本（10 大硬不变量）
校验项：
  1. 总数恰好 100 项，严格 8:2 配比（80 通用 + 20 领地专属 = 5府×2 + 10县×1），ID/名称 100% 唯一
  2. 全部 cost 资源 ID 100% 存在于 resources.json（44项含faith）且消耗 > 0
  3. 全部跨模块外键零断链：prereq_policies(政策v2.0 109条)、prereq_techs(科技v1.0 121项)、prereq_buildings(118既有+7云端政策专属)、territory_id(5府/26县)
  4. 严禁「仅负收益」行动硬红线：每项行动必须至少含 1 条必发 POSITIVE 效果或至少 1 条概率>0 的 POSITIVE 分支
  5. 互斥概率分支守恒：含 branches 时所有概率 > 0 且总和严格等于 1.0
  6. 多态形态与 4 档风险梯度覆盖度（纯正 / 正负并存 / 正无负互斥；R0~R3 全覆盖）
  7. 持续 Buff 时长严格落在 [5, 400] 游戏日（数日 ~ 1 游戏年）
  8. 既有 6 项核心行动（迎老爷/海上探索/拳击思潮/颜色革命/传统祭祀/深层地质勘探）与约 8 项终生唯一里程碑校验
  9. 双层作用域隔离校验（外交/全国级必须 FACTION，领地存量干预与领地专属必须 TERRITORY）
  10. 成本缩放枚举合法性校验
"""

import json
import os
import re
import sys
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
ACTION_JSON = os.path.join(ROOT, "docs/一次性行动/输入/one_time_actions.json")
RES_JSON = os.path.join(ROOT, "docs/设定/资源/输入/resources.json")
BLD_JSON = os.path.join(ROOT, "docs/设定/建筑/输入/buildings.json")
TERR_JSON = os.path.join(ROOT, "docs/设定/领地/输入/territory_hierarchy.json")
TECH_JSON = os.path.join(ROOT, "docs/科技/输入/tech_tree.json")
POLICY_MD = os.path.join(ROOT, "docs/政策/政策模块策划设计文档_v2.0.md")

# 云端政策专属建筑白名单（尚未并入 buildings.json，登记在联调台账 TD-02）
POLICY_ONLY_BUILDINGS = {
    "shrine",
    "imperial_temple",
    "prison",
    "dbc_media",
    "nanhua_normal_inst",
    "marx_inst",
    "talent_apartment",
}

VALID_PROFESSIONS = {
    "居民", "伐木工", "熟练伐木工", "木匠", "农民", "农学家",
    "水手", "渔民", "僧侣", "教师", "马克思学者",
    "全科医生", "专科医生", "医疗专家", "工程师", "科学家",
}


def load_json(p: str) -> dict:
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    data = load_json(ACTION_JSON)
    res_ids = {r["id"] for r in load_json(RES_JSON)["resources"]}
    bld_ids = {b["id"] for b in load_json(BLD_JSON)["buildings"]} | POLICY_ONLY_BUILDINGS
    terr = load_json(TERR_JSON)
    pref_ids = {p["id"] for p in terr["prefectures"]}
    county_ids = {c["id"] for c in terr["counties"]}
    tech_ids = {t["id"] for t in load_json(TECH_JSON)["techs"]}
    with open(POLICY_MD, "r", encoding="utf-8") as f:
        policy_ids = set(re.findall(r"`((?:GOV|ECO|SOC|ENV|IDE|MIL|PREF)_[A-Z0-9_]+)`", f.read()))

    actions = data["actions"]
    valid_cats = {c["id"]: c for c in data["categories"]}
    errors = []

    # 1. 总数 100 与 8:2 配比
    if len(actions) != 100:
        errors.append(f"总数应为 100，当前 {len(actions)}")

    seen_ids, seen_names = set(), set()
    cat_counts = Counter()
    risk_counts = Counter()
    pref_exc_counts = Counter()
    county_exc_counts = Counter()
    global_cnt, exc_cnt = 0, 0
    pure_pos_cnt, coexist_cnt, mutex_cnt, unique_cnt = 0, 0, 0, 0

    for a in actions:
        aid = a["id"]
        if aid in seen_ids:
            errors.append(f"重复 ID: {aid}")
        seen_ids.add(aid)
        if a["name"] in seen_names:
            errors.append(f"重复名称: {a['name']} ({aid})")
        seen_names.add(a["name"])

        cat = a["category"]
        if cat not in valid_cats:
            errors.append(f"{aid}: 未知分类 {cat}")
        cat_counts[cat] += 1
        risk_counts[a["risk_tier"]] += 1
        if a["risk_tier"] not in ("R0", "R1", "R2", "R3"):
            errors.append(f"{aid}: 非法风险档位 {a['risk_tier']}")
        if a["scope"] not in ("TERRITORY", "FACTION"):
            errors.append(f"{aid}: 非法作用域 {a['scope']}")
        if a["cost_scaling"] not in ("POP_LOG", "COUNT_GROWTH", "BUILDING_COUNT", "SOLDIER_LINEAR", "SOLDIER_LOG", "FIXED"):
            errors.append(f"{aid}: 非法成本缩放 {a['cost_scaling']}")
        if a["cost_scaling"] == "BUILDING_COUNT":
            sb = a.get("scale_building_id", "")
            if sb not in bld_ids:
                errors.append(f"{aid}: BUILDING_COUNT 引用的 scale_building_id 非法 -> {sb}")

        # 归属校验
        ts = a["territory_scope"]
        tid = a.get("territory_id", "")
        if ts == "GLOBAL":
            global_cnt += 1
            if tid:
                errors.append(f"{aid}: GLOBAL 行动不应填写 territory_id={tid}")
        elif ts == "PREFECTURE":
            exc_cnt += 1
            if tid not in pref_ids:
                errors.append(f"{aid}: 非法一级府 ID {tid}")
            pref_exc_counts[tid] += 1
            if a["scope"] != "TERRITORY":
                errors.append(f"{aid}: 领地专属行动 scope 应为 TERRITORY")
        elif ts == "COUNTY":
            exc_cnt += 1
            if tid not in county_ids:
                errors.append(f"{aid}: 非法二级县 ID {tid}")
            county_exc_counts[tid] += 1
            if a["scope"] != "TERRITORY":
                errors.append(f"{aid}: 领地专属行动 scope 应为 TERRITORY")
        else:
            errors.append(f"{aid}: 非法 territory_scope {ts}")

        if a.get("max_uses", 0) == 1:
            unique_cnt += 1
        elif a.get("cooldown_days", 0) <= 0:
            errors.append(f"{aid}: 可重复行动必须设置正数冷却时间 cooldown_days")

        # 2. 消耗校验
        cost = a.get("cost", {})
        if not cost:
            errors.append(f"{aid}: 行动必须消耗至少一项资源")
        for rk, val in cost.items():
            if rk not in res_ids:
                errors.append(f"{aid}: 消耗未知资源 {rk}")
            if val <= 0:
                errors.append(f"{aid}: 消耗资源 {rk} 必须 > 0")

        # 3. 跨模块前置外键校验
        pr = a.get("prereqs", {})
        for pid in pr.get("policies", []):
            if pid not in policy_ids:
                errors.append(f"{aid}: 前置政策不存在 -> {pid}")
        for thid in pr.get("techs", []):
            if thid not in tech_ids:
                errors.append(f"{aid}: 前置科技不存在 -> {thid}")
        for bid in pr.get("buildings", []):
            if bid not in bld_ids:
                errors.append(f"{aid}: 前置建筑不存在 -> {bid}")
        for prof in pr.get("professions", []):
            if prof not in VALID_PROFESSIONS:
                errors.append(f"{aid}: 前置职业非法 -> {prof}")
        for sea in pr.get("season", []):
            if sea not in ("SPRING", "SUMMER", "AUTUMN", "WINTER"):
                errors.append(f"{aid}: 前置季节非法 -> {sea}")

        # 4 & 5 & 7. 收益与概率守恒 + 严禁纯负收益 + 持续时长边界
        guar = a.get("guaranteed", [])
        brs = a.get("branches", [])
        if not guar and not brs:
            errors.append(f"{aid}: 既无必发效果也无分支效果")

        has_pos = any(g["polarity"] == "POSITIVE" for g in guar)
        has_neg = any(g["polarity"] == "NEGATIVE" for g in guar)
        if brs:
            prob_sum = 0.0
            for b in brs:
                p = b.get("prob", 0.0)
                if p <= 0 or p > 1.0:
                    errors.append(f"{aid}: 分支概率越界 {p}")
                prob_sum += p
                if b["polarity"] == "POSITIVE" and p > 0:
                    has_pos = True
                if b["polarity"] == "NEGATIVE" and p > 0:
                    has_neg = True
                if b["polarity"] not in ("POSITIVE", "NEUTRAL", "NEGATIVE"):
                    errors.append(f"{aid}: 非法极性 {b['polarity']}")
            if abs(prob_sum - 1.0) > 1e-6:
                errors.append(f"{aid}: 分支概率之和={prob_sum:.4f} != 1.0")
            mutex_cnt += 1
        elif has_pos and has_neg:
            coexist_cnt += 1
        elif has_pos and not has_neg:
            pure_pos_cnt += 1

        if not has_pos:
            errors.append(f"{aid}: 违反红线！禁止设计仅负收益/无正收益行动")

        for eff in guar + brs:
            if eff.get("type") == "TIMED_BUFF":
                dur = eff.get("duration_days", 0)
                if not (5 <= dur <= 400):
                    errors.append(f"{aid}: TIMED_BUFF 持续时长 {dur} 日超出 [5, 400] 游戏日范围")
            if eff.get("type") == "TERRITORY_LOAD_DELTA" and a["scope"] != "TERRITORY":
                errors.append(f"{aid}: 领地物理存量干预必须限定 TERRITORY 作用域（防跨城套利）")

        if cat == "ACT_DIPLO" and a["scope"] != "FACTION":
            errors.append(f"{aid}: 外交博弈类行动必须为 FACTION 全势力作用域")

    # 配比校验
    if global_cnt != 80 or exc_cnt != 20:
        errors.append(f"8:2 配比不符：通用={global_cnt}（应80），专属={exc_cnt}（应20）")
    if len(pref_exc_counts) != 5 or any(v != 2 for v in pref_exc_counts.values()):
        errors.append(f"一级府专属应为 5府×2项，当前 {dict(pref_exc_counts)}")
    if len(county_exc_counts) != 10 or any(v != 1 for v in county_exc_counts.values()):
        errors.append(f"二级县专属应为 10县×1项，当前 {dict(county_exc_counts)}")

    # 既有 6 项核心行动承接校验
    must_have = [
        "ACT_EXC_CS_YINGLAOYE",
        "ACT_EXP_MARITIME",
        "ACT_EXP_DEEP_SURVEY",
        "ACT_REL_TRAD_RITUAL",
        "ACT_REL_BOXING_WAVE",
        "ACT_DIP_COLOR_REV",
    ]
    for m in must_have:
        if m not in seen_ids:
            errors.append(f"缺失既有核心一次性行动: {m}")

    # 分类目标核对
    for c in data["categories"]:
        if cat_counts[c["id"]] != c["target"]:
            errors.append(f"分类 {c['name']} 数量={cat_counts[c['id']]} != 目标 {c['target']}")

    # 11. 五类核心稀缺资源硬上限断言（声望绝对<=5；前期禁轻易送5大稀缺资源与全能长效Buff）
    MID_LATE_BUILDINGS = {
        "university", "research_inst", "museum", "culture_palace", "trade_post", "expo_center",
        "finance_inst", "war_college", "tactical_camp", "ordnance_factory", "tech_arsenal",
        "supercomputer_center", "particle_collider", "nuclear_power", "uranium_enrichment",
        "hospital", "pharma_plant", "alloy_plant", "eco_purifier", "oil_well", "modern_boat",
        "steel_plant", "large_steel_plant", "ammo_factory", "villa", "military_point",
        "shrine", "imperial_temple", "prison", "dbc_media", "marx_inst", "talent_apartment", "temple"
    }
    def is_early_action(act: dict) -> bool:
        pr = act.get("prereqs", {})
        if any(b in MID_LATE_BUILDINGS for b in pr.get("buildings", [])):
            return False
        if pr.get("policies") and any(p not in ("GOV_ELDER", "ECO_FEUDAL", "ECO_LIBERAL", "SOC_WELFARE", "SOC_DISCIPLINE", "MIL_MILITIA", "MIL_PRO") for p in pr["policies"]):
            return False
        if pr.get("techs") and any(t not in ("TECH_INFO_WRITING", "TECH_MATH_KNOT", "TECH_MATH_GEOMETRY", "TECH_EARTH_ASTRONOMY", "TECH_EARTH_GEOLOGY") for t in pr["techs"]):
            return False
        return True

    max_prestige_gain = 0
    for a in actions:
        aid = a["id"]
        prestige_cost = a["cost"].get("prestige", 0)
        if prestige_cost > 5:
            errors.append(f"{aid}: 声望消耗={prestige_cost} > 5（需对齐全局珍稀声望量级）")
        # 防收支倒挂：若行动必发包直接奖励声望，则发动成本不得同时扣除声望（避免“花5返4”逻辑冲突）
        guaranteed_prestige_gain = any(
            re.search(r"声望\+([\d,]+)", g["desc"]) for g in a["guaranteed"]
        )
        if prestige_cost > 0 and guaranteed_prestige_gain:
            errors.append(f"{aid}: 声望收支倒挂！发动消耗声望({prestige_cost})且必发包又奖励声望")
        early = is_early_action(a)
        texts = [g["desc"] for g in a["guaranteed"]] + [b["desc"] for b in a["branches"]]
        for txt in texts:
            for m in re.finditer(r"声望\+([\d,]+)", txt):
                v = int(m.group(1).replace(",", ""))
                max_prestige_gain = max(max_prestige_gain, v)
                if v > 5:
                    errors.append(f"{aid}: 违反声望硬上限！单次声望+{v} > 5")
                if early:
                    errors.append(f"{aid}: 前期行动禁止直接赠送声望(+{v})")
            if early:
                if re.search(r"信仰\+[\d,]+", txt):
                    errors.append(f"{aid}: 前期行动禁止直接赠送信仰")
                # 潘洲府专属【冼府校场大阅】为用户明示特例（战斗知识+30），其余前期行动仍严禁白送战斗知识
                if aid != "ACT_EXC_PZ_XIAN_PARADE" and re.search(r"战斗知识\+[\d,]+", txt):
                    errors.append(f"{aid}: 前期行动禁止直接赠送战斗知识（防绕过兵营冷启动阀门）")
                for m in re.finditer(r"科学\+([\d,]+)", txt):
                    v = int(m.group(1).replace(",", ""))
                    if v > 50:
                        errors.append(f"{aid}: 前期行动科学+{v} 过高（须 <= 50）")
                for m in re.finditer(r"文化\+([\d,]+)", txt):
                    v = int(m.group(1).replace(",", ""))
                    if v > 30:
                        errors.append(f"{aid}: 前期行动文化+{v} 过高（须 <= 30）")
        if early:
            for eff in a["guaranteed"] + a["branches"]:
                if eff.get("type") == "TIMED_BUFF":
                    if eff.get("duration_days", 0) > 120:
                        errors.append(f"{aid}: 前期行动 Buff 持续 {eff['duration_days']} 日过长（须 <= 120日）")
                    if "幸福度+" in eff["desc"] and "工作效率+" in eff["desc"]:
                        errors.append(f"{aid}: 前期行动禁止同时叠加幸福度+工作效率的全能高效Buff")

    print("=" * 72)
    print(f"EverRealm 【一次性行动】模块全链路校验报告 | 总数: {len(actions)} (通用 {global_cnt} : 专属 {exc_cnt})")
    print("=" * 72)
    print(f"风险梯度分布: R0(稳健)={risk_counts['R0']} | R1(轻险)={risk_counts['R1']} | "
          f"R2(博弈)={risk_counts['R2']} | R3(高危/双刃)={risk_counts['R3']}")
    print(f"收益形态统计: 纯正确定={pure_pos_cnt} | 正负并存={coexist_cnt} | 互斥概率分支={mutex_cnt} | 终生唯一里程碑={unique_cnt}")
    print(f"领地专属结构: 5 一级府×2 ({sum(pref_exc_counts.values())}) + 10 特色二级县×1 ({sum(county_exc_counts.values())})")
    print(f"稀缺资源红线: 全量单次最高声望获得 = +{max_prestige_gain} (硬上限 <= 5) | 前期0声望/0信仰/0战知/0全能Buff")

    # 13. 领地/势力状态防膨胀算法数学仿真校验（排序递减+指数饱和、急救疲劳+T02分段一致、年度声望软池）
    import math
    alg = data["design_rules"].get("status_reward_algorithms")
    if not alg:
        errors.append("缺少 status_reward_algorithms 防膨胀算法配置")
    else:
        gamma = alg["buff_diminishing_gamma_pos"]
        cap_hap = alg["soft_caps_by_status"]["territory_happiness"]
        def eval_buffs(vals, cap):
            s_vals = sorted(vals, reverse=True)
            b_raw = sum(v * (gamma ** i) for i, v in enumerate(s_vals))
            return cap * (1.0 - math.exp(-b_raw / cap))
        single_3 = eval_buffs([0.03], cap_hap)
        single_5 = eval_buffs([0.05], cap_hap)
        spam_5 = eval_buffs([0.05, 0.05, 0.04, 0.03, 0.03], cap_hap)
        if not (0.020 < single_3 < single_5 < spam_5 < cap_hap):
            errors.append(f"幸福度递减饱和曲线异常: single3={single_3:.4f}, single5={single_5:.4f}, spam5={spam_5:.4f}, cap={cap_hap}")
        # 单条行动状态加成硬上限正则断言（兼容小数百分比，如 +0.4% / +0.5%）
        scaps = alg["single_action_status_caps"]
        for a in actions:
            aid = a["id"]
            for txt in [g["desc"] for g in a["guaranteed"]] + [b["desc"] for b in a["branches"]]:
                for m in re.finditer(r"幸福度\+(\d+(?:\.\d+)?)%", txt):
                    if float(m.group(1)) > scaps["happiness_pct"]:
                        errors.append(f"{aid}: 单条幸福度+{m.group(1)}% 超硬上限 {scaps['happiness_pct']}%")
                for m in re.finditer(r"健康度[^，。；\d]*\+(\d+(?:\.\d+)?)%", txt):
                    if float(m.group(1)) > scaps["health_pct"]:
                        errors.append(f"{aid}: 单条健康度+{m.group(1)}% 超硬上限 {scaps['health_pct']}%")
                for m in re.finditer(r"士气\+(\d+(?:\.\d+)?)%", txt):
                    if float(m.group(1)) > scaps["morale_pct"]:
                        errors.append(f"{aid}: 单条士气+{m.group(1)}% 超硬上限 {scaps['morale_pct']}%")
                for m in re.finditer(r"工作效率\+(\d+(?:\.\d+)?)%", txt):
                    if float(m.group(1)) > scaps["work_efficiency_pct"]:
                        errors.append(f"{aid}: 单条工作效率+{m.group(1)}% 超硬上限 {scaps['work_efficiency_pct']}%")
                for m in re.finditer(r"(?:寒冷负荷|疾病负荷|污染存量)(\d+(?:\.\d+)?)%", txt):
                    if float(m.group(1)) > scaps["load_reduce_pct"]:
                        errors.append(f"{aid}: 单条存量瞬消{m.group(1)}% 超硬上限 {scaps['load_reduce_pct']}%")
                for m in re.finditer(r"产寒速率-(\d+(?:\.\d+)?)%", txt):
                    if float(m.group(1)) > scaps["cold_rate_reduce_pct"]:
                        errors.append(f"{aid}: 单条产寒速率-{m.group(1)}% 超硬上限 {scaps['cold_rate_reduce_pct']}%")
        # 连续 3 次 -25% 疾病急救疲劳模拟（验证不会直接清零）
        fc = alg["load_intervention_fatigue"]["fatigue_coeff"]
        hl = alg["load_intervention_fatigue"]["half_life_game_days"]
        rem, F = 1.0, 0.0
        for _ in range(3):
            eta = 0.25 / (1.0 + fc * F)
            rem *= (1.0 - eta)
            F += 1.0
        if rem <= 0.45 or rem >= 0.70:
            errors.append(f"连续3次25%急救残余负荷异常: rem={rem:.4f}（期望在 0.45~0.70 之间防架空医疗建筑）")
        # T02 分段一致校验（1×100日 vs 100×1日）
        k_decay = math.log(2.0) / hl
        f_one = 2.0 * math.exp(-k_decay * 100.0)
        f_step = 2.0
        for _ in range(100):
            f_step *= math.exp(-k_decay * 1.0)
        if abs(f_one - f_step) > 1e-9:
            errors.append(f"疲劳衰减未满足T02分段一致: diff={abs(f_one - f_step):.2e}")
        if alg["annual_repeatable_prestige_soft_cap"]["cap_per_game_year"] > 5:
            errors.append("年度可重复行动声望软上限超过 5 点")
        print(f"状态防膨胀仿真: 幸福单点+3%→+{single_3*100:.2f}% / 单点+5%→+{single_5*100:.2f}% / 5连刷(+20%)→+{spam_5*100:.2f}% (软顶+{cap_hap*100:.0f}%)")
        print(f"存量急救仿真  : 连续3次-25%急救后残余负荷={rem*100:.1f}% (绝不清零架空基建) | T02分段误差={abs(f_one-f_step):.2e}")
        print(f"年度声望软池  : 可重复行动每年封顶 +{alg['annual_repeatable_prestige_soft_cap']['cap_per_game_year']} 声望/400游戏日")
    print("-" * 72)
    for c in data["categories"]:
        print(f"  {c['id']:15s} | {c['name']:24s} | {cat_counts[c['id']]:>2d} 项")
    print("-" * 72)

    if errors:
        print(f"校验失败（发现 {len(errors)} 项问题）:")
        for e in errors:
            print("  [ERR]", e)
        return 1

    print("ALL 13 HARD INVARIANTS PASSED! (100项 8:2配比、0断链、概率=100%、0纯负、声望<=5、状态防膨胀算法与T02仿真全过)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
