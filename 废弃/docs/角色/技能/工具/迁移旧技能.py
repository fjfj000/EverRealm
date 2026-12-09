# -*- coding: utf-8 -*-
"""一次性迁移：把旧 Skill.json 里不属于公共池的技能并入技能设计源。

背景：
  旧 Skill.json 77 条混在一起，公共池与地域池、职业池没有区分。
  剩下的 43 条（乡/县/郡/国/组织/珍稀/传说）
  既不能删（英雄池在用，将来地域池与职业池也要用），
  又不属于本次设计范围。

  所以把它们原样迁进 技能.json 的「其他池技能」，标记 status=UNDESIGNED，
  并归到正确的池。名字、加成、练法限制一个字不改，只补结构。

输入是 输入/legacy/Skill_旧表.json，不是运行时的 Skill.json——
运行时那份已经由新表导出覆盖，旧内容只存在于这份快照里。
快照来源：git show HEAD:assets/resources/config/actor/Skill.json

bonus_content 的中文是高度规整的四种句式，直接解析成 effects：
  「X 按固定值相加，程度取 Y。」          → S2
  「X 按百分比，只取…最高一档，程度取 Y。」 → S3
  「X 按一小段百分比，再加一段固定值，程度取 Y。」 → S4
  「X 按小百分比，不与…连乘，程度取 Y。」   → S5
  「X 取 Y 固定值。」                      → S1 / S2

池归属按秘籍类别推：
  乡/县/郡/国 → 地域池 REGION
  组织        → 门派池 GUILD
  珍稀/传说   → 传说池 LEGEND

脚本幂等：已迁过的编号会跳过，可重复运行。

用法：
    python3 docs/角色/技能/工具/迁移旧技能.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SKILL_DIR = ROOT / "docs/角色/技能"
OLD = SKILL_DIR / "输入/legacy/Skill_旧表.json"
TARGET = SKILL_DIR / "输入/技能.json"

# 秘籍类别 → 所属池。公共池不在此表里，它是本次设计的对象。
CATEGORY_POOL = {
    "乡": "REGION",
    "县": "REGION",
    "郡": "REGION",
    "国": "REGION",
    "组织": "GUILD",
    "珍稀": "LEGEND",
    "传说": "LEGEND",
}

# 「程度取 Y」「取 Y 固定值」两种写法的程度词
DEGREE_WORDS = "微弱|少许|部分|较多|可观|大量|巨量"

# 四种加成型句式 + 短句式。捕获属性名与程度。
PATTERNS = [
    # 攻击按固定值相加，程度取较多。
    (re.compile(rf"^(\S+?)按固定值相加，程度取({DEGREE_WORDS})。?$"), "fixed"),
    # 攻击按百分比，只取该属性已学的最高一档，程度取部分。
    (re.compile(rf"^(\S+?)按百分比，.*?程度取({DEGREE_WORDS})。?$"), "percent"),
    # 攻击按一小段百分比，再加一段固定值，程度取可观。
    (re.compile(rf"^(\S+?)按一小段百分比.*?程度取({DEGREE_WORDS})。?$"), "mixed"),
    # 攻击按小百分比，不与更低的百分比连乘，程度取少许。
    (re.compile(rf"^(\S+?)按小百分比.*?程度取({DEGREE_WORDS})。?$"), "percent"),
    # 魅力取少许固定值
    (re.compile(rf"^(\S+?)取({DEGREE_WORDS})固定值$"), "fixed"),
]


def parse_effects(text, skill_id):
    """把一段 bonus_content 解析成 effects 列表。

    解析不出来直接抛异常，不静默丢弃——这类技能将来要实现，
    漏一条就是一条技能没有加成，很难在游戏里发现。
    """
    for pattern, _kind in PATTERNS:
        match = pattern.match(text.strip())
        if match:
            return [{"attr": match.group(1), "degree": match.group(2)}]
    raise ValueError(f"{skill_id}：无法解析 bonus_content：{text!r}")


def main():
    if not OLD.exists():
        raise FileNotFoundError(f"缺少旧技能表：{OLD}")
    if not TARGET.exists():
        raise FileNotFoundError(f"缺少技能设计源：{TARGET}")

    with open(OLD, encoding="utf-8") as fh:
        old_rows = json.load(fh).get("Skill", [])
    with open(TARGET, encoding="utf-8") as fh:
        data = json.load(fh)

    # 公共池已收录的旧编号，迁移时跳过，避免同一条技能出现两次
    public_legacy = {s.get("legacy_id") for s in data.get("技能", []) if s.get("legacy_id")}
    # 已经迁过的也跳过，保证脚本可以重复运行而不产生重复行
    done = {s.get("id") for s in data.get("其他池技能", [])}

    migrated = []
    for row in old_rows:
        legacy = row.get("id", "")
        category = row.get("manual_category", "")
        if legacy in public_legacy or category in ("基础功法", "通识"):
            continue
        if "M" + legacy[1:] in done:
            continue
        pool = CATEGORY_POOL.get(category)
        if not pool:
            raise ValueError(f"{legacy}：秘籍类别 {category!r} 没有对应的池")

        effects = parse_effects(row.get("bonus_content", ""), legacy)
        # 旧 id 与公共池编号会撞，迁过来的技能改用 M 前缀，保持 K 段干净
        migrated.append({
            "id": "M" + legacy[1:],
            "legacy_id": legacy,
            "name": row.get("name", ""),
            "pool": pool,
            "status": "UNDESIGNED",
            "category": row.get("category", ""),
            "direction": row.get("direction", ""),
            "manual_category": category,
            "bonus_mode": row.get("bonus_mode", ""),
            "slot_cost": 1,
            "cost": row.get("cost", ""),
            "practice_limit": row.get("practice_limit", ""),
            "source": row.get("source", ""),
            "comment": row.get("comment", "") or "本次未设计，从旧表原样迁入。",
            "effects": effects,
        })

    data["其他池技能"] = list(data.get("其他池技能", [])) + migrated
    data["其他池说明"] = (
        "本段不属于本次公共池设计范围，从旧 Skill.json 原样迁入，只补了结构与池归属。"
        "status=UNDESIGNED 表示尚未按新框架重做：加成可能违反「不允许严格支配」，"
        "方向命名也可能与公共池不一致。设计对应模块时逐条重做。"
    )

    with open(TARGET, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    print(f"已写入 {TARGET.relative_to(ROOT)}")
    print(f"  迁入 {len(migrated)} 条，公共池 {len(data['技能'])} 条")
    for pool in ("REGION", "GUILD", "LEGEND"):
        print(f"  {pool} {len([m for m in migrated if m['pool'] == pool])} 条")


if __name__ == "__main__":
    main()
