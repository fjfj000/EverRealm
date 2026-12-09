# -*- coding: utf-8 -*-
"""NPC 表的业务规则校验。

通用导表工具只查格式（字段名、类型、必填），这里查业务语义：
  - 职位数量必须与区划表一致（君主 10、郡守 47、京县 13、郡县 94、要塞 24）
  - 精英池必须是职位数 × 1.6
  - 未任职比例不低于 30%
  - 家族必须覆盖十国
  - 平民出身不超过 20 人

用法：
    python3 tools/check/check_noble.py
"""
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

# 与 docs/country/建筑/财政分层设计.md 的约定一致。
EXPECTED_POSITIONS = {
    "君主": 10,
    "郡守": 47,
    "京县县长": 13,
    "郡县县长": 94,
    "要塞守将": 24,
}
ELITE_MULTIPLIER = 1.6
MIN_RESERVE_RATIO = 0.30
MAX_CIVILIAN = 20


def load_tables():
    """从导表产物读数据。

    不用 openpyxl 直接读 xlsx：这个环境下它偶尔会 segfault，
    且校验的对象本来就该是「运行时真正加载的数据」，
    所以读 assets/resources/config/npc/ 下的 JSON 更合适。
    """
    import json

    npc_dir = ROOT / "assets" / "resources" / "config" / "npc"
    roster = {}
    for name in ("NobleRoster", "NobleReserve", "NobleFamily"):
        path = npc_dir / f"{name}.json"
        if not path.exists():
            raise SystemExit(f"找不到 {path}。先跑 export --all。")
        roster[name] = json.loads(path.read_text(encoding="utf-8"))[name]

    # Noble.xlsx 的规则表这里用不到，业务校验只看产物。
    return {}, roster


def check(rule, roster):
    errors = []
    warnings = []

    people = roster.get("NobleRoster", [])
    reserves = roster.get("NobleReserve", [])
    families = roster.get("NobleFamily", [])

    if not people:
        return ["找不到 NobleRoster 表"], []

    # 1. 职位数量。
    counts = Counter(p.get("position") for p in people)
    for position, expected in EXPECTED_POSITIONS.items():
        actual = counts.get(position, 0)
        if actual != expected:
            errors.append(f"{position}：{actual} 人，应为 {expected}")

    # 2. 精英池倍数。
    total_positions = sum(counts.values())
    total_elite = len(people) + len(reserves)
    expected_elite = int(round(total_positions * ELITE_MULTIPLIER))
    if total_elite != expected_elite:
        errors.append(f"精英池 {total_elite} 人，应为 {expected_elite}（职位 × {ELITE_MULTIPLIER}）")

    # 3. 未任职比例。
    if total_elite > 0:
        ratio = len(reserves) / total_elite
        if ratio < MIN_RESERVE_RATIO:
            errors.append(
                f"未任职比例 {ratio:.0%}，低于 {MIN_RESERVE_RATIO:.0%}"
                "（没有候补就没有继承余地）"
            )

    # 4. 家族覆盖十国。
    countries = {p.get("country") for p in people}
    family_countries = {f.get("country") for f in families}
    missing = countries - family_countries
    if missing:
        errors.append(f"这些国家没有家族记录：{'、'.join(sorted(missing))}")

    # 5. 平民出身上限。
    civilians = [p for p in people if p.get("origin") == "平民"]
    if len(civilians) > MAX_CIVILIAN:
        errors.append(f"平民出身 {len(civilians)} 人，超过上限 {MAX_CIVILIAN}")

    # 6. 贵族必须有家族；平民不该有家族，但要有举荐人。
    nobles = [p for p in people if p.get("origin") == "贵族"]
    no_family = [p for p in nobles if not p.get("family")]
    if no_family:
        errors.append(f"{len(no_family)} 个贵族没有家族")

    civilians = [p for p in people if p.get("origin") == "平民"]
    civ_with_family = [p for p in civilians if p.get("family")]
    if civ_with_family:
        errors.append(f"{len(civ_with_family)} 个平民被挂到了家族名下（平民无宗族）")
    civ_no_patron = [p for p in civilians if not p.get("patron")]
    if civ_no_patron:
        warnings.append(f"{len(civ_no_patron)} 个平民没有举荐人")

    # 7. 贵族必须同时有姓与氏。
    nobles_no_shi = [p for p in nobles if not p.get("shi")]
    if nobles_no_shi:
        errors.append(f"{len(nobles_no_shi)} 个贵族没有氏")
    nobles_no_surname = [p for p in nobles if not p.get("surname")]
    if nobles_no_surname:
        errors.append(f"{len(nobles_no_surname)} 个贵族没有姓")

    # 8. 同一家族必须同氏。
    from collections import defaultdict

    fam_shi = defaultdict(set)
    for p in nobles:
        fam_shi[(p.get("country"), p.get("family"))].add(p.get("shi"))
    for key, shis in fam_shi.items():
        if len(shis) > 1:
            errors.append(f"{key} 内部氏不一致：{shis}")

    # 8.5 家族名必须以「氏」结尾，不叫「家」。
    for f in families:
        name = f.get("name", "")
        if name and not name.endswith("氏"):
            warnings.append(f"家族名 {name} 不以「氏」结尾")

    # 8.6 同一国家同一姓，表示同源血缘。
    from collections import defaultdict as _dd

    bloc_surname = _dd(set)
    for p in nobles:
        if p.get("surname"):
            bloc_surname[p.get("bloc")].add(p.get("surname"))
    for bloc, surnames in bloc_surname.items():
        if len(surnames) > 1:
            warnings.append(f"{bloc} 出现多个姓：{surnames}")

    # 8.7 每国必须有且只有一个公族（皇族）。
    from collections import Counter as _Counter

    ranks_by_country = {}
    for f in families:
        ranks_by_country.setdefault(f.get("country"), []).append(f)
    for country, fams in ranks_by_country.items():
        royal = [f for f in fams if f.get("role") == "皇族"]
        if len(royal) != 1:
            errors.append(f"{country} 有 {len(royal)} 个皇族，应为 1")
        for f in fams:
            if f.get("rank") not in ("公族", "世卿", "庶族"):
                errors.append(f"{f.get('name')} 的阶层不合法：{f.get('rank')}")

    # 8.8 家族名不得出现重复的「氏」。
    for f in families:
        name = f.get("name", "")
        if "氏氏" in name:
            errors.append(f"家族名重复后缀：{name}")

    # 9. 君主必须出自皇族。这条靠家族角色判断。
    royal_by_country = {}
    for f in families:
        if f.get("role") == "皇族":
            royal_by_country[f.get("country")] = f.get("name")
    for p in people:
        if p.get("position") != "君主":
            continue
        royal = royal_by_country.get(p.get("country"))
        if royal and p.get("family") != royal:
            warnings.append(
                f"{p.get('country')} 君主 {p.get('name')} 出自 {p.get('family')}，"
                f"皇族是 {royal}"
            )

    return errors, warnings


def main():
    rule, roster = load_tables()
    errors, warnings = check(rule, roster)

    people = roster.get("NobleRoster", [])
    reserves = roster.get("NobleReserve", [])
    families = roster.get("NobleFamily", [])
    total = len(people) + len(reserves)

    if warnings:
        print(f"警告 {len(warnings)} 条：")
        for w in warnings[:5]:
            print(f"  ! {w}")

    if errors:
        print(f"发现 {len(errors)} 个问题：")
        for e in errors:
            print(f"  ✗ {e}")
        return 2

    print(
        f"✓ NPC：在任 {len(people)}、候补 {len(reserves)}、家族 {len(families)}，"
        f"合计 {total} 精英，业务规则全部通过"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
