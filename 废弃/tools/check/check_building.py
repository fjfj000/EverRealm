# -*- coding: utf-8 -*-
"""建筑表的业务规则校验。

只做通用导表工具做不到的业务语义检查：
  - 编号唯一
  - 类别必须在分类表里
  - 阶级必须在阶级表里
  - 解锁级别必须存在
  - 阶不得超过该级别上限

格式检查（字段名、类型、必填）由 tools/config 的通用工具负责，这里不重复。

用法：
    python3 tools/check/check_building.py config/Building.xlsx
    # 不传参数则检查默认路径
"""
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "config" / "lib"))

# 级别到允许的最高阶。
LEVEL_MAX_TIER = {
    "村": {"T0", "V1"},
    "乡": {"T0", "T1", "V1"},
    "县": {"T0", "T1", "T2", "V1", "V2"},
    "郡": {"T0", "T1", "T2", "T3", "V1", "V2", "V3"},
    "京畿": {"T0", "T1", "T2", "T3", "T4", "V1", "V2", "V3", "V4"},
    "要塞": {"T0", "T1", "T2", "T3"},
    "山寨": {"T0"},
}


def load_tables(path):
    """读 xlsx，返回 {表名: [行 dict]}。用导表工具的适配器保证口径一致。"""
    from read_spec import read_tables_from_xlsx

    return read_tables_from_xlsx(path)


def check(tables):
    """返回错误列表。空表示通过。"""
    errors = []

    buildings = tables.get("Building", [])
    if not buildings:
        return ["找不到 Building 表"]

    # 分类与阶级的合法值。
    categories = {r.get("id") for r in tables.get("BuildingCategory", [])}
    tiers = {r.get("id") for r in tables.get("BuildingTier", [])}
    levels = set(LEVEL_MAX_TIER)

    # 1. 编号唯一。
    ids = [r.get("id") for r in buildings if r.get("id")]
    for bid, count in Counter(ids).items():
        if count > 1:
            errors.append(f"编号重复：{bid}（{count} 次）")

    # 2. 逐行检查。
    for row in buildings:
        bid = row.get("id", "?")
        name = row.get("name", "")

        category = row.get("category")
        if category and categories and category not in categories:
            errors.append(f"{bid} {name}：类别 {category} 不在分类表里")

        tier = row.get("tier")
        if tier and tiers and tier not in tiers:
            errors.append(f"{bid} {name}：阶级 {tier} 不在阶级表里")

        unlock = row.get("unlock_level")
        if unlock and unlock not in levels:
            errors.append(f"{bid} {name}：解锁级别 {unlock} 不存在")
        elif unlock and tier and tier in tiers:
            allowed = LEVEL_MAX_TIER.get(unlock, set())
            if allowed and tier not in allowed:
                errors.append(
                    f"{bid} {name}：阶 {tier} 超出 {unlock} 级上限"
                    f"（允许 {'/'.join(sorted(allowed))}）"
                )

    # 3. 前置引用：必须是建筑或官署的 id。
    ministry_ids = {r.get("id") for r in tables.get("Ministry", [])}
    valid_ids = set(ids) | ministry_ids
    for row in buildings:
        require = row.get("require_id", "")
        if not require:
            continue
        for part in str(require).split("|"):
            part = part.strip()
            if part and part not in valid_ids:
                errors.append(f"{row.get('id')} {row.get('name')}：前置 {part} 不存在")

    return errors


def main():
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "config" / "Building.xlsx"
    if not target.exists():
        print(f"找不到 {target}")
        return 2

    tables = load_tables(target)
    errors = check(tables)
    if errors:
        print(f"发现 {len(errors)} 个问题：")
        for e in errors:
            print(f"  ✗ {e}")
        return 2
    total = sum(len(v) for v in tables.values())
    print(f"✓ {target.name}：{len(tables)} 表 {total} 行，业务规则全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
