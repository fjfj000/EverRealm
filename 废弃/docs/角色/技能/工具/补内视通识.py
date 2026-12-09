# -*- coding: utf-8 -*-
"""一次性脚本：给公共池补三条内视通识技能，并调整写生。

背景：
  桩功、观摩、冥想移出技能表后，内视只剩 4 条，
  专注与顿悟各只有 1 点副属性加成，三个内视槽位里两个装不出东西。
  这里补三条通识级技能，让四条内视属性各有「主属性单点 + 副属性」两条路径。

为什么同时改写生：
  新技能博物是「魅力4」，而写生原本只有「魅力2」且没有副属性。
  若不动写生，博物会在魅力上严格支配它，违反「池内不允许严格支配」。
  给写生补一个专注1，两者各有独有属性，支配关系消失。

新技能的副属性刻意错开，保证两两不支配：
  治心 专注4 顿悟1
  参悟 顿悟4 专注1
  博物 魅力4 学识1
  写生 魅力2 专注1（改，原有魅力2）

用法：
    python3 docs/角色/技能/工具/补内视通识.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TARGET = ROOT / "docs/角色/技能/输入/技能.json"

NEW_SKILLS = [
    {
        "id": "K043",
        "legacy_id": "",
        "name": "治心",
        "category": "内视",
        "direction": "专注",
        "manual_category": "通识",
        "bonus_mode": "S1",
        "slot_cost": 1,
        "cost": "时间",
        "practice_limit": "无",
        "source": "补全",
        "comment": "收束心神的法子。专注给到四点，是内视里唯一的专注大项；顺带一点顿悟。"
                   "与观摩是两回事：观摩是看别人做事，治心是管住自己。",
        "effects": [
            {"attr": "专注", "degree": "部分"},
            {"attr": "顿悟", "degree": "微弱"},
        ],
    },
    {
        "id": "K044",
        "legacy_id": "",
        "name": "参悟",
        "category": "内视",
        "direction": "顿悟",
        "manual_category": "通识",
        "bonus_mode": "S1",
        "slot_cost": 1,
        "cost": "时间",
        "practice_limit": "无",
        "source": "补全",
        "comment": "对着一个念头反复琢磨。顿悟给到四点，是内视里唯一的顿悟大项；顺带一点专注。"
                   "与星象是平替：星象靠观天，参悟靠自省。",
        "effects": [
            {"attr": "顿悟", "degree": "部分"},
            {"attr": "专注", "degree": "微弱"},
        ],
    },
    {
        "id": "K045",
        "legacy_id": "",
        "name": "博物",
        "category": "内视",
        "direction": "魅力",
        "manual_category": "通识",
        "bonus_mode": "S1",
        "slot_cost": 1,
        "cost": "时间",
        "practice_limit": "无",
        "source": "补全",
        "comment": "见得多，谈资就多。魅力给到四点，是内视里唯一的魅力大项；顺带一点学识。"
                   "与写生是平替：写生靠画，博物靠见闻。",
        "effects": [
            {"attr": "魅力", "degree": "部分"},
            {"attr": "学识", "degree": "微弱"},
        ],
    },
]

# 写生补副属性，避免被博物支配
XIESHENG_EFFECTS = [
    {"attr": "魅力", "degree": "少许"},
    {"attr": "专注", "degree": "微弱"},
]

# 新增平替对
NEW_SUBSTITUTES = [
    {"a": "K044", "b": "K022", "note": "顿悟：参悟顿悟四点，星象学识两点顺带顿悟一点"},
    {"a": "K045", "b": "K019", "note": "魅力：博物魅力四点，写生魅力两点顺带专注一点"},
    {"a": "K043", "b": "K020", "note": "专注：治心专注四点，识字学识两点顺带专注一点"},
]


def main():
    if not TARGET.exists():
        raise FileNotFoundError(f"缺少技能源：{TARGET}")
    with open(TARGET, encoding="utf-8") as fh:
        data = json.load(fh)

    existing = {s["id"] for s in data["技能"]}
    to_add = [s for s in NEW_SKILLS if s["id"] not in existing]
    if not to_add and "写生" not in {s.get("name") for s in data["技能"]}:
        raise ValueError("数据状态异常，请检查技能表")

    # 1) 追加新技能
    data["技能"].extend(to_add)

    # 2) 写生补副属性
    for s in data["技能"]:
        if s["name"] == "写生":
            s["effects"] = XIESHENG_EFFECTS
            s["comment"] = (
                "描摹人情风物。魅力两点，顺带一点专注。"
                "与博物是平替：写生自己画，博物靠见闻。"
            )

    # 3) 平替对去重后追加
    seen = {tuple(sorted((p["a"], p["b"]))) for p in data["平替"]}
    for pair in NEW_SUBSTITUTES:
        key = tuple(sorted((pair["a"], pair["b"])))
        if key in seen:
            continue
        ids = {s["id"] for s in data["技能"]}
        if pair["a"] not in ids or pair["b"] not in ids:
            raise ValueError(f"平替引用了不存在的技能：{pair}")
        data["平替"].append(pair)
        seen.add(key)

    with open(TARGET, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    print(f"已补 {len(to_add)} 条内视通识技能，写生已补副属性")
    for s in to_add:
        print(f"  {s['id']} {s['name']} → {' '.join(e['attr'] for e in s['effects'])}")
    print(f"技能总数 {len(data['技能'])}，平替 {len(data['平替'])}")


if __name__ == "__main__":
    sys.exit(main())
