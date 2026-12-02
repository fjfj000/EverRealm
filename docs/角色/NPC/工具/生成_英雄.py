# -*- coding: utf-8 -*-
"""把英雄的三份 JSON 配置转成规范 xlsx。

输入（人工维护的 JSON，权威）：
  docs/角色/NPC/输入/英雄属性.json   事件、分级标准、事件原则、定标依据
  docs/角色/NPC/输入/英雄池.json     出生算法全部参数
  docs/角色/NPC/输入/比武大会.json   五级赛制与国家日程

输出（规范 xlsx，交给 tools/config 导表工具）：
  docs/角色/NPC/产出/英雄_规范.xlsx

为什么用脚本而不是手写 xlsx：
  JSON 是这些设计的权威载体，改动频繁。xlsx 一旦手改就和 JSON 脱节，
  再想批量调整事件条件就得两边同时改。这个脚本让 xlsx 永远是 JSON 的投影。

用法：
    python3 docs/角色/NPC/工具/生成_英雄.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools/config/lib"))

from config_writer import Column, Sheet, write_workbook  # noqa: E402

NPC = ROOT / "docs/角色/NPC"
INPUT = NPC / "输入"
OUTPUT = NPC / "产出" / "英雄_规范.xlsx"


def load(name):
    """读一份输入 JSON。缺文件直接报错，不静默用空数据。"""
    path = INPUT / name
    if not path.exists():
        raise FileNotFoundError(f"缺少输入文件：{path}")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def sheet_events(attr):
    """50 个剧情事件。

    每行一个事件。珍稀度全是 R5，但保留该列以便校验时能一眼发现越界。
    """
    rows = []
    for e in attr.get("剧情英雄事件", []):
        rows.append([
            e.get("编号", ""),
            e.get("维度", ""),
            e.get("阶段", ""),
            e.get("珍稀度", ""),
            e.get("英雄方向", ""),
            e.get("触发", ""),
            e.get("招募条件", ""),
            e.get("校验", ""),
            e.get("说明", ""),
        ])
    return Sheet(
        name="HeroEvent",
        columns=[
            Column("id", "编号", "string", "D01–D50", ["required", "unique"]),
            Column("dimension", "维度", "string", "霸业/无双/声望/治世/奇功"),
            Column("stage", "阶段", "string", "玩家阶段 S1–S6"),
            Column("rarity", "珍稀度", "string", "全部 R5", ["required", "set=R5"]),
            Column("archetype", "英雄方向", "string", "该事件对应哪类英雄"),
            Column("trigger", "触发条件", "text", "人类可读的达成条件"),
            Column("recruit", "招募条件", "text", "出世后的招募要求"),
            Column("check", "程序校验", "text", "机器判定的判定式"),
            Column("note", "说明", "text", "为什么这样定"),
        ],
        rows=rows,
    )


def sheet_event_tier(attr):
    """事件分级标准：五个维度各自的定义与示例。"""
    rows = []
    for i, r in enumerate(attr.get("事件分级标准", []), start=1):
        rows.append([i, r.get("级别", ""), r.get("说明", ""), r.get("示例", "")])
    return Sheet(
        name="HeroEventTier",
        columns=[
            Column("id", "序号", "int", "1–5"),
            Column("tier", "级别", "string", "霸业/无双/声望/治世/奇功", ["required", "unique"]),
            Column("definition", "说明", "text", "这一级关心什么"),
            Column("example", "示例", "text", "典型条件"),
        ],
        rows=rows,
    )


def sheet_event_rule(attr):
    """事件系统的总原则。"""
    rows = []
    for i, r in enumerate(attr.get("事件原则", []), start=1):
        rows.append([i, r.get("原则", ""), r.get("说明", "")])
    return Sheet(
        name="HeroEventRule",
        columns=[
            Column("id", "序号", "int", "1 起"),
            Column("rule", "原则", "string", "一句话原则", ["required"]),
            Column("detail", "说明", "text", "为什么这么定"),
        ],
        rows=rows,
    )


def sheet_calibration(attr):
    """事件定标依据：每条门槛从哪个真实数值推出来。"""
    rows = []
    for i, (k, v) in enumerate(attr.get("事件定标依据", {}).items(), start=1):
        rows.append([i, k, str(v)])
    return Sheet(
        name="HeroCalibration",
        columns=[
            Column("id", "序号", "int", "1 起"),
            Column("item", "项", "string", "被定标的对象", ["required", "unique"]),
            Column("value", "值", "text", "真实数值或口径说明"),
        ],
        rows=rows,
    )


def sheet_pool(pool):
    """英雄池的标量参数。"""
    rows = []
    for i, r in enumerate(pool.get("池", []), start=1):
        rows.append([i, r.get("项", ""), str(r.get("值", "")), r.get("说明", "")])
    return Sheet(
        name="HeroPool",
        columns=[
            Column("id", "序号", "int", "1 起"),
            Column("item", "项", "string", "参数名", ["required", "unique"]),
            Column("value", "值", "string", "参数值"),
            Column("note", "说明", "text", "含义与约束"),
        ],
        rows=rows,
    )


def sheet_timer(pool):
    """抽奖计时参数。"""
    rows = []
    for i, r in enumerate(pool.get("计时", []), start=1):
        rows.append([i, r.get("参数", ""), str(r.get("值", "")), r.get("单位", ""), r.get("说明", "")])
    return Sheet(
        name="HeroTimer",
        columns=[
            Column("id", "序号", "int", "1 起"),
            Column("param", "参数", "string", "周期、概率、速度", ["required", "unique"]),
            Column("value", "值", "string", "参数值"),
            Column("unit", "单位", "string", "年 / 概率 / 倍速 / 小时"),
            Column("note", "说明", "text", "含义与实测"),
        ],
        rows=rows,
    )


def sheet_lifespan(pool):
    """寿命规则。"""
    rows = []
    for r in pool.get("寿命", []):
        rows.append([r.get("珍稀度", ""), str(r.get("寿命", "")), r.get("说明", "")])
    return Sheet(
        name="HeroLifespan",
        columns=[
            Column("rarity", "珍稀度", "string", "R1–R5", ["required", "unique"]),
            Column("lifespan", "寿命", "string", "游戏年"),
            Column("note", "说明", "text"),
        ],
        rows=rows,
    )


def sheet_rarity_weight(pool):
    """模板英雄的珍稀度权重。"""
    rows = []
    for r in pool.get("模板珍稀度", []):
        rows.append([
            r.get("等级", ""),
            r.get("权重", 0),
            r.get("占比", ""),
            r.get("30人里", ""),
        ])
    return Sheet(
        name="HeroRarityWeight",
        columns=[
            Column("rarity", "等级", "string", "R1–R5", ["required", "unique"]),
            Column("weight", "权重", "float", "抽奖权重"),
            Column("share", "占比", "string", "权重归一后的百分比"),
            Column("in_cap30", "30人里", "string", "满员时的期望人数"),
        ],
        rows=rows,
    )


def sheet_refill_curve(pool):
    """补位曲线：第 i 个补位英雄的等待时间。"""
    rows = []
    for r in pool.get("补位曲线", {}).get("曲线", []):
        rows.append([
            r.get("第i个", 0),
            r.get("间隔年", 0.0),
            0.0,
            r.get("说明", ""),
        ])
    # 累计年数由间隔逐项相加得出，避免手写错位
    total = 0.0
    for row in rows:
        total += row[1]
        row[2] = round(total, 2)
    return Sheet(
        name="HeroRefillCurve",
        columns=[
            Column("index", "第i个", "int", "补位序号，从 1 开始", ["required", "unique"]),
            Column("delay_years", "间隔年", "float", "距上一个补位英雄多少游戏年"),
            Column("cumulative_years", "累计年", "float", "从第一个算起的累计年数"),
            Column("note", "说明", "text"),
        ],
        rows=rows,
    )


def sheet_tournament(tour):
    """比武大会五级赛制。"""
    rows = []
    for r in tour.get("举办周期", []):
        rows.append([
            r.get("级别", ""),
            r.get("周期", ""),
            r.get("主办", ""),
            r.get("冠军声望", 0),
            r.get("参赛下限", ""),
            r.get("轮次", 0),
        ])
    return Sheet(
        name="TournamentTier",
        columns=[
            Column("level", "级别", "string", "乡会/县会/郡会/国会/天下大会", ["required", "unique"]),
            Column("period", "周期", "string", "多久一届"),
            Column("host", "主办", "string", "谁办的"),
            Column("rep_gain", "冠军声望", "int", "夺冠获得的声望"),
            Column("entry", "参赛下限", "string", "声望或身份门槛"),
            Column("rounds", "轮次", "int", "单败淘汰轮数"),
        ],
        rows=rows,
    )


def sheet_tournament_rule(tour):
    """比武大会与个人比武的区别，逐项对照。"""
    rows = []
    for r in tour.get("与个人比武的区别", []):
        rows.append([
            r.get("项", ""),
            r.get("个人比武(A029)", ""),
            r.get("比武大会", ""),
        ])
    return Sheet(
        name="TournamentDiff",
        columns=[
            Column("item", "项", "string", "比较的维度", ["required", "unique"]),
            Column("personal", "个人比武 A029", "text", "随时可报名的个人行动"),
            Column("assembly", "比武大会", "text", "国家举办的活动"),
        ],
        rows=rows,
    )


def sheet_death(attr):
    """英雄死亡规则。"""
    rules = attr.get("死亡规则", {})
    rows = []
    for r in rules.get("英雄死亡原因", []):
        rows.append([r.get("原因", ""), r.get("说明", "")])
    if "NPC之间战死率" not in [r[0] for r in rows]:
        rows.append(["NPC之间战死率", rules.get("NPC之间战死率", "") + "。" + rules.get("说明", "")])
    return Sheet(
        name="HeroDeath",
        columns=[
            Column("cause", "原因", "string", "寿命/处决/战死/NPC之间战死率", ["required", "unique"]),
            Column("detail", "说明", "text"),
        ],
        rows=rows,
    )


def sheet_birth_priority(pool):
    """出生判定优先级。"""
    rows = []
    for r in pool.get("出生判定优先级", []):
        rows.append([
            r.get("序", 0),
            r.get("检查") or r.get("分流", ""),
            r.get("说明", ""),
        ])
    return Sheet(
        name="HeroBirthPriority",
        columns=[
            Column("step", "序", "int", "从小到大依次判定", ["required", "unique"]),
            Column("check", "检查", "text", "这一关看什么"),
            Column("note", "说明", "text"),
        ],
        rows=rows,
    )


def sheet_conversion(pool):
    """R5 满员时的转化规则。"""
    conv = pool.get("R5满员转化规则", {})
    rows = []
    for r in conv.get("三条出路", []):
        rows.append([
            r.get("来源", ""),
            r.get("R5未满时", ""),
            r.get("R5已满时", ""),
        ])
    return Sheet(
        name="HeroRarityConvert",
        columns=[
            Column("source", "出生来源", "string", "剧情/轮回/模板", ["required", "unique"]),
            Column("r5_free", "R5未满时", "text", "名额充足时的结果"),
            Column("r5_full", "R5已满时", "text", "名额占满时的结果"),
        ],
        rows=rows,
    )


def sheet_sim(pool):
    """参数扫描的模拟结果。"""
    rows = []
    for r in pool.get("模拟结果", []):
        rows.append([
            r.get("period", 0),
            r.get("chance", 0),
            r.get("R5轮回", r.get("轮回出生", 0)),
            r.get("转R1R4", 0),
            r.get("间隔小时", 0),
            r.get("在世", 0),
            r.get("R5在世", 0),
        ])
    return Sheet(
        name="HeroSimulation",
        columns=[
            Column("period_years", "周期年", "float", "抽奖周期"),
            Column("chance", "概率", "float", "每次中奖率"),
            Column("r5_births", "R5轮回", "int", "5000 游戏年内 R5 轮回英雄出生数"),
            Column("converted", "转R1R4", "int", "因 R5 满员而转化的低稀有度英雄数"),
            Column("interval_hours", "间隔小时", "float", "平均间隔真实小时"),
            Column("alive", "在世", "int", "模拟结束时的在世总数"),
            Column("r5_alive", "R5在世", "int", "模拟结束时的 R5 在世数"),
        ],
        rows=rows,
    )


def load_pool_json():
    """读已生成的英雄池实体。缺文件说明还没跑 生成_英雄池.py。"""
    path = NPC / "产出" / "英雄池.json"
    if not path.exists():
        raise FileNotFoundError(
            f"缺少 {path}，请先运行 python3 docs/角色/NPC/工具/生成_英雄池.py"
        )
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def sheet_heroes(pool_json):
    """100 个限定英雄的实体。

    五维拆成列而不是塞成一个 JSON 字符串，便于在 Excel 里筛选和排序。
    技能用竖线拼接，与导表工具的数组约定一致。
    """
    rows = []
    for h in pool_json.get("英雄", []):
        attrs = h.get("attributes", {})
        bands = h.get("bands", {})
        rows.append([
            h.get("id", ""),
            h.get("name", ""),
            h.get("category", ""),
            h.get("rarity", ""),
            h.get("direction", ""),
            h.get("archetype", ""),
            h.get("event_id", ""),
            h.get("event_stage", ""),
            h.get("kind", ""),
            attrs.get("力量", 0),
            attrs.get("敏捷", 0),
            attrs.get("智力", 0),
            attrs.get("情商", 0),
            attrs.get("幸运", 0),
            bands.get("力量", 0),
            bands.get("敏捷", 0),
            bands.get("智力", 0),
            bands.get("情商", 0),
            bands.get("幸运", 0),
            h.get("skills", []),
            h.get("persona", ""),
            h.get("lifespan_years", 0),
        ])
    return Sheet(
        name="HeroRoster",
        columns=[
            Column("id", "编号", "string", "剧情 H001-H050，轮回 R001-R050", ["required", "unique"]),
            Column("name", "姓名", "string", "按方位取姓与名"),
            Column("category", "类别", "string", "剧情 / 轮回", ["required"]),
            Column("rarity", "珍稀度", "string", "全部 R5", ["required", "set=R5"]),
            Column("direction", "方位", "string", "东方夷/南方蛮/西方戎/北方狄/中央华夏"),
            Column("archetype", "英雄方向", "string", "霸业型君主、武神型等"),
            Column("event_id", "绑定事件", "string", "剧情英雄绑定的事件编号；轮回为空"),
            Column("event_stage", "事件阶段", "string", "该事件要求玩家达到的阶段"),
            Column("kind", "类型", "string", "normal/blank 白板/skewed 偏科/skilled 技能型"),
            Column("strength", "力量", "int", "10-85"),
            Column("agility", "敏捷", "int", "10-85"),
            Column("intelligence", "智力", "int", "10-85"),
            Column("charisma", "情商", "int", "10-85"),
            Column("luck", "幸运", "int", "10-85"),
            Column("band_strength", "力量档", "int", "1-5 档"),
            Column("band_agility", "敏捷档", "int", "1-5 档"),
            Column("band_intelligence", "智力档", "int", "1-5 档"),
            Column("band_charisma", "情商档", "int", "1-5 档"),
            Column("band_luck", "幸运档", "int", "1-5 档"),
            Column("skills", "技能", "string[]", "可学技能名，竖线分隔"),
            Column("persona", "人格", "string", "沉毅、聪慧、尚武等"),
            Column("lifespan_years", "寿命", "int", "R5 固定 100 游戏年"),
        ],
        rows=rows,
    )


def main():
    attr = load("英雄属性.json")
    pool = load("英雄池.json")
    tour = load("比武大会.json")
    pool_json = load_pool_json()

    sheets = [
        sheet_heroes(pool_json),
        sheet_events(attr),
        sheet_event_tier(attr),
        sheet_event_rule(attr),
        sheet_calibration(attr),
        sheet_pool(pool),
        sheet_timer(pool),
        sheet_lifespan(pool),
        sheet_rarity_weight(pool),
        sheet_refill_curve(pool),
        sheet_birth_priority(pool),
        sheet_conversion(pool),
        sheet_sim(pool),
        sheet_death(attr),
        sheet_tournament(tour),
        sheet_tournament_rule(tour),
    ]

    write_workbook(str(OUTPUT), sheets)

    print(f"已生成 {OUTPUT.relative_to(ROOT)}")
    print(f"共 {len(sheets)} 张表：")
    for s in sheets:
        print(f"  {s.name:<20} {len(s.rows):>3} 行")


if __name__ == "__main__":
    main()
