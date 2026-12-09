# -*- coding: utf-8 -*-
"""把技能设计源 JSON 转成规范 xlsx，供 tools/config 导表工具采纳。

输入（人工维护，权威）：
  docs/角色/技能/输入/技能.json

输出（规范 xlsx，交给 tools/config 导表工具）：
  config/Skill.xlsx

为什么用脚本而不是手写 xlsx：
  JSON 是设计的权威载体，改动频繁。xlsx 手改后会与 JSON 脱节。
  这个脚本让 xlsx 永远是 JSON 的投影，并且负责跑业务校验。

业务校验（不通过就抛异常，不产出半成品）：
  1. 技能 id 唯一，格式 K###。
  2. 每条技能的 manual_category / bonus_mode / degree 必须存在。
  3. 加成属性必须在内视与战斗的已知属性集合内。
  4. 池内不允许严格支配：不存在某条技能在所有属性上都 >= 另一条且至少一项 >。
  5. 平替对的两端都必须存在，且不能是同一对重复。
  6. 公共池内每条技能都必须零门槛，practice_limit 必须是「无」。

用法：
    python3 docs/角色/技能/工具/生成技能表.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools/config/lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402  pylint: disable=wrong-import-position

SKILL_DIR = ROOT / "docs/角色/技能"
INPUT = SKILL_DIR / "输入" / "技能.json"
OUTPUT = ROOT / "config/Skill.xlsx"

# 已知的加成属性集合。战斗与内视用派生属性的短名，专业与团队用各自的能力名。
# 不在此表里的属性名一律报错，避免出现拼写错误却静默通过。
KNOWN_ATTRS = {
    # 战斗
    "攻击", "防御", "体力", "耐力", "自愈", "移速", "攻速", "闪避", "命中",
    # 内视
    "专注", "顿悟", "魅力", "学识",
    # 专业
    "锻造", "农学", "贸易", "医术", "营造", "兵学",
    # 团队（队伍五项 + 领袖五项）
    "行军", "侦察", "驻营", "阵型", "辎重", "号令", "演说", "筹粮", "用人", "治政",
}

# 加成程度到「程度值」的换算，用于支配检查与加成的实际数值。
# 与 BonusDegree.fixed_candidate 一致。程度只表示这条加成在技能里的分量，
# 实际加多少还要乘属性权重（见 WEIGHT 与 skill 里的 属性权重 表）。
DEGREE_FIXED = {
    "微弱": 1, "少许": 2, "部分": 4, "较多": 6,
    "可观": 10, "大量": 15, "巨量": 25,
}


def load():
    """读技能设计源。缺文件直接报错，不静默用空数据。"""
    if not INPUT.exists():
        raise FileNotFoundError(f"缺少输入文件：{INPUT}")
    with open(INPUT, encoding="utf-8") as fh:
        return json.load(fh)


def build_weights(data):
    """所有属性的加成权重一律为 1。

    曾经这里按 AttributePoint 的每点产出率给每个属性不同权重
    （闪避 0.1、攻击 1.0），用来抵消加点汇率的差异。那套做法在数学上等值，
    但让稀缺属性的绝对值小到像零头（闪避最高只能给到 2.5）。

    现在改为统一加点量级：AttributePoint 里所有单来源属性每点产出都是 1，
    双来源属性各出 0.5。所以权重恒为 1，程度刻度就是唯一的定价轴。
    保留这个函数是为了让调用处不用改，也为了给将来的例外留一个口子。
    """
    weights = {}
    for attr in KNOWN_ATTRS:
        weights[attr] = 1.0
    return weights


def actual_value(degree, attr, weights):
    """程度 + 属性 → 实际加成值。

    权重恒为 1 时，实际加成就是 BonusDegree.fixed_candidate。
    保留乘法是为了将来某类属性需要单独定价时不用改调用处。
    """
    if attr not in weights:
        raise ValueError(f"属性 {attr!r} 没有权重定义")
    return round(DEGREE_FIXED.get(degree, 0) * weights[attr], 4)


def validate(data, weights):
    """业务校验。返回错误列表，空表示通过。"""
    errors = []
    skills = data.get("技能", [])
    categories = {r["category"] for r in data.get("秘籍类别", [])}
    stages = {r["id"] for r in data.get("加成阶段", [])}
    degrees = {r["degree"] for r in data.get("加成程度", [])}

    seen = set()
    by_id = {}
    for s in skills:
        sid = s.get("id", "")
        if sid in seen:
            errors.append(f"技能 id 重复：{sid}")
        seen.add(sid)
        if not sid.startswith("K") or not sid[1:].isdigit() or len(sid) != 4:
            errors.append(f"{sid}：id 格式应为 K 加三位数字")
        by_id[sid] = s

        if s.get("manual_category") not in categories:
            errors.append(f"{sid}：秘籍类别不存在 {s.get('manual_category')!r}")
        if s.get("bonus_mode") not in stages:
            errors.append(f"{sid}：加成阶段不存在 {s.get('bonus_mode')!r}")
        # 公共池零门槛，任何带学习限制的技能都不该出现在这里
        if s.get("practice_limit") != "无":
            errors.append(f"{sid}：公共池技能的 practice_limit 必须是「无」，实际 {s.get('practice_limit')!r}")
        if not s.get("effects"):
            errors.append(f"{sid}：没有任何加成")

        attrs = set()
        for e in s.get("effects", []):
            if e.get("attr") not in KNOWN_ATTRS:
                errors.append(f"{sid}：未知加成属性 {e.get('attr')!r}")
            elif e.get("attr") not in weights:
                errors.append(f"{sid}：属性 {e.get('attr')!r} 没有权重定义")
            if e.get("degree") not in degrees:
                errors.append(f"{sid}：加成程度不存在 {e.get('degree')!r}")
            if e.get("attr") in attrs:
                errors.append(f"{sid}：同一属性写了两次 {e.get('attr')!r}，应合并成一条")
            attrs.add(e.get("attr"))

    # 支配检查：两条技能若 A 的每个属性都 >= B，且至少一项 >，则 B 是死内容。
    # 这是「挑选」成立的前提，必须挡住。
    # 比较用「实际加成值」而不是程度值，否则会出现
    # 「闪避 部分(4×0.1=0.4)」被误判为强于「攻击 少许(2×1=2)」这类假支配。
    for i, a in enumerate(skills):
        ea = {
            e["attr"]: actual_value(e["degree"], e["attr"], weights)
            for e in a.get("effects", [])
        }
        for b in skills[i + 1:]:
            if a.get("category") != b.get("category"):
                continue
            eb = {
                e["attr"]: actual_value(e["degree"], e["attr"], weights)
                for e in b.get("effects", [])
            }
            if dominates(ea, eb):
                errors.append(
                    f"{a['id']} 严格支配 {b['id']}：{a['name']} 在 {b['name']} 的每条属性上都不低，"
                    "且至少一项更高。公共池不允许死内容。"
                )
            elif dominates(eb, ea):
                errors.append(
                    f"{b['id']} 严格支配 {a['id']}：{b['name']} 在 {a['name']} 的每条属性上都不低，"
                    "且至少一项更高。公共池不允许死内容。"
                )

    # 平替对：两端必须存在，且同一对只登记一次
    pairs = set()
    for r in data.get("平替", []):
        a, b = r.get("a", ""), r.get("b", "")
        if a not in by_id or b not in by_id:
            errors.append(f"平替引用了不存在的技能：{a} / {b}")
        key = tuple(sorted((a, b)))
        if key in pairs:
            errors.append(f"平替对重复登记：{a} / {b}")
        pairs.add(key)

    return errors


def dominates(a, b):
    """a 是否严格支配 b。

    条件：a 覆盖 b 的每一条属性且不低于，并且至少一条更高（或 b 有 a 没有的属性时不成立）。
    """
    if not b:
        return False
    if set(a) < set(b):
        return False
    strictly_better = False
    for attr, val in b.items():
        if a.get(attr, 0) < val:
            return False
        if a.get(attr, 0) > val:
            strictly_better = True
    # 还要求 a 没有 b 之外的额外属性时，额外的属性也算优势
    if set(a) - set(b):
        strictly_better = True
    return strictly_better


def sheet_pool(data):
    """技能池定义。公共池是本次设计对象，其余池只登记总槽数。"""
    rows = [[r.get("id", ""), r.get("name", ""), r.get("gate", ""),
             r.get("owner", ""), r.get("slot_total", 0), r.get("comment", "")]
            for r in data.get("池", [])]
    return Sheet(
        name="SkillPool",
        columns=[
            Column("id", "池", "string", "PUBLIC / REGION / GUILD / LEGEND / CLASS_*", ["required", "unique"]),
            Column("name", "名称", "string", "给人看的池名"),
            Column("gate", "门槛", "string", "学习该池是否有限制"),
            Column("owner", "归属", "string", "谁能装备"),
            Column("slot_total", "总槽", "int", "同时生效的技能条数上限"),
            Column("comment", "说明", "text", "设计意图"),
        ],
        rows=rows,
    )


def sheet_slot(data):
    """分类槽位上限。"""
    rows = [[r.get("pool_id", ""), r.get("category", ""), r.get("cap", 0), r.get("comment", "")]
            for r in data.get("槽位", [])]
    return Sheet(
        name="SkillSlot",
        columns=[
            Column("pool_id", "池", "string", "引用 SkillPool", ["required", "ref=SkillPool"]),
            Column("category", "分类", "string", "战斗/内视/专业/团队", ["required"]),
            Column("cap", "上限", "int", "该类最多同时装备几条"),
            Column("comment", "说明", "text", "为什么这样配比"),
        ],
        rows=rows,
    )


def sheet_manual(data):
    """秘籍类别。九档，公共池只用到前两档。"""
    rows = [[r.get("category", ""), r.get("acquisition", ""), r.get("bonus_stage", ""),
             r.get("knowledge_threshold", 0), r.get("comment", "")]
            for r in data.get("秘籍类别", [])]
    return Sheet(
        name="ManualCategory",
        columns=[
            # 主键统一叫 id（导表规范）。值仍是中文类别名，供人读。
            Column("id", "类别", "string", "基础功法/通识/乡/县/郡/国/组织/珍稀/传说", ["required", "unique"]),
            Column("acquisition", "获取", "text", "怎么拿到这本书"),
            Column("bonus_stage", "加成阶段", "string", "该类别默认的加成阶段", ["set=S1,S2,S3,S4,S5"]),
            Column("knowledge_threshold", "学识门槛", "int", "读懂所需的学识"),
            Column("comment", "说明", "text"),
        ],
        rows=rows,
    )


def sheet_stage(data):
    """加成阶段 S1–S5。"""
    rows = [[r.get("id", ""), r.get("period", ""), r.get("value_setting", ""),
             r.get("used_in", ""), r.get("comment", "")]
            for r in data.get("加成阶段", [])]
    return Sheet(
        name="BonusStage",
        columns=[
            Column("id", "编号", "string", "S1–S5", ["required", "unique"]),
            Column("period", "时期", "string", "早期/中期/后期"),
            Column("value_setting", "加成方式", "text", "固定值相加或百分比相乘"),
            Column("used_in", "用于", "text", "哪些类别走这一档"),
            Column("comment", "说明", "text"),
        ],
        rows=rows,
    )


def sheet_degree(data):
    """加成程度。数值是候选值，待调。"""
    rows = [[r.get("degree", ""), r.get("sort_order", 0), r.get("fixed_candidate", 0),
             r.get("percent_candidate", ""), r.get("comment", "")]
            for r in data.get("加成程度", [])]
    return Sheet(
        name="BonusDegree",
        columns=[
            # 主键统一叫 id（导表规范）。值仍是中文程度名，供人读。
            Column("id", "程度", "string", "微弱到巨量", ["required", "unique"]),
            Column("sort_order", "排序", "int", "1–7，越大越强"),
            Column("fixed_candidate", "固定值", "int", "固定加成的候选数值"),
            Column("percent_candidate", "百分比", "string", "百分比加成的候选值"),
            Column("comment", "说明", "text"),
        ],
        rows=rows,
    )


def sheet_skill(data):
    """技能主表。一行一条技能，不含加成明细。

    同时收录已设计的公共池技能（status=READY）和从旧表迁入的
    其他池技能（status=UNDESIGNED）。两者靠 pool 与 status 区分，
    不拆两张表——否则将来做职业池时又要再拆一次。
    """
    rows = []
    all_skills = list(data.get("技能", [])) + list(data.get("其他池技能", []))
    for s in all_skills:
        rows.append([
            s.get("id", ""),
            s.get("legacy_id", ""),
            s.get("name", ""),
            s.get("pool", "PUBLIC"),
            s.get("status", "READY"),
            s.get("category", ""),
            s.get("direction", ""),
            s.get("manual_category", ""),
            s.get("bonus_mode", ""),
            s.get("slot_cost", 1),
            s.get("cost", ""),
            s.get("practice_limit", ""),
            s.get("source", ""),
            s.get("comment", ""),
        ])
    return Sheet(
        name="Skill",
        columns=[
            Column("id", "编号", "string", "K 段为公共池，M 段为迁入的其他池", ["required", "unique"]),
            Column("legacy_id", "旧编号", "string", "旧 Skill.json 的 id，便于迁移对照"),
            Column("name", "名称", "string", "技能名", ["required", "unique"]),
            Column("pool", "池", "string", "引用 SkillPool", ["required", "ref=SkillPool"]),
            Column("status", "状态", "string", "READY=已按新框架设计，UNDESIGNED=原样迁入待重做", ["set=READY,UNDESIGNED"]),
            Column("category", "分类", "string", "战斗/内视/专业/团队", ["set=战斗,内视,专业,团队"]),
            Column("direction", "主方向", "string", "加成最高的一条属性，用于分组与平替"),
            Column("manual_category", "秘籍类别", "string", "引用 ManualCategory", ["ref=ManualCategory"]),
            Column("bonus_mode", "加成阶段", "string", "引用 BonusStage", ["ref=BonusStage"]),
            Column("slot_cost", "占槽", "int", "装备时占用的槽位数，现全部为 1"),
            Column("cost", "练法消耗", "string", "练这门技能要花什么"),
            Column("practice_limit", "练法限制", "text", "公共池必须为「无」"),
            Column("source", "来源", "string", "原表 / 补全"),
            Column("comment", "说明", "text", "设计意图与取舍"),
        ],
        rows=rows,
    )


def sheet_effect(data, weights):
    """技能加成明细。一条技能多行，纵向展开。

    为什么纵向：一条技能最多加五条属性，横向展开要五组列，
    且将来加成形式扩展（固定值、百分比、条件加成）时列会爆炸。

    degree_value 是程度的原始值，actual_value 是乘过属性权重后的实际加成。
    运行时只读 actual_value；degree_value 留着给策划看「这条在这门里有多重」。
    """
    rows = []
    all_skills = list(data.get("技能", [])) + list(data.get("其他池技能", []))
    for s in all_skills:
        for e in s.get("effects", []):
            attr = e.get("attr", "")
            degree = e.get("degree", "")
            dv = DEGREE_FIXED.get(degree, 0)
            av = actual_value(degree, attr, weights) if attr in weights else 0
            rows.append([
                s.get("id", ""),
                attr,
                degree,
                dv,
                weights.get(attr, 1.0),
                av,
            ])
    return Sheet(
        name="SkillEffect",
        columns=[
            Column("skill_id", "技能", "string", "引用 Skill", ["required", "ref=Skill"]),
            Column("attr", "属性", "string", "被加成的属性名", ["required"]),
            Column("degree", "程度", "string", "引用 BonusDegree", ["required", "ref=BonusDegree"]),
            Column("degree_value", "程度值", "int", "程度对应的原始值，不带属性权重"),
            Column("weight", "权重", "float", "该属性的加点产出率，实际加成 = 程度值 × 权重"),
            Column("actual_value", "实际加成", "float", "运行时读这个数"),
        ],
        rows=rows,
    )


def sheet_substitute(data):
    """平替对。效果等效但适应场景不同，两条都合理存在。"""
    rows = [[i + 1, r.get("a", ""), r.get("b", ""), r.get("note", "")]
            for i, r in enumerate(data.get("平替", []))]
    return Sheet(
        name="SkillSubstitute",
        columns=[
            Column("id", "序号", "int", "1 起"),
            Column("skill_a", "技能 A", "string", "引用 Skill", ["required", "ref=Skill"]),
            Column("skill_b", "技能 B", "string", "引用 Skill", ["required", "ref=Skill"]),
            Column("note", "说明", "text", "两者的差别"),
        ],
        rows=rows,
    )


def sheet_weight(data):
    """属性权重已取消：所有属性一律按 1 计。

    统一加点量级之后，AttributePoint 里每点基础属性对该属性产出的派生属性都是 1
    （双来源各 0.5），程度刻度成了唯一的定价轴，不再需要一张权重表。
    保留这张 sheet 只为告诉看表的人「这里曾经有过一层，现在没有了」，
    避免有人照着旧文档去找权重列。
    """
    rows = [["全部", "—", "1", 1.0, "已取消", "统一加点量级后所有属性同权，程度刻度是唯一的定价轴"]]
    return Sheet(
        name="SkillAttrWeight",
        columns=[
            Column("attr", "属性", "string", "统一为「全部」", ["required"]),
            Column("source", "来源", "string", "已取消"),
            Column("per_point", "每点产出", "string", "已统一为 1"),
            Column("weight", "权重", "float", "恒为 1", ["required"]),
            Column("kind", "状态", "string", "已取消"),
            Column("comment", "说明", "text", "为什么取消"),
        ],
        rows=rows,
    )


def sheet_public_view(data, weights):
    """公共池只读视图。仅供人看，不导出。

    sheet 名以 _ 开头，导表工具会跳过。它不是数据源——
    数据仍在 Skill 表里，改数据改那边，这张表每次生成都会重写。
    sheet 名带条数，随技能增删自动变，避免名字和内容不一致。
    """
    rows = []
    for s in data.get("技能", []):
        eff = "  ".join(
            f"{e.get('attr','')}+{actual_value(e.get('degree',''), e.get('attr',''), weights):g}"
            for e in s.get("effects", [])
        )
        total = sum(
            actual_value(e.get("degree", ""), e.get("attr", ""), weights)
            for e in s.get("effects", [])
        )
        rows.append([
            s.get("id", ""),
            s.get("name", ""),
            s.get("category", ""),
            s.get("manual_category", ""),
            s.get("direction", ""),
            eff,
            total,
            s.get("comment", ""),
        ])
    return Sheet(
        name=f"_公共池{len(rows)}条",
        columns=[
            Column("id", "编号", "string", "K 段"),
            Column("name", "名称", "string", "技能名"),
            Column("category", "分类", "string", "战斗/内视/专业/团队"),
            Column("tier", "档", "string", "基础功法/通识"),
            Column("direction", "主方向", "string", "加成最高的一条属性"),
            Column("effects", "加成", "string", "属性+点数，点数即实际加成"),
            Column("total", "总点数", "int", "该技能全部加成之和"),
            Column("comment", "说明", "text", "设计意图"),
        ],
        rows=rows,
    )


def sheet_pending(data):
    """待定项。不导出到运行时，只作为设计备忘进 xlsx。"""
    rows = [[i + 1, r.get("项", ""), r.get("说明", "")]
            for i, r in enumerate(data.get("待定", []))]
    return Sheet(
        name="_SkillPending",
        columns=[
            Column("id", "序号", "int", "1 起"),
            Column("item", "事项", "string", "待定的设计项"),
            Column("detail", "说明", "text", "为什么还没定"),
        ],
        rows=rows,
    )


def sheet_note(data):
    """口径。sheet 名以 _ 开头，导表工具会跳过，只给人看。"""
    rows = [[i + 1, t] for i, t in enumerate(data.get("口径", []))]
    return Sheet(
        name="_SkillNote",
        columns=[
            Column("id", "序号", "int", "1 起"),
            Column("text", "口径", "text", "必须一起守住的设计约定"),
        ],
        rows=rows,
    )


def main():
    data = load()
    weights = build_weights(data)
    errors = validate(data, weights)
    if errors:
        raise ValueError("技能源数据不合法：\n  " + "\n  ".join(errors))

    write_workbook(str(OUTPUT), [
        # 第一张就是公共池视图，打开就能看
        sheet_public_view(data, weights),
        sheet_pool(data),
        sheet_slot(data),
        sheet_manual(data),
        sheet_stage(data),
        sheet_degree(data),
        sheet_weight(data),
        sheet_skill(data),
        sheet_effect(data, weights),
        sheet_substitute(data),
        sheet_note(data),
        sheet_pending(data),
    ])

    skills = data.get("技能", [])
    by_cat = {}
    for s in skills:
        by_cat.setdefault(s["category"], []).append(s)
    print(f"已生成 {OUTPUT.relative_to(ROOT)}")
    print(f"  技能 {len(skills)} 条，加成 {sum(len(s['effects']) for s in skills)} 条")

    # 打印每条技能的实际加成总量，加权后各类应当大致齐平
    totals = {}
    for s in skills:
        t = sum(actual_value(e["degree"], e["attr"], weights) for e in s["effects"])
        totals.setdefault(s["category"], []).append((s["name"], t))
    for cat in ("战斗", "内视", "专业", "团队"):
        rows = totals.get(cat, [])
        if not rows:
            continue
        vals = [v for _, v in rows]
        print(f"  {cat} {len(rows)} 条，实际加成总量 {min(vals):g}–{max(vals):g}")


if __name__ == "__main__":
    main()
