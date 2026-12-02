# -*- coding: utf-8 -*-
"""生成第一版限定英雄池：50 个剧情英雄 + 50 个轮回英雄。

输入：
  docs/角色/NPC/输入/英雄属性.json   事件、五维档、珍稀度基准、特殊英雄
  docs/角色/NPC/输入/英雄池.json     数量与寿命规则
  docs/角色/NPC/输入/数值库.json     姓库、名库、人格权重

输出：
  docs/角色/NPC/产出/英雄池.json     100 个英雄的完整实体

分配策略：
  剧情英雄按事件表的顺序一一绑定。事件的「英雄方向」决定属性倾向
  （霸业偏统御、无双偏武力、治世偏智力、奇功偏全才）。
  轮回英雄没有事件，按方位均衡分配，属性用标准随机。

属性生成：
  R5 五维落在 4-5 档（56-85），成长 4-5 档（2.5/3.5 每级）。
  按 8% 概率出「技能型」、12% 出「偏科型」、10% 出「白板型」，
  三者互斥。这是 英雄属性.json 里「特殊英雄」的定义。

确定性：
  固定随机种子，重跑得到同一份结果。改参数想看到不同结果时，
  改 SEED 或加 --seed 参数。

用法：
    python3 docs/角色/NPC/工具/生成_英雄池.py
    python3 docs/角色/NPC/工具/生成_英雄池.py --seed 2027
"""
import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
INPUT = ROOT / "docs/角色/NPC/输入"
OUTPUT = ROOT / "docs/角色/NPC/产出/英雄池.json"

SEED = 20261202

# 方位的姓与名。姓库按方位分组，名字也按方位分组，保持风格统一。
DIRECTIONS = ["东方·夷", "南方·蛮", "西方·戎", "北方·狄", "中央·华夏"]

# 「英雄方向」到五维权重的映射。权重越高，该维度越可能取高档。
# 顺序固定为 力量、敏捷、智力、情商、幸运。
ARCHETYPE_WEIGHTS = {
    "霸业": [1.0, 0.9, 1.15, 1.35, 1.0],
    "无双": [1.45, 1.45, 0.75, 0.85, 1.1],
    "声望": [0.8, 0.8, 1.2, 1.45, 1.15],
    "治世": [0.7, 0.75, 1.5, 1.25, 1.0],
    "奇功": [1.2, 1.2, 1.15, 1.05, 1.15],
}

# 英雄方向的具体子类型到五维的进一步微调。
# 例如「武神型」比一般无双更极端偏武力。
SUBTYPE_BIAS = {
    "霸业型君主": {"情商": 0.15},
    "开国型将帅": {"力量": 0.15, "智力": 0.1},
    "天下型名将": {"智力": 0.15},
    "帝业型宗室": {"情商": 0.15},
    "武神型": {"力量": 0.2, "敏捷": 0.2},
    "剑圣型": {"敏捷": 0.25},
    "全能型宗师": {},
    "万人敌": {"力量": 0.3},
    "名士型": {"情商": 0.2},
    "纵横家": {"情商": 0.2, "智力": 0.1},
    "谋略型策士": {"智力": 0.25},
    "仁德型": {"情商": 0.25},
    "贤相型": {"智力": 0.2, "情商": 0.1},
    "营造大家": {"智力": 0.2},
    "治世能臣": {"智力": 0.2},
    "文教宗师": {"智力": 0.25},
    "兵仙型": {"智力": 0.25},
    "铁壁型": {"力量": 0.15, "智力": 0.15},
    "野战略型": {"敏捷": 0.15, "智力": 0.15},
    "远征型": {"力量": 0.1, "敏捷": 0.15},
    "悍将型": {"力量": 0.2},
    "权谋型": {"智力": 0.2, "情商": 0.1},
}

# 技能取自运行时配置 Skill.json（77 条）。按秘籍类别分组，
# 基础功法与通识是所有人都能学的公共池，其余按类别区分。
PUBLIC_SKILL_CATEGORY = "基础功法"

# 五维档的中文名，与 五维档 表对应。
FIVE = ["力量", "敏捷", "智力", "情商", "幸运"]


def load(name):
    path = INPUT / name
    if not path.exists():
        raise FileNotFoundError(f"缺少输入：{path}")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def band_range(band):
    """五维档 → 初始值区间。与 英雄属性.json 的五维档表一致。

    1 档 10-25、2 档 26-40、3 档 41-55、4 档 56-70、5 档 71-85。
    早期版本只写了 4 和 5 档，导致偏科英雄的低项被错算成 10-25，
    出现「3 档却只有 10」这种与档位表矛盾的结果。
    """
    ranges = {
        1: (10, 25),
        2: (26, 40),
        3: (41, 55),
        4: (56, 70),
        5: (71, 85),
    }
    return ranges.get(band, (10, 25))


def band_growth(band):
    """五维档 → 每级成长。档 4 = 2.5，档 5 = 3.5。"""
    return {1: 0.8, 2: 1.2, 3: 1.8, 4: 2.5, 5: 3.5}.get(band, 0.8)


def band_of(value):
    """数值 → 对应的五维档。用于主项保护调整后重新对齐档位。"""
    if value <= 25:
        return 1
    if value <= 40:
        return 2
    if value <= 55:
        return 3
    if value <= 70:
        return 4
    return 5


def pick_band(rng, low=4, high=5, weight=1.0):
    """在 low-high 之间挑一档。

    weight 是该维相对重要度：>1 时明显偏向高档，<1 时偏向低档。
    用 weight 的平方做指数，让偏置的效果足够明显（线性做指数太弱，
    会出现「武神型智力最高」这种与设定矛盾的结果）。
    """
    options = list(range(low, high + 1))
    weights = []
    for b in options:
        # 归一化到 0..1，再按 weight 调整斜率
        ratio = (b - low) / max(1, high - low)
        w = (1.0 + ratio) ** (weight ** 2)
        weights.append(w)
    return rng.choices(options, weights=weights, k=1)[0]


def roll_attributes(rng, archetype, subtype, kind):
    """按英雄方向生成五维。

    kind 是特殊类型：normal / blank（白板）/ skewed（偏科）/ skilled（技能型）。
    白板提升档位但无技能；技能型压低档位换技能；偏科是单向极端。

    关键约束：偏科时主项必须是五维最高，且与次高拉开明显差距。
    否则「武神型」会出现智力比力量还高的情况，与英雄方向矛盾。
    """
    base = ARCHETYPE_WEIGHTS.get(archetype, [1.0] * 5)
    tweak = SUBTYPE_BIAS.get(subtype, {})
    weights = [base[i] + tweak.get(FIVE[i], 0.0) for i in range(5)]

    # 主项索引：权重最高的一维。武神型是力量，剑圣型是敏捷，谋略型是智力。
    primary_idx = max(range(5), key=lambda i: weights[i])

    bands = []
    for i in range(5):
        if kind == "blank":
            # 白板：整体抬 1 档，封顶 5
            band = min(5, pick_band(rng, 4, 5, weights[i]) + rng.choice([0, 1]))
        elif kind == "skilled":
            # 技能型：整体压 1-2 档，下限 3
            band = max(3, pick_band(rng, 4, 5, weights[i]) - rng.choice([1, 1, 2]))
        else:
            band = pick_band(rng, 4, 5, weights[i])
        bands.append(band)

    if kind == "skewed":
        # 主项拉到 5 档，次主项维持 4 档，其余压到 3 档。
        # 用 3 档而不是 2 档，避免出现 10 这种极端低值——
        # 偏科是「有明显短板」，不是「废人」。
        others = [i for i in range(5) if i != primary_idx]
        secondary_idx = max(others, key=lambda i: weights[i])
        for i in range(5):
            if i == primary_idx:
                bands[i] = 5
            elif i == secondary_idx:
                bands[i] = 4
            else:
                bands[i] = 3

    values = {}
    growth = {}
    for i, name in enumerate(FIVE):
        lo, hi = band_range(bands[i])
        if bands[i] >= 4:
            # 高档取区间偏上的值
            v = rng.randint(lo + (hi - lo) // 2, hi)
        else:
            v = rng.randint(lo, lo + (hi - lo) // 2)
        values[name] = v
        growth[name] = round(band_growth(bands[i]), 1)

    # 主项保护：不论哪种特殊类型，英雄方向的主项都必须是五维最高。
    # 否则「武神型」会出现情商高于力量的情况，与设定矛盾。
    # 白板与技能型同样适用——它们的差异在档位高低和技能数，不在主项错位。
    if kind != "skewed":
        pname = FIVE[primary_idx]
        rest = [FIVE[i] for i in range(5) if i != primary_idx]
        top_rest = max(values[n] for n in rest)
        if values[pname] <= top_rest:
            gap = rng.randint(3, 8)
            new_primary = min(85, top_rest + gap)
            values[pname] = new_primary
            # 若主项已封顶仍压不住，就把次高维压到主项之下
            for n in rest:
                if values[n] >= new_primary:
                    values[n] = max(41, new_primary - rng.randint(3, 10))
            # 同步档位，避免出现「档位 4 但数值 80」这种与该档区间矛盾的结果
            for i, name in enumerate(FIVE):
                bands[i] = band_of(values[name])

    return bands, values, growth


def pick_kind(rng):
    """特殊英雄类型。三者互斥，其余是 normal。"""
    r = rng.random()
    if r < 0.08:
        return "skilled"
    if r < 0.20:
        return "skewed"
    if r < 0.30:
        return "blank"
    return "normal"


def load_skills():
    """读初版英雄技能公共池，返回技能名列表。

    优先用 英雄技能池.json（含乡/郡/国三档，已补齐断层）。
    技能池文件缺失时回退到 Skill.json 的基础功法与通识。

    只取前四档（基础、通识、乡、郡）。国级技能需要占城以上身份或国级师承，
    第一版英雄池不假设这些条件，留给后续版本。
    """
    skill_path = INPUT / "英雄技能池.json"
    if skill_path.exists():
        with open(skill_path, encoding="utf-8") as fh:
            pool = json.load(fh)
        names = []
        buckets = pool.get("公共池", {})
        for tier in ("基础功法", "通识", "乡", "郡"):
            for item in buckets.get(tier, []):
                name = item.get("名称") if isinstance(item, dict) else item
                if name and name not in names:
                    names.append(name)
        if names:
            return names

    # 回退：只发基础功法与通识
    path = ROOT / "assets/resources/config/actor/Skill.json"
    if not path.exists():
        raise FileNotFoundError(f"缺少技能来源：{path}")
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh).get("Skill", [])
    allowed = []
    for row in rows:
        if row.get("manual_category", "") in (PUBLIC_SKILL_CATEGORY, "通识"):
            name = row.get("name", "")
            if name and name not in allowed:
                allowed.append(name)
    return allowed


def pick_skills(rng, kind, skill_names):
    """按特殊类型分配技能数量。技能型 4-5 个，白板 0 个，其余 2-3 个。"""
    if kind == "blank" or not skill_names:
        return []
    if kind == "skilled":
        n = rng.choice([4, 5])
    else:
        n = rng.choice([2, 2, 3])
    return rng.sample(skill_names, min(n, len(skill_names)))


def build_name_pool(values, count):
    """构造一个足够大的候选全名池，供唯一性分配使用。

    姓库与名库按方位分组，每方位 14 姓 × 20 名 = 280 种组合，
    五方位合计 1400 种，足够 100 个英雄各取一个不重复的名字。

    返回按方位分组的名字列表，便于按英雄方位就近取用。
    """
    by_direction = {}
    for direction in DIRECTIONS:
        surnames = values["姓氏库"].get(direction, ["风"])
        given = values["名库"].get(direction, ["玄"])
        combos = [f"{s}{g}" for s in surnames for g in given]
        by_direction[direction] = combos
    total = sum(len(v) for v in by_direction.values())
    if total < count:
        raise ValueError(f"候选姓名只有 {total} 个，不足以分配 {count} 个英雄")
    return by_direction


def take_name(rng, by_direction, direction, used):
    """从指定方位取一个未被占用的全名。

    先在本方位里找，找不到再退到其它方位，最后才报错。
    这样既保持方位风格，又保证一定能取到不重复的名字。
    """
    candidates = by_direction.get(direction, [])
    free = [n for n in candidates if n not in used]
    if not free:
        # 本方位用尽，从其它方位补
        for other in DIRECTIONS:
            free = [n for n in by_direction.get(other, []) if n not in used]
            if free:
                break
    if not free:
        raise ValueError("候选姓名已耗尽，无法保证唯一性")
    name = rng.choice(free)
    used.add(name)
    return name


def pick_persona(rng, values, role="君主"):
    """按人格权重抽一个人格。没有对应职位的权重时退回「普通」。"""
    for row in values.get("人格权重", []):
        if row.get("职位") == role:
            weights = row.get("权重", {})
            if weights:
                return rng.choices(list(weights), weights=list(weights.values()), k=1)[0]
    return "普通"


def build_plot_heroes(rng, attr, values, skill_names, by_direction, used_names):
    """50 个剧情英雄。一个事件绑一个英雄，属性由事件的英雄方向决定。

    剧情英雄保证名字唯一：used_names 跨剧情与轮回共用，
    避免两类之间撞名。
    """
    heroes = []
    events = attr.get("剧情英雄事件", [])

    for idx, event in enumerate(events):
        archetype = event.get("维度", "霸业")
        subtype = event.get("英雄方向", "")
        direction = DIRECTIONS[idx % len(DIRECTIONS)]
        kind = pick_kind(rng)
        bands, values5, growth = roll_attributes(rng, archetype, subtype, kind)

        hero_id = f"H{idx + 1:03d}"
        heroes.append({
            "id": hero_id,
            "name": take_name(rng, by_direction, direction, used_names),
            "category": "剧情",
            "rarity": "R5",
            "direction": direction,
            "archetype": subtype,
            "event_id": event.get("编号", ""),
            "event_stage": event.get("阶段", ""),
            "kind": kind,
            "bands": {FIVE[i]: bands[i] for i in range(5)},
            "attributes": values5,
            "growth": growth,
            "skills": pick_skills(rng, kind, skill_names),
            "persona": pick_persona(rng, values),
            "lifespan_years": 100,
            "note": event.get("说明", ""),
        })
    return heroes


def build_cycle_heroes(rng, pool, values, skill_names, by_direction, used_names):
    """50 个轮回英雄。没有事件，按方位均衡分配，属性标准随机。

    轮回英雄与剧情英雄共用 used_names，第一批也保证不撞名。
    后续轮回循环重出时允许重名，那是运行时逻辑，不在生成阶段处理。
    """
    heroes = []
    count = 50
    for row in pool.get("池", []):
        if row.get("项") == "轮回英雄数":
            count = row.get("值", 50)
            break

    # 轮回英雄不绑事件，用五个维度轮转，保证分布均衡
    archetypes = ["霸业", "无双", "声望", "治世", "奇功"]

    for idx in range(count):
        archetype = archetypes[idx % len(archetypes)]
        direction = DIRECTIONS[idx % len(DIRECTIONS)]
        kind = pick_kind(rng)
        # 轮回英雄没有具体子类型，用维度名做兜底
        bands, values5, growth = roll_attributes(rng, archetype, "", kind)

        hero_id = f"R{idx + 1:03d}"
        heroes.append({
            "id": hero_id,
            "name": take_name(rng, by_direction, direction, used_names),
            "category": "轮回",
            "rarity": "R5",
            "direction": direction,
            "archetype": archetype,
            "event_id": "",
            "event_stage": "",
            "kind": kind,
            "bands": {FIVE[i]: bands[i] for i in range(5)},
            "attributes": values5,
            "growth": growth,
            "skills": pick_skills(rng, kind, skill_names),
            "persona": pick_persona(rng, values),
            "lifespan_years": 100,
            "note": "无事件，按周期抽奖出生。",
        })
    return heroes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    attr = load("英雄属性.json")
    pool = load("英雄池.json")
    values = load("数值库.json")
    skill_names = load_skills()

    # 100 个英雄共用一张已用名表，保证剧情与轮回之间也不撞名
    by_direction = build_name_pool(values, 100)
    used_names = set()

    plot = build_plot_heroes(rng, attr, values, skill_names, by_direction, used_names)
    cycle = build_cycle_heroes(rng, pool, values, skill_names, by_direction, used_names)
    heroes = plot + cycle

    # 唯一性校验：任何重名都是 bug，直接报错而不是只打印
    names = [h["name"] for h in heroes]
    dup = {n for n in names if names.count(n) > 1}
    if dup:
        raise ValueError(f"英雄重名，违反唯一性约定：{sorted(dup)}")

    result = {
        "version": 1,
        "note": (
            "第一版限定英雄池。50 个剧情英雄各绑一个传奇事件，"
            "50 个轮回英雄无事件、按周期抽奖出生。全部 R5，寿命 100 游戏年。"
        ),
        "seed": args.seed,
        "统计": {
            "总数": len(heroes),
            "剧情": len(plot),
            "轮回": len(cycle),
            "重名": [],
            "唯一名": len(set(names)) == len(names),
        },
        "英雄": heroes,
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    print(f"已生成 {OUTPUT.relative_to(ROOT)}")
    print(f"  剧情 {len(plot)} 个，轮回 {len(cycle)} 个，合计 {len(heroes)}")
    if dup:
        print(f"  重名 {len(dup)} 个：{sorted(dup)[:10]}")
    print()
    print("抽样：")
    for h in (heroes[0], heroes[4], heroes[50]):
        attrs = " ".join(f"{k}{v}" for k, v in h["attributes"].items())
        print(f"  {h['id']} {h['name']:<4} {h['archetype']:<8} {h['kind']:<7} {attrs}")


if __name__ == "__main__":
    main()
